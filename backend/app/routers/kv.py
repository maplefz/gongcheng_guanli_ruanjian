"""Cloudflare Workers KV 管理接口：配置、试连、列 key、读 / 写 / 删值。

前端「试块记录」页面使用；同时为「混凝土信息推送」提供底层能力。

混凝土试块记录的约定（与 Worker 一致）：
  key  : batch-<时间戳>-<随机数>
  value: {"date":"浇筑日期","id":"浇筑标号/浇筑部位","project":"项目简称","inspected":false}
"""
import json
from datetime import date, datetime
from math import ceil
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import kv, models, test_blocks
from ..database import get_db

router = APIRouter(prefix="/api/kv", tags=["kv"])

# 一次同步最多补录的 key 数（KV list 一次最多 1000）
MAX_RECORDS = 1000
# 表格分页：默认 10 条 / 页，前端可选 10 / 20 / 50
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100


class KVConfigIn(BaseModel):
    account_id: str = ""
    namespace_id: str = ""
    # 留空表示「沿用已保存的 Token」，避免前端回显完整 Token
    api_token: str = ""


class KVConfigOut(BaseModel):
    account_id: str = ""
    namespace_id: str = ""
    token_hint: str = ""
    configured: bool = False


class KVKeyIn(BaseModel):
    key: str
    value: str


class KVBulkDeleteIn(BaseModel):
    keys: List[str]


class KVInspectedIn(BaseModel):
    inspected: bool


def _wrap(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except kv.KVError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/config", response_model=KVConfigOut)
def get_config():
    cfg = kv.load_config()
    return KVConfigOut(
        account_id=cfg.get("account_id", ""),
        namespace_id=cfg.get("namespace_id", ""),
        token_hint=kv.mask_token(cfg.get("api_token")),
        configured=bool(cfg.get("account_id") and cfg.get("namespace_id") and cfg.get("api_token")),
    )


@router.put("/config", response_model=KVConfigOut)
def update_config(payload: KVConfigIn):
    old = kv.load_config()
    token = payload.api_token.strip() or old.get("api_token", "")
    kv.save_config(payload.account_id, payload.namespace_id, token)
    return get_config()


@router.post("/test")
def test_connection():
    return _wrap(kv.test_connection)


@router.get("/keys")
def list_keys(prefix: str = "", limit: int = 100, cursor: Optional[str] = None):
    return _wrap(kv.list_keys, prefix, limit, cursor)


def _split_id(raw_id: str) -> tuple[str, str]:
    """把 "C30/菜场1地面" 拆成 (浇筑标号, 浇筑部位)。

    历史数据没有斜杠（只存了部位，如 "C30承台基础"），这类整串按浇筑部位处理，
    避免长文字挤进「浇筑标号」列。
    """
    grade, sep, location = raw_id.partition("/")
    if not sep:
        return "", raw_id.strip()
    return grade.strip(), location.strip()


def _to_date(raw: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(raw)[:10])
    except (TypeError, ValueError):
        return None


def _parse_value(raw: Optional[str]) -> Dict[str, Any]:
    """解析一条 KV value；失败时返回空 data + 错误说明（表格里显示提示）。"""
    if raw is None:
        return {"data": {}, "error": "读取失败或内容不是 UTF-8 文本"}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {"data": {}, "error": "值不是合法 JSON"}
    if not isinstance(parsed, dict):
        return {"data": {}, "error": "值不是 JSON 对象"}
    return {"data": parsed, "error": ""}


def _record_from_data(key: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """value -> 表格行（不含 inspected，送检状态每次实时读）。"""
    grade, location = _split_id(str(data.get("id") or ""))
    return {
        "key": key,
        "project": str(data.get("project") or ""),
        "grade": grade,
        "location": location,
        "date": str(data.get("date") or "")[:10],
    }


def _backfill_unknown(db: Session, names: List[str]) -> int:
    """读「索引里没有的 key」的 value，把元数据补进本地索引。

    只在用户点「立即同步」时执行：读一次既补索引、又校正元数据，不浪费读额度。
    """
    read = 0
    for start in range(0, len(names), 100):
        part = names[start : start + 100]
        values = kv.get_values_many(part)
        read += len(part)
        records = []
        for key in part:
            parsed = _parse_value(values.get(key))
            if parsed["error"] or not parsed["data"]:
                continue
            record = _record_from_data(key, parsed["data"])
            if not (record["date"] and record["location"]):
                continue
            records.append(record)
        test_blocks.sync_links(db, records)
    return read


@router.get("/records")
def list_records(
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    project: str = "",
    location: str = "",
    refresh: int = 0,
    backfill: int = 0,
    db: Session = Depends(get_db),
):
    """试块记录表格（服务端分页 + 筛选 + 缓存）。

    额度设计（这是「方案 A」的核心）：
    - key 列表走 60 秒内存缓存：翻页 / 切筛选不重复 list，1 次 list 覆盖一整轮浏览；
    - 项目 / 标号 / 部位 / 日期等元数据取自本地索引表 test_block_links，0 次 KV 读；
    - 只对当前页的 page_size 条读 value 取 inspected，所以每页 10 条 = 10 次读。
    """
    page_size = max(1, min(int(page_size or DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE))
    names, listed, stamp = _wrap(test_blocks.cached_keys, bool(refresh))
    key_set = set(names)

    index = {l.kv_key: l for l in db.query(models.TestBlockLink).all() if l.kv_key}

    # KV 里已删除、本地索引还在的行：顺手清掉（不产生任何 KV 请求）
    orphans = [k for k in index if k not in key_set]
    if orphans:
        test_blocks.drop_links(db, orphans)
        for k in orphans:
            index.pop(k, None)

    # KV 有、索引没有的 key：元数据未知，需读 value 才能进表（点「立即同步」时补）
    unknown = [n for n in names if n not in index]
    backfilled = 0
    if backfill and unknown:
        backfilled = _wrap(_backfill_unknown, db, unknown[:MAX_RECORDS])
        index = {l.kv_key: l for l in db.query(models.TestBlockLink).all() if l.kv_key}
        unknown = [n for n in names if n not in index]

    rows: List[Dict[str, Any]] = []
    for key in names:
        link = index.get(key)
        if link is None:
            continue
        rows.append(
            {
                "key": key,
                "project": link.project or "",
                "grade": test_blocks.link_grade(link),
                "location": link.location or "",
                "date": link.block_date.isoformat() if link.block_date else "",
            }
        )

    # 筛选项来自全量索引（不受当前筛选影响），部位随所选项目收窄
    projects = sorted({r["project"] for r in rows if r["project"]})
    locations = sorted(
        {
            r["location"]
            for r in rows
            if r["location"] and (not project or r["project"] == project)
        }
    )

    scoped = [
        r
        for r in rows
        if (not project or r["project"] == project)
        and (not location or r["location"] == location)
    ]
    # 浇筑日期倒序；日期相同按 key 倒序（key 含毫秒时间戳，等价于「后建的在前」）
    scoped.sort(key=lambda r: (r["date"], r["key"]), reverse=True)

    total = len(scoped)
    pages = max(1, ceil(total / page_size))
    page = min(max(1, int(page or 1)), pages)
    start = (page - 1) * page_size
    chunk = scoped[start : start + page_size]

    # 只读当前页：page_size 次 read，拿 inspected 并顺手校正索引里的元数据
    values = _wrap(kv.get_values_many, [r["key"] for r in chunk]) if chunk else {}
    records: List[Dict[str, Any]] = []
    changed = False
    for row in chunk:
        parsed = _parse_value(values.get(row["key"]))
        record = {
            **row,
            "inspected": bool(parsed["data"].get("inspected")),
            "error": parsed["error"],
        }
        if parsed["data"]:
            fresh = _record_from_data(row["key"], parsed["data"])
            record.update({k: v for k, v in fresh.items() if k != "key"})
            link = index.get(row["key"])
            if link is not None and (
                link.project,
                link.grade,
                link.location,
                link.block_date,
            ) != (
                fresh["project"],
                fresh["grade"],
                fresh["location"],
                _to_date(fresh["date"]),
            ):
                link.project = fresh["project"]
                link.grade = fresh["grade"]
                link.location = fresh["location"]
                link.block_date = _to_date(fresh["date"])
                changed = True
        records.append(record)
    if changed:
        db.commit()

    return {
        "records": records,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "projects": projects,
        "locations": locations,
        "unknown_count": len(unknown),
        "orphan_count": len(orphans),
        "listed": listed,
        "backfilled": backfilled,
        "synced_at": (
            datetime.fromtimestamp(stamp).isoformat(timespec="seconds") if stamp else ""
        ),
    }


@router.post("/records/{key:path}/inspected")
def set_record_inspected(key: str, payload: KVInspectedIn):
    """切换「已送检」：读出整条 value，只改 inspected 再写回，其它字段原样保留。"""
    current = _wrap(kv.get_value, key)
    if current is None:
        raise HTTPException(status_code=404, detail="KV 中不存在该 key")
    if current.get("encoding") != "utf-8":
        raise HTTPException(status_code=400, detail="该值不是文本，无法切换送检状态")
    try:
        data = json.loads(current["text"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="该值不是合法 JSON，无法切换送检状态") from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="该值不是 JSON 对象，无法切换送检状态")

    data["inspected"] = payload.inspected
    _wrap(kv.put_value, key, json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    return {"key": key, "inspected": payload.inspected}


@router.get("/values/{key:path}")
def get_value(key: str):
    result = _wrap(kv.get_value, key)
    if result is None:
        raise HTTPException(status_code=404, detail="KV 中不存在该 key")
    return {"key": key, **result}


@router.put("/values/{key:path}")
def put_value(key: str, payload: KVKeyIn):
    _wrap(kv.put_value, key, payload.value)
    # key 集合可能新增，让下次加载重新 list
    test_blocks.invalidate_key_cache()
    return {"ok": True}


@router.delete("/values/{key:path}")
def delete_value(key: str, db: Session = Depends(get_db)):
    deleted = _wrap(kv.delete_value, key)
    test_blocks.drop_links(db, [key])
    test_blocks.invalidate_key_cache()
    return {"deleted": deleted}


@router.post("/values/bulk-delete")
def bulk_delete(payload: KVBulkDeleteIn, db: Session = Depends(get_db)):
    _wrap(kv.bulk_delete, payload.keys)
    test_blocks.drop_links(db, payload.keys)
    test_blocks.invalidate_key_cache()
    return {"deleted": len(payload.keys)}
