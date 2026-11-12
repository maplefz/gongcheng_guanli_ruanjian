"""送检指南：从 YAML 文件生成「检测项目 / 样品数量 / 规范标准」清单。

为什么要做缓存验证：
送检指南是一份随规范调整才会变的手工维护配置，但页面每次进入都会请求它。
这里用**文件内容摘要（sha1）**做版本号：
- 摘要与上次一致 → 直接返回内存里的解析结果，不重复读 YAML / 重建行；
- 摘要变化 → 重新解析并更新缓存，同时刷新 `generated_at`；
- 请求带 `refresh=1` 可强制重新生成（改完 YAML 又不想等下次请求时用）。

注意：缓存是进程级的，重启软件自然失效一次，属预期行为。
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

GUIDE_PATH = Path(__file__).with_name("inspection_guide.yaml")

# 进程级缓存：digest = YAML 文件内容摘要，data = 解析后的原始 dict
_cache: Dict[str, Any] = {"digest": None, "data": None, "generated_at": None}


def _digest(raw: bytes) -> str:
    return hashlib.sha1(raw).hexdigest()


def _parse(raw: bytes) -> Dict[str, Any]:
    data = yaml.safe_load(raw.decode("utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("送检指南 YAML 顶层必须是映射（common / projects）")
    return data


def _normalize_row(row: Any) -> Optional[Dict[str, str]]:
    """把一条 YAML 记录收敛成固定 5 列；空行直接丢弃。"""
    if not isinstance(row, dict):
        return None
    fields = {
        "category": row.get("category"),
        "project": row.get("project"),
        "item": row.get("item"),
        "sample_count": row.get("sample_count"),
        "standard": row.get("standard"),
        "remark": row.get("remark"),
    }
    cleaned = {key: ("" if value is None else str(value).strip()) for key, value in fields.items()}
    if not any(cleaned.values()):
        return None
    return cleaned


def _project_key(project_name: Optional[str]) -> str:
    return (project_name or "").strip()


def build_guide(
    project_name: Optional[str] = None, refresh: bool = False
) -> Dict[str, Any]:
    """返回当前项目应显示的送检指南行 + 版本信息。

    - `common` 对所有项目生效；
    - `projects.<项目简称>` 只对同名项目追加（键与顶栏项目简称一致）；
    - 行顺序：common 在前，项目专属在后，保持 YAML 里的书写顺序。
    - 每行固定 6 列：category / project / item / sample_count / standard / remark。
    """
    if not GUIDE_PATH.is_file():
        return {
            "rows": [],
            "version": "",
            "generated_at": None,
            "cached": False,
            "error": f"未找到送检指南配置文件：{GUIDE_PATH.name}",
        }

    raw = GUIDE_PATH.read_bytes()
    digest = _digest(raw)
    cached = _cache["digest"] == digest and _cache["data"] is not None and not refresh

    if not cached:
        try:
            _cache["data"] = _parse(raw)
        except Exception as exc:  # noqa: BLE001  YAML 写错时把原因带给前端
            _cache.update(digest=None, data=None, generated_at=None)
            return {
                "rows": [],
                "version": digest[:8],
                "generated_at": None,
                "cached": False,
                "error": f"送检指南 YAML 解析失败：{exc}",
            }
        _cache["digest"] = digest
        _cache["generated_at"] = datetime.now()

    data: Dict[str, Any] = _cache["data"] or {}
    raw_rows: List[Any] = list(data.get("common") or [])
    if project_name:
        per_project = data.get("projects") or {}
        if isinstance(per_project, dict):
            extra = per_project.get(_project_key(project_name)) or []
            if isinstance(extra, list):
                raw_rows.extend(extra)

    rows = [row for row in (_normalize_row(item) for item in raw_rows) if row]
    generated_at = _cache["generated_at"]
    return {
        "rows": rows,
        "version": digest[:8],
        "generated_at": generated_at,
        "cached": cached,
        "error": None,
    }


def reset_cache() -> None:
    """测试 / 排查用：清掉进程缓存，下次请求必定重新解析。"""
    _cache.update(digest=None, data=None, generated_at=None)
