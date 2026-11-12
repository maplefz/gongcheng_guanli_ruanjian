"""渲染上下文组装：标准字段别名 + 对话框表单值 + derived 计算字段。

作用域 = 「单元工程 + 施工部位（ProcessItem.location_detail）」。

占位符体系：每个数据项挂上全部别名（英文名 / 中文名 / 短码），
模板里 `{{gcmc}}`、`{{工程名称}}`、`{{engineering_name}}` 等价。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import models

# 标准字段 → 别名（英文 canonical 为键，中文与短码为别名，见实现思路 6.2）
FIELD_ALIASES: Dict[str, List[str]] = {
    "engineering_name": [
        "engineering_name",
        "工程名称",
        "项目全称",
        "工程全称",
        "项目名称",
        "gcmc",
    ],
    "engineering_code": ["engineering_code", "工程编号", "gccode"],
    "unit_project": ["unit_project", "单位工程", "单位工程名称", "dwgc"],
    "unit_project_code": ["unit_project_code", "单位工程编号", "dwcode"],
    "separated_part_project": [
        "separated_part_project",
        "分部工程",
        "分部工程名称",
        "fbgc",
    ],
    "separated_part_project_code": [
        "separated_part_project_code",
        "分部工程编号",
        "fbcode",
    ],
    "separated_item_project": [
        "separated_item_project",
        "单元工程",
        "单元工程名称",
        "dygc",
    ],
    "separated_item_project_code": [
        "separated_item_project_code",
        "单元工程编号",
        "dycode",
    ],
    # 项目档案卡的参建单位与项目部/监理部（多行文本，换行原样进入上下文）
    "contractor_unit": ["contractor_unit", "Contractor", "施工单位"],
    "supervision_unit": ["supervision_unit", "JLDW", "监理单位"],
    "contractor_short": ["contractor_short", "SGJC", "施工简称"],
    "supervision_short": ["supervision_short", "JLJC", "监理简称"],
    "deal_no": ["deal_no", "项目合同编号", "合同编号"],
    "project_dept": ["project_dept", "XMB", "项目部"],
    "supervision_dept": ["supervision_dept", "JLB", "监理部"],
    # 项目部 / 监理部的单行版（去掉换行符），与档案卡上的预览一致
    "project_dept_flat": ["project_dept_flat", "XMB_FLAT", "项目部单行"],
    "supervision_dept_flat": ["supervision_dept_flat", "JLB_FLAT", "监理部单行"],
    "working_procedue": ["working_procedue", "工序", "部位", "施工部位", "gx"],
    "dominant_item": ["dominant_item", "主控项目", "zk"],
    "general_item": ["general_item", "一般项目", "yb"],
    # 工序项自带的额外字段（实现思路 6.2 的 extra_fields 内置部分）
    "process_date": ["process_date", "施工日期", "日期"],
    "inspection_code": ["inspection_code", "报验单号"],
    "remarks": ["remarks", "备注"],
    "is_concrete": ["is_concrete", "是否混凝土"],
}

# derived 计算字段可用的内置函数白名单（沙箱：仅算术 / 序列 / 类型转换）
SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "range": range,
    "round": round,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
}


def collect_raw(db: Session, cell_id: int, location_detail: str) -> Dict[str, Any]:
    """按「单元工程 + 施工部位」聚合数据库数据，返回 canonical 真值字典。"""
    cell = db.get(models.CellProject, cell_id)
    if cell is None:
        raise ValueError("所属单元工程不存在")

    division = cell.division
    unit = division.unit if division else None
    project = unit.project if unit else None

    # 项目部 / 监理部存放在项目属性表（attr_key 为中文名），值原样保留换行符
    attributes = {}
    if project is not None:
        attributes = {attr.attr_key: (attr.attr_value or "") for attr in project.attributes}

    def flat(text: str) -> str:
        """去掉换行符，供「单行版」占位符使用。"""
        return text.replace("\r", "").replace("\n", "")

    processes = (
        db.query(models.ProcessItem)
        .filter(models.ProcessItem.cell_id == cell_id)
        .filter(models.ProcessItem.location_detail == location_detail)
        .order_by(models.ProcessItem.id)
        .all()
    )
    first = processes[0] if processes else None

    return {
        "engineering_name": project.engineering_name if project else "",
        "engineering_code": "",
        # 施工单位 / 监理单位取自档案卡的对应输入框
        "contractor_unit": project.unit_builder if project else "",
        "supervision_unit": project.unit_supervision if project else "",
        # 施工简称 / 监理简称取自项目属性表
        "contractor_short": attributes.get("施工简称", ""),
        "supervision_short": attributes.get("监理简称", ""),
        # 项目合同编号取自项目属性表
        "deal_no": attributes.get("项目合同编号", ""),
        # 项目部 / 监理部取自项目属性表，换行符原样保留，供模板占位符整体替换
        "project_dept": attributes.get("项目部", ""),
        "supervision_dept": attributes.get("监理部", ""),
        "project_dept_flat": flat(attributes.get("项目部", "")),
        "supervision_dept_flat": flat(attributes.get("监理部", "")),
        "unit_project": unit.name if unit else "",
        "unit_project_code": unit.code if unit else "",
        "separated_part_project": division.name if division else "",
        "separated_part_project_code": division.code if division else "",
        "separated_item_project": cell.name or "",
        "separated_item_project_code": cell.unit_code or "",
        "working_procedue": location_detail,
        "dominant_item": "",
        "general_item": "",
        "process_date": first.process_date if first else None,
        "inspection_code": first.inspection_code if first else "",
        "remarks": first.remarks if first else "",
        "is_concrete": first.is_concrete if first else False,
        "processes": [
            {
                "location_detail": item.location_detail,
                "process_date": item.process_date.isoformat() if item.process_date else "",
                "is_concrete": item.is_concrete,
                "is_completed": item.is_completed,
                "inspection_code": item.inspection_code or "",
                "remarks": item.remarks or "",
            }
            for item in processes
        ],
    }


def _coerce_number(value: Any) -> Any:
    """输入框回传的都是字符串，derived 表达式求值前把数字串还原成数值。"""
    if isinstance(value, bool) or not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return value
    try:
        number = float(text)
    except ValueError:
        return value
    return int(number) if number.is_integer() else number


def evaluate_derived(derived: Optional[List[dict]], ctx: Dict[str, Any]) -> Dict[str, Any]:
    """求值 derived[].expr，结果并入上下文。

    expr 用「受限命名空间」求值：只暴露 SAFE_BUILTINS，无 __import__ / open 等，
    可用算术、序列推导与白名单函数（如 `[round(base+i, 2) for i in range(n)]`）。
    """
    result: Dict[str, Any] = {}
    if not derived:
        return result
    for item in derived:
        key = item.get("key")
        expr = item.get("expr")
        if not key or not expr:
            continue
        namespace: Dict[str, Any] = {"__builtins__": SAFE_BUILTINS}
        namespace.update({name: _coerce_number(value) for name, value in ctx.items()})
        namespace.update(result)
        try:
            result[key] = eval(expr, namespace)  # noqa: S307  受限命名空间，见 docstring
        except Exception as exc:  # noqa: BLE001  规则文件写错时给出可读提示
            raise ValueError(f"derived 字段「{key}」表达式求值失败：{exc}") from exc
    return result


# 计量单位：数值 + 单位的组合字段（type: measure）
CUSTOM_UNIT = "自定义"
DEFAULT_UNIT = "m³"


def _compose_measure(field: Dict[str, Any], form_values: Dict[str, Any]) -> str:
    """把「数值 + 单位」拼成单元格文本；单位选「自定义」时只留数值。"""
    key = str(field.get("key") or "")
    value = form_values.get(key, field.get("default"))
    if value is None:
        value = ""
    unit = form_values.get(f"{key}_unit", field.get("default_unit") or DEFAULT_UNIT)
    unit_text = "" if str(unit) == CUSTOM_UNIT else str(unit or "")
    text = str(value).strip()
    return f"{text}{unit_text}" if text else ""


def build_context(
    raw: Dict[str, Any],
    form_fields: Optional[List[dict]] = None,
    form_values: Optional[Dict[str, Any]] = None,
    derived: Optional[List[dict]] = None,
) -> Dict[str, Any]:
    """组装渲染上下文：标准字段（含别名）→ 表单值（含 alias）→ derived 计算值。"""
    ctx: Dict[str, Any] = {}

    for canonical, aliases in FIELD_ALIASES.items():
        value = raw.get(canonical)
        # 缺失值统一成空串，避免模板里渲染出 "None"
        if value is None:
            value = ""
        for alias in aliases:
            ctx[alias] = value

    form_fields = form_fields or []
    form_values = form_values or {}
    for field in form_fields:
        key = field.get("key")
        if not key:
            continue
        # 数值 + 单位：{{单元工程量}} 渲染成「1200m³」，单位为「自定义」时只留数值
        if str(field.get("type") or "") == "measure":
            text = _compose_measure(field, form_values)
            ctx[key] = text
            ctx[f"{key}_raw"] = form_values.get(key, "")
            ctx[f"{key}_unit"] = form_values.get(f"{key}_unit", "")
            for alias in field.get("alias", []) or []:
                ctx[alias] = text
            continue

        value = form_values.get(key, field.get("default"))
        if value is None:
            value = ""
        ctx[key] = value
        for alias in field.get("alias", []) or []:
            ctx[alias] = value

    ctx.update(evaluate_derived(derived, ctx))
    return ctx
