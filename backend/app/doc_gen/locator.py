"""部位类型定位：扫描 rules/**/*.yaml（按 category 子目录归档）生成 Cascader 选项树，并按 doc_type 定位规则。

「模板即选项来源」：新增一个规则文件 = Cascader 自动出现对应选项，无需手写映射表。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

BASE_DIR = Path(__file__).resolve().parent
RULES_DIR = BASE_DIR / "rules"
TEMPLATES_DIR = BASE_DIR / "templates"

# 规则文件未写 category 时归入的大类，保证不丢选项
UNCATEGORIZED = "未分类"


@dataclass
class Rule:
    """一份规则文件解析后的结果。"""

    doc_type: str
    title: str
    category: str
    filename: str
    data: Dict[str, Any]


def _read_rule(path: Path) -> Dict[str, Any]:
    # Windows 下必须显式 utf-8，规则文件里含中文
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def scan_rules() -> List[Rule]:
    """扫描 rules/ 目录，返回全部规则（按文件名排序，保证选项顺序稳定）。"""
    if not RULES_DIR.is_dir():
        return []

    rules: List[Rule] = []
    # 递归扫描：规则 yaml 按 category 子目录归档（如 rules/土方开挖/xxx.yaml）
    for path in sorted(RULES_DIR.glob("**/*.yaml")):
        data = _read_rule(path)
        doc_type = str(data.get("type") or path.stem)
        rules.append(
            Rule(
                doc_type=doc_type,
                title=str(data.get("title") or doc_type),
                category=str(data.get("category") or UNCATEGORIZED),
                filename=path.name,
                data=data,
            )
        )
    return rules


def build_doc_type_tree() -> List[Dict[str, Any]]:
    """生成两级 Cascader 树：一级 = category（大类），二级 = 具体部位类型。"""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    order: List[str] = []

    for rule in scan_rules():
        if rule.category not in groups:
            groups[rule.category] = []
            order.append(rule.category)
        groups[rule.category].append(
            {"value": rule.doc_type, "label": rule.title, "rule": rule.filename}
        )

    return [
        {"value": category, "label": category, "children": groups[category]}
        for category in order
    ]


def get_rule(doc_type: str) -> Optional[Rule]:
    """按 doc_type 定位规则；找不到返回 None（由调用方给出明确报错）。"""
    for rule in scan_rules():
        if rule.doc_type == doc_type:
            return rule
    return None


def template_path(relative: str) -> Path:
    """把规则里的 template 相对路径解析为 templates/ 下的绝对路径。"""
    return TEMPLATES_DIR / relative
