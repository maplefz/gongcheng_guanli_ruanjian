"""混凝土试块记录推送（本地工序 -> Cloudflare Workers KV）。

与 Worker 侧约定保持一致：
  key  : batch-<毫秒时间戳>-<3 位随机数>
  value: {"date":"浇筑日期","id":"浇筑标号/浇筑部位","project":"项目简称","inspected":false}

去重口径：「同一项目 + 同一浇筑部位 + 同一浇筑日期」视为同一条试块记录，
重复保存时覆盖原 key 的值（保留原来的 inspected），而不是新增一条。
为了不每次都扫 KV，本地用 `test_block_links` 表做 key 索引。
"""
import json
import logging
import os
import random
import threading
import time
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from . import kv, models

logger = logging.getLogger(__name__)

KEY_PREFIX = "batch-"
# 扫 KV 兜底时的上限：正常项目几十条，1000 足够，避免极端情况打爆读额度
SCAN_LIMIT = 1000

# ---------------------------------------------------------------------------
# key 列表内存缓存
#
# KV 的 list 请求与写共享免费额度（1000/天），而「试块记录」页翻页 / 切筛选时
# key 集合并不会变。所以把全量 key 列表缓存在进程内存里 60 秒：
# 60 秒内翻多少页、切多少次筛选都只 list 一次；过期或不存在的缓存才重新 list。
# 新增 / 删除 key 时主动失效，避免看不到刚写入的记录。
# ---------------------------------------------------------------------------
KEY_CACHE_TTL = 60.0
_key_cache: Dict[str, Any] = {"names": [], "at": 0.0}
_key_lock = threading.Lock()


def invalidate_key_cache() -> None:
    """key 集合发生变化（新增 / 删除）后调用，强制下次重新 list。"""
    with _key_lock:
        _key_cache["names"] = []
        _key_cache["at"] = 0.0


def list_all_keys(limit: int = SCAN_LIMIT) -> List[str]:
    """按 cursor 翻页把 key 全量拉回（KV 单页最多 1000，1 次 list 即可拿满）。"""
    names: List[str] = []
    cursor = None
    while len(names) < limit:
        page = kv.list_keys(prefix=KEY_PREFIX, limit=1000, cursor=cursor)
        chunk = [k.get("name") for k in page.get("keys") or [] if k.get("name")]
        names.extend(chunk)
        cursor = page.get("cursor") or None
        if not cursor or not chunk:
            break
    return names[:limit]


def cached_keys(
    refresh: bool = False, limit: int = SCAN_LIMIT
) -> Tuple[List[str], bool, float]:
    """返回 (key 列表, 本次是否真的发起了 list, 缓存写入时间戳)。

    refresh=True 强制重新 list（对应页面上的「立即同步」）。
    """
    now = time.time()
    with _key_lock:
        if not refresh and _key_cache["at"] and now - _key_cache["at"] < KEY_CACHE_TTL:
            return list(_key_cache["names"]), False, _key_cache["at"]
    names = list_all_keys(limit)
    stamp = time.time()
    with _key_lock:
        _key_cache["names"] = names
        _key_cache["at"] = stamp
    return names, True, stamp


def link_grade(link: "models.TestBlockLink") -> str:
    """索引里的浇筑标号；老索引行没有 grade 列时从 signature 反推。"""
    if link.grade:
        return link.grade
    parts = (link.signature or "").split("|")
    return parts[2] if len(parts) >= 3 else ""


def push_enabled() -> bool:
    """总开关：测试环境设 TEST_BLOCK_PUSH=0，避免真的写线上 KV。"""
    return os.environ.get("TEST_BLOCK_PUSH", "1") != "0"


def build_key() -> str:
    """生成与 Worker 侧同构的 key：batch-<毫秒时间戳>-<3 位随机数>。"""
    return f"{KEY_PREFIX}{int(time.time() * 1000)}-{random.randint(100, 999)}"


def build_value(
    project: str,
    block_date: date,
    grade: str,
    location: str,
    inspected: bool = False,
) -> Dict[str, Any]:
    return {
        "date": block_date.isoformat(),
        "id": f"{grade}/{location}",
        "project": project,
        "inspected": bool(inspected),
    }


def _to_date(raw: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(raw)[:10])
    except (TypeError, ValueError):
        return None


def _signature(project: str, block_date: date, grade: str, location: str) -> str:
    """一条试块记录的「内容指纹」：项目|日期|标号|部位（不含 inspected）。"""
    return f"{project}|{block_date.isoformat()}|{grade}|{location}"


def _find_link(
    db: Session, project: str, location: str, block_date: date
) -> Optional[models.TestBlockLink]:
    return (
        db.query(models.TestBlockLink)
        .filter(
            models.TestBlockLink.project == project,
            models.TestBlockLink.location == location,
            models.TestBlockLink.block_date == block_date,
        )
        .first()
    )


def _scan_existing_key(
    project: str, location: str, block_date: date
) -> Optional[Dict[str, Any]]:
    """扫一遍 KV 找是否已有同一条记录（仅索引未命中时调用）。"""
    names = list_all_keys()
    if not names:
        return None

    for key, raw in kv.get_values_many(names).items():
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if _to_date(data.get("date")) != block_date:
            continue
        raw_id = str(data.get("id") or "")
        _, sep, loc = raw_id.partition("/")
        if (loc.strip() if sep else raw_id.strip()) != location:
            continue
        # 老数据可能没有 project 字段，此时按「项目为空」兼容匹配
        if project and data.get("project") and str(data.get("project")).strip() != project:
            continue
        return {"key": key, "data": data}
    return None


def _put_with_retry(key: str, value: Dict[str, Any], attempts: int = 3) -> None:
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    for i in range(attempts):
        try:
            kv.put_value(key, payload)
            return
        except kv.KVError as exc:
            # 同一 key 每秒只能写 1 次，快速重复保存会命中限流：退避后重试
            if "限流" not in str(exc) or i == attempts - 1:
                raise
            time.sleep(1.2 * (i + 1))


def push_record(
    db: Session,
    project: str,
    block_date: Optional[date],
    grade: Optional[str],
    location: Optional[str],
) -> Optional[str]:
    """推送一条试块记录，返回实际使用的 KV key。

    缺少浇筑日期 / 标号 / 部位时不推送（KV 里这条记录没有意义）。
    内容与上一次写入完全一致时直接返回原 key，**不读也不写 KV**：
    反复点「保存部位」不会产生任何请求，省额度。
    """
    if not (block_date and grade and location):
        return None

    signature = _signature(project, block_date, grade, location)
    link = _find_link(db, project, location, block_date)
    inspected = False
    created = False

    if link is not None:
        if link.signature == signature:
            return link.kv_key
        key = link.kv_key
        # 覆盖时保留原送检状态，避免把已经送检的记录打回未送检
        try:
            current = kv.get_value(key)
            if current and current.get("encoding") == "utf-8":
                inspected = bool(json.loads(current["text"]).get("inspected"))
        except (kv.KVError, ValueError):
            pass
    else:
        found = _scan_existing_key(project, location, block_date)
        if found:
            key = found["key"]
            inspected = bool(found["data"].get("inspected"))
        else:
            key = build_key()
            created = True
        db.add(
            models.TestBlockLink(
                kv_key=key,
                project=project,
                grade=grade,
                location=location,
                block_date=block_date,
                updated_at=datetime.now(),
                signature=signature,
            )
        )

    _put_with_retry(key, build_value(project, block_date, grade, location, inspected))
    db.query(models.TestBlockLink).filter(models.TestBlockLink.kv_key == key).update(
        {
            "updated_at": datetime.now(),
            "project": project,
            "grade": grade,
            "location": location,
            "block_date": block_date,
            "signature": signature,
        }
    )
    db.commit()
    if created:
        # 新 key 进 KV 了，下一页加载必须重新 list 才能看到它
        invalidate_key_cache()
    return key


def project_name(db: Session, cell_id: int) -> str:
    """单元工程 -> 分部 -> 单位 -> 项目，取项目简称（KV 的 project 字段）。"""
    row = (
        db.query(models.Project.name)
        .join(models.UnitProject, models.UnitProject.project_id == models.Project.id)
        .join(
            models.DivisionProject,
            models.DivisionProject.unit_id == models.UnitProject.id,
        )
        .join(
            models.CellProject,
            models.CellProject.division_id == models.DivisionProject.id,
        )
        .filter(models.CellProject.id == cell_id)
        .first()
    )
    return (row[0] if row else "") or ""


def sync_links(db: Session, records: Iterable[Dict[str, Any]]) -> None:
    """把 KV 里读到的记录补进本地索引（在「试块记录」页同步时调用，零额外 KV 读）。"""
    changed = False
    for record in records:
        block_date = _to_date(record.get("date"))
        location = str(record.get("location") or "").strip()
        key = str(record.get("key") or "")
        project = str(record.get("project") or "")
        grade = str(record.get("grade") or "").strip()
        if not (key and block_date and location):
            continue
        link = db.query(models.TestBlockLink).filter(
            models.TestBlockLink.kv_key == key
        ).first()
        if link is None:
            db.add(
                models.TestBlockLink(
                    kv_key=key,
                    project=project,
                    grade=grade,
                    location=location,
                    block_date=block_date,
                    updated_at=datetime.now(),
                )
            )
            changed = True
        elif (link.project, link.grade, link.location, link.block_date) != (
            project,
            grade,
            location,
            block_date,
        ):
            link.project = project
            link.grade = grade
            link.location = location
            link.block_date = block_date
            changed = True
    if changed:
        db.commit()


def drop_links(db: Session, keys: Iterable[str]) -> None:
    """记录在 KV 里被删除后，同步清掉本地索引。"""
    names = [k for k in keys if k]
    if not names:
        return
    db.query(models.TestBlockLink).filter(models.TestBlockLink.kv_key.in_(names)).delete(
        synchronize_session=False
    )
    db.commit()
