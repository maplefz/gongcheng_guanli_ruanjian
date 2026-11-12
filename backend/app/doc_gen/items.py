"""检测项目（items）→ 表单字段 / 上下文数值 / 表格行块。

两种用法：

1) **简易模式**（旧规则，如 `rules/土方.yaml`）

    items:
      - key: slope
        category: general      # control 主控 / general 一般
        label: 边坡平均坡度
        design: "1:1.5"
        count: 10
        offset: 0.01
        tolerance: 0.01        # 不填则取 offset

   每项自动展开成「设计值 / 测点数 / 偏移范围」三个表单字段。

2) **工程模式**（基坑土方开挖这类按规范取值的表）

    items:
      - key: slope
        category: general
        label: 边坡平均坡度
        design_field: slope_design      # 设计值取哪个表单字段
        design_display: "1:{design}"    # 表里「设计值」列怎么显示
        count_expr: "ceil(slope_length / 5) * 3"   # 测点数公式
        mode: ratio                     # absolute / offset / ratio
        pass: [0.02, 0.10]              # 合格值区间（ratio/offset 为相对设计值的增量）
        fail: [-0.08, -0.02]            # 不合格值区间，可写多段 [[..],[..]]；不写则无不合格点
        fail_ratio: 0.1                 # 不合格点比例（主控必须为 0）
        value_format: "1:{v}"           # 实测值显示格式
        aliases:                        # 注入上下文的占位符名
          count: 边坡检查点数
          rate: 边坡合格率
          text: 边坡
          sup_text: 监理边坡

   规则里写 `items_auto_fields: false` 可关闭自动三字段，全部输入项自己用
   `form_fields` + `section` 声明（窗口分区标题、小字说明、popup 提示）。

无论哪种模式，`build_item_blocks(rule_data, form_values, scope)` 都按
「测点数 > 0 才生成、项次按类别重新编号」的规则产出表格块。
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .table import ItemBlock, ItemPart, VALUES_PER_ROW

# 测点数 / 偏移在表单里的字段后缀
FIELD_SUFFIX_DESIGN = "design"
FIELD_SUFFIX_COUNT = "count"
FIELD_SUFFIX_OFFSET = "offset"

# 数值区间：单段 [lo, hi] 或多段 [[lo, hi], ...]
Band = Tuple[float, float]

# 工程模式里 count_expr 可用的额外函数
_MATH_NAMESPACE: Dict[str, Any] = {
    "ceil": math.ceil,
    "floor": math.floor,
    "sqrt": math.sqrt,
    "abs": abs,
    "max": max,
    "min": min,
    "round": round,
    "int": int,
    "float": float,
}


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _format_number(value: float) -> str:
    """数值转文本：最多 2 位小数，去掉无意义的尾随 0（1.50 → 1.5）。"""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _format_rate(passed: int, total: int) -> str:
    """合格率格式：**最多保留 2 位小数，末尾 0 不补**。

    25/25 → 100%、9/10 → 90%、39/40 → 97.5%、2/3 → 66.67%。

    计算用 Decimal + ROUND_HALF_UP，而不是 f"{x:.2f}"：
    后者在 0.005 边界按「银行家舍入」，3.125 会得到 3.12 而不是 3.13。
    """
    if total <= 0:
        return "0%"
    ratio = Decimal(passed) * 100 / Decimal(total)
    rounded = ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    text = format(rounded, "f")
    if "." in text:
        # 去掉末尾多余的 0，再去掉可能剩下的小数点（90.00 → 90）
        text = text.rstrip("0").rstrip(".")
    return f"{text}%"


def _rate_value(rate: str) -> float:
    """把「83.33%」还原成 83.33，用于比较最小合格率。"""
    try:
        return float(str(rate).rstrip("%"))
    except (TypeError, ValueError):
        return 100.0


# --------------------------------------------------------------------------
# 表单字段展开
# --------------------------------------------------------------------------


def expand_form_fields(rule_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把 items 展开成普通 form_fields，前端无需为「检测项目」写专用控件。

    每项生成三个字段：设计值 / 测点数 / 偏移范围。
    规则写 `items_auto_fields: false` 时只返回手写的 form_fields（工程模式）。
    """
    fields: List[Dict[str, Any]] = list(rule_data.get("form_fields") or [])
    if rule_data.get("items_auto_fields") is False:
        return fields

    items = rule_data.get("items") or []
    if not isinstance(items, list):
        return fields

    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        label = str(item.get("label") or key)
        if not key:
            continue
        if item.get("auto_fields") is False:
            continue
        category = str(item.get("category") or "general")
        prefix = "主控项目" if category == "control" else "一般项目"

        fields.append(
            {
                "key": f"{key}_{FIELD_SUFFIX_DESIGN}",
                "label": f"{label}·设计值",
                "type": "text",
                "default": item.get("design", ""),
                "help": f"{prefix}：{label} 的设计要求，留空则该列不填",
            }
        )
        fields.append(
            {
                "key": f"{key}_{FIELD_SUFFIX_COUNT}",
                "label": f"{label}·测点数",
                "type": "number",
                "default": item.get("count", 0),
                "help": "填 0 表示不做该项，整块（含项次）不会出现在表里；超过 10 个自动增加一行",
            }
        )
        fields.append(
            {
                "key": f"{key}_{FIELD_SUFFIX_OFFSET}",
                "label": f"{label}·偏移范围",
                "type": "number",
                "default": item.get("offset", 0),
                "help": "实测值在设计值 ± 该范围内自动生成",
            }
        )
    return fields


# --------------------------------------------------------------------------
# 确定性伪随机：同一份输入每次生成同样的数值（便于复现与验收）
# --------------------------------------------------------------------------


def _make_rng(seed: str):
    state = 2166136261
    for char in seed:
        state = ((state ^ ord(char)) * 16777619) & 0xFFFFFFFF
    if not state:
        state = 12345

    def next_float() -> float:
        nonlocal state
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        return state / 0x7FFFFFFF

    return next_float


def _normalize_bands(raw: Any) -> List[Band]:
    """把 [lo, hi] / [[lo,hi],...] / [] 统一成区间列表。"""
    if not raw:
        return []
    if (
        isinstance(raw, (list, tuple))
        and len(raw) == 2
        and all(isinstance(v, (int, float)) for v in raw)
    ):
        return [(float(raw[0]), float(raw[1]))]
    bands: List[Band] = []
    for band in raw:
        if isinstance(band, (list, tuple)) and len(band) == 2:
            bands.append((float(band[0]), float(band[1])))
    return bands


def _all_ints(value: float, bands: Sequence[Band]) -> bool:
    """设计值与区间端点都是整数时，实测值按整数输出（宽度 / 高程这类）。"""
    if abs(value - round(value)) > 1e-9:
        return False
    for lo, hi in bands:
        if abs(lo - round(lo)) > 1e-9 or abs(hi - round(hi)) > 1e-9:
            return False
    return True


def _pick(bands: Sequence[Band], rng) -> Band:
    index = int(rng() * len(bands))
    return bands[min(index, len(bands) - 1)]


def _format_measured(value: float, ints: bool, template: str, decimals: Optional[int] = None) -> str:
    if decimals is not None:
        text = f"{value:.{decimals}f}"
    elif ints:
        text = str(int(round(value)))
    else:
        text = _format_number(round(value, 2))
    if template and "{v}" in template:
        return template.format(v=text)
    return text


def _gen_values(
    key: str,
    count: int,
    base: float,
    pass_bands: Sequence[Band],
    fail_bands: Sequence[Band],
    fail_count: int,
    mode: str,
    ints: bool,
    template: str,
    decimals: Optional[int] = None,
    seed_suffix: str = "",
) -> Tuple[List[str], int, List[bool]]:
    """按「合格区间 / 不合格区间 / 不合格点数」生成整组实测值。

    返回 (数值文本列表, 实际合格点数, 不合格标记列表)。不合格点均匀撒开，避免连续集中；
    第三个返回值与 values 一一对应，供表格给不合格值加下划线。
    """
    if count <= 0:
        return [], 0, []
    if mode == "absolute":
        base = 0.0

    rng = _make_rng(f"{key}|{count}|{base}|{seed_suffix}")
    fail_count = max(0, min(fail_count, count))

    # 均匀插入：i*count/fail_count 取整，保证不落在首尾且互不相邻
    fail_positions = set()
    if fail_count:
        stride = count / (fail_count + 1)
        for index in range(1, fail_count + 1):
            fail_positions.add(min(count - 1, max(0, int(round(stride * index)))))

    values: List[str] = []
    fails: List[bool] = []
    for index in range(count):
        is_fail = index in fail_positions and bool(fail_bands)
        bands = fail_bands if is_fail else pass_bands
        fails.append(is_fail)
        if not bands:
            values.append("")
            continue
        lo, hi = _pick(bands, rng)
        delta = lo + (hi - lo) * rng()
        if ints:
            delta = float(round(delta))
        value = delta if mode == "absolute" else base + delta
        values.append(_format_measured(value, ints, template, decimals))

    passed = count - len(fail_positions) if fail_bands else count
    return values, passed, fails


def _coerce_number(value: Any) -> Any:
    """表单值统一是字符串（input 输入框），表达式求值前把数字串还原成数值。"""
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


def _eval_expr(expr: str, namespace: Dict[str, Any]) -> Optional[float]:
    """求值 count_expr；表达式写错或变量缺失时返回 None（当作「不做该项」）。"""
    scope: Dict[str, Any] = {"__builtins__": {}}
    scope.update(_MATH_NAMESPACE)
    scope.update({key: _coerce_number(value) for key, value in namespace.items()})
    try:
        return float(eval(expr, scope))  # noqa: S307  受限命名空间，无内置函数
    except Exception:  # noqa: BLE001  表达式依赖的字段没填时按「未填」处理
        return None


def _resolve_variant(item: Dict[str, Any], form_values: Dict[str, Any]) -> Dict[str, Any]:
    """按 variants[].when 选出当前生效的参数（如 有/无结构要求、有/无垫层）。"""
    variants = item.get("variants")
    if not isinstance(variants, list):
        return item
    for variant in variants:
        if not isinstance(variant, dict):
            continue
        when = variant.get("when") or {}
        field = when.get("field")
        if not field:
            continue
        current = form_values.get(field, item.get("default"))
        expected = when.get("equals")
        if isinstance(current, bool) or isinstance(expected, bool):
            match = bool(current) == bool(expected)
        else:
            match = str(current) == str(expected)
        if match:
            merged = dict(item)
            merged.update({k: v for k, v in variant.items() if k != "when"})
            return merged
    return item


def _design_text(item: Dict[str, Any], design: float, has_design: bool) -> str:
    """设计值列文本：design_decimals 决定小数位，design_display 决定格式（如 1:{design}）。"""
    if not has_design:
        return ""
    decimals = item.get("design_decimals")
    if decimals is not None:
        text = f"{design:.{int(decimals)}f}"
    else:
        text = _format_number(round(design, 3))
    template = str(item.get("design_display") or "")
    if not template:
        return text
    return template.format(design=text, unit=item.get("unit") or "")


# --------------------------------------------------------------------------
# 工程模式：算出一份「检测项目数据」，供上下文与表格共用
# --------------------------------------------------------------------------


def _compute_conf(
    conf: Dict[str, Any],
    form_values: Dict[str, Any],
    seed_key: str,
    default_sup_ratio: float,
) -> Dict[str, Any]:
    """按单个配置算出一项的测点数 / 实测值 / 合格率（普通项与复合项的子项共用）。"""
    raw_design = str(
        form_values.get(conf.get("design_field") or "", conf.get("design", "")) or ""
    ).strip()
    design = _to_float(raw_design, 0.0)
    has_design = bool(raw_design)

    if conf.get("design_expr"):
        computed = _eval_expr(str(conf["design_expr"]), form_values)
        if computed is None:
            has_design = False
        else:
            design = float(computed)
            has_design = True

    count = 0
    if conf.get("count_field"):
        count = _to_int(form_values.get(str(conf["count_field"])), 0)
    elif conf.get("count_expr"):
        result = _eval_expr(str(conf["count_expr"]), form_values)
        count = _to_int(result, 0) if result is not None else 0
    else:
        count = _to_int(
            form_values.get(f"{seed_key}_{FIELD_SUFFIX_COUNT}", conf.get("count", 0)), 0
        )

    mode = str(conf.get("mode") or "offset")
    needs_design = mode in ("offset", "ratio") and bool(
        conf.get("design_field") or conf.get("design_expr")
    )
    if needs_design and not has_design:
        count = 0

    template = str(conf.get("value_format") or "{v}")
    decimals = conf.get("decimals")
    decimals = None if decimals is None else int(decimals)
    pass_bands = _normalize_bands(conf.get("pass"))
    fail_bands = _normalize_bands(conf.get("fail"))
    if conf.get("pass_pct"):
        pass_bands = [
            (lo * design, hi * design) for lo, hi in _normalize_bands(conf["pass_pct"])
        ]
    if conf.get("fail_pct"):
        fail_bands = [
            (lo * design, hi * design) for lo, hi in _normalize_bands(conf["fail_pct"])
        ]
    ints = decimals is None and _all_ints(design, list(pass_bands) + list(fail_bands))

    category = str(conf.get("category") or "general")
    if category == "control":
        fail_count = 0
    else:
        ratio = _to_float(conf.get("fail_ratio"), 0.1 if fail_bands else 0.0)
        fail_count = max(1, int(round(count * ratio))) if count >= 5 and fail_bands else 0
        fail_count = min(fail_count, int(count * 0.2))

    result: Dict[str, Any] = {
        "label": str(conf.get("label") or ""),
        "design": _design_text(conf, design, has_design) if count > 0 else "",
        "count": count,
        "values": [],
        "fails": [],
        "passed": 0,
        "rate": "",
        "sup_count": 0,
        "sup_values": [],
        "sup_fails": [],
        "sup_passed": 0,
        "sup_rate": "",
    }
    if count <= 0:
        return result

    values, passed, fails = _gen_values(
        seed_key, count, design, pass_bands, fail_bands, fail_count, mode, ints, template, decimals
    )
    sup_ratio = _to_float(conf.get("sup_ratio"), default_sup_ratio)
    sup_count = max(1, int(round(count * sup_ratio + 1e-9)))
    sup_fail = 0
    if category == "general" and sup_count >= 5 and fail_bands:
        sup_fail = max(1, int(round(sup_count * 0.1)))
        sup_fail = min(sup_fail, int(sup_count * 0.2))
    sup_values, sup_passed, sup_fails = _gen_values(
        seed_key, sup_count, design, pass_bands, fail_bands, sup_fail, mode, ints, template,
        decimals, seed_suffix="sup",
    )
    result.update(
        {
            "values": values,
            "fails": fails,
            "passed": passed,
            "rate": _format_rate(passed, count),
            "sup_count": sup_count,
            "sup_values": sup_values,
            "sup_fails": sup_fails,
            "sup_passed": sup_passed,
            "sup_rate": _format_rate(sup_passed, sup_count),
        }
    )
    return result


def compute_item_data(
    rule_data: Dict[str, Any],
    form_values: Optional[Dict[str, Any]] = None,
    scope: str = "self",
) -> List[Dict[str, Any]]:
    """按规则 items 计算每个检测项目的测点数、实测值、合格率。

    scope=self 为施工单位自检（实测记录表 / 检验表）；
    scope=supervisor 为监理见证（20%，最少 1 点，复测记录表 / 验收表）。
    """
    form_values = form_values or {}
    items = rule_data.get("items") or []
    if not isinstance(items, list):
        return []

    sup_ratio = _to_float(rule_data.get("supervisor_ratio", 0.2), 0.2)
    data: List[Dict[str, Any]] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        if not key:
            continue

        merged = _resolve_variant(item, form_values)
        category = str(merged.get("category") or "general")
        if category not in ("control", "general"):
            category = "general"

        if merged.get("parts"):
            # 复合项目（如护坡与格埂尺寸的宽/高）：各子项独立算值，合并点数据汇总
            parts_out: List[Dict[str, Any]] = []
            total = total_pass = sup_total = sup_ok = 0
            for idx, part in enumerate(merged["parts"]):
                conf = {**merged, **part}
                conf.pop("parts", None)
                part_data = _compute_conf(conf, form_values, f"{key}#{idx}", sup_ratio)
                parts_out.append(part_data)
                total += part_data["count"]
                total_pass += part_data["passed"]
                sup_total += part_data["sup_count"]
                sup_ok += part_data["sup_passed"]
            design_text = "；".join(
                f"{p.get('label') or ''}：{d['design']}"
                for p, d in zip(merged["parts"], parts_out)
                if d["count"] > 0 and d["design"]
            )
            data.append(
                {
                    "key": key,
                    "label": str(merged.get("label") or key),
                    "category": category,
                    "design": design_text if total else "",
                    "count": total,
                    "pass": total_pass,
                    "rate": _format_rate(total_pass, total),
                    "values": [],
                    "fails": [],
                    "parts": parts_out,
                    "sup_count": sup_total,
                    "sup_pass": sup_ok,
                    "sup_rate": _format_rate(sup_ok, sup_total),
                    "sup_values": [],
                    "sup_fails": [],
                    "sup_parts": [
                        {**p, "values": p["sup_values"], "fails": p["sup_fails"]}
                        for p in parts_out
                    ],
                    "aliases": merged.get("aliases") or {},
                }
            )
            continue

        conf = _compute_conf(merged, form_values, key, sup_ratio)
        data.append(
            {
                "key": key,
                "label": str(merged.get("label") or key),
                "category": category,
                "design": conf["design"],
                "count": conf["count"],
                "pass": conf["passed"],
                "rate": conf["rate"],
                "values": conf["values"],
                "fails": conf["fails"],
                "sup_count": conf["sup_count"],
                "sup_pass": conf["sup_passed"],
                "sup_rate": conf["sup_rate"],
                "sup_values": conf["sup_values"],
                "sup_fails": conf["sup_fails"],
                "aliases": merged.get("aliases") or {},
            }
        )
    return data


def build_item_context(
    rule_data: Dict[str, Any], form_values: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """把检测项目数据注入渲染上下文（占位符 + 最小合格率）。"""
    form_values = form_values or {}
    ctx: Dict[str, Any] = {}
    rates: List[str] = []

    for entry in compute_item_data(rule_data, form_values, "self"):
        key = entry["key"]
        count, passed, rate = entry["count"], entry["pass"], entry["rate"]
        sup_count, sup_pass, sup_rate = entry["sup_count"], entry["sup_pass"], entry["sup_rate"]

        values = {
            "count": count,
            "pass": passed,
            "rate": rate,
            "design": entry["design"],
            "text": f"共检测{count}点，合格{passed}点，详见检测记录表" if count else "",
            "sup_count": sup_count,
            "sup_pass": sup_pass,
            "sup_rate": sup_rate,
            "sup_text": f"见证检测{sup_count}点，合格{sup_pass}点，详见检测记录表" if sup_count else "",
            # 单项未填时，B.3/A.3 里对应行整体留空
            "empty": "" if count else "",
        }
        for name, value in values.items():
            ctx[f"{key}_{name}"] = value
        for name, alias in (entry.get("aliases") or {}).items():
            if name in values:
                ctx[str(alias)] = values[name]

        if entry["category"] == "general" and count:
            rates.append(rate)
            if not entry["aliases"].get("rate"):
                ctx.setdefault("监理" + key + "合格率", sup_rate)

    # B.3/A.3 结论里的「一般项目单项检验点合格率最小为 X%」
    if rates:
        smallest = min(rates, key=_rate_value)
        ctx["min_rate"] = smallest
        ctx["最小合格率"] = smallest
    else:
        ctx["min_rate"] = ""
        ctx["最小合格率"] = ""
    return ctx


# --------------------------------------------------------------------------
# 表格数据块
# --------------------------------------------------------------------------


def _generate_values(design: str, count: int, offset: float) -> List[str]:
    """简易模式：按设计值 ± offset 循环波动生成实测值。

    设计值不是数字时（如「/」「1:1.5」）返回空列表：这类项目的数据无法推算，
    宁可留空让用户打印后手填，也不编造数值。行数仍然按测点数生成。
    """
    try:
        base = float(design)
    except (TypeError, ValueError):
        return []

    pattern = (-1.0, 0.0, 1.0)
    values: List[str] = []
    for index in range(count):
        values.append(_format_number(base + offset * pattern[index % len(pattern)]))
    return values


def _calc_pass_rate(
    values: Sequence[str], design: str, tolerance: Optional[float], offset: float
) -> str:
    """合格率 = 落在允许偏差内的测点比例；无法判定的情况按 100% 处理。"""
    if not values:
        return "100%"
    try:
        base = float(design)
    except (TypeError, ValueError):
        # 设计值不是数字（如「/」），没有判定依据
        return "100%"

    limit = offset if tolerance is None else tolerance
    # 浮点误差容差：设计值 1.5、偏移 0.01 时，1.49 的实际差值可能是 0.010000000000000009，
    # 直接用 <= 会把本该合格的测点判成不合格。
    epsilon = 1e-9
    passed = 0
    for value in values:
        try:
            if abs(float(value) - base) <= limit + epsilon:
                passed += 1
        except (TypeError, ValueError):
            continue
    return _format_rate(passed, len(values))


def build_item_blocks(
    rule_data: Dict[str, Any],
    form_values: Optional[Dict[str, Any]],
    scope: str = "self",
) -> List[ItemBlock]:
    """按用户填写的测点数生成表格块；未填（测点数 ≤ 0）的项目直接跳过。

    scope=supervisor 时取监理见证点数与对应实测值（复测记录表）。
    """
    form_values = form_values or {}
    items = rule_data.get("items") or []
    if not isinstance(items, list):
        return []

    # 工程模式（有 count_field / count_expr / pass / fail 任一）走统一数据计算
    engineering = any(
        isinstance(item, dict)
        and any(item.get(flag) for flag in ("count_field", "count_expr", "pass", "fail", "variants"))
        for item in items
    )
    if engineering:
        counters: Dict[str, int] = {}
        blocks: List[ItemBlock] = []
        for entry in compute_item_data(rule_data, form_values, scope):
            count = entry["sup_count"] if scope == "supervisor" else entry["count"]
            if count <= 0:
                continue
            values = entry["sup_values"] if scope == "supervisor" else entry["values"]
            fails = entry["sup_fails"] if scope == "supervisor" else entry["fails"]
            rate = entry["sup_rate"] if scope == "supervisor" else entry["rate"]
            raw_parts = (entry.get("sup_parts") if scope == "supervisor" else entry.get("parts")) or []
            parts = [
                ItemPart(
                    label=str(p.get("label") or ""),
                    design=str(p.get("design") or ""),
                    values=list(p.get("values") or []),
                    fails=list(p.get("fails") or []),
                )
                for p in raw_parts
            ]
            counters[entry["category"]] = counters.get(entry["category"], 0) + 1
            blocks.append(
                ItemBlock(
                    marker=entry["category"],
                    category=entry["category"],
                    index=str(counters[entry["category"]]),
                    name=entry["label"],
                    design=entry["design"],
                    values=list(values),
                    fails=list(fails),
                    rate=rate,
                    parts=parts,
                )
            )
        return blocks

    counters = {}
    blocks = []

    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        if not key:
            continue

        count = _to_int(
            form_values.get(f"{key}_{FIELD_SUFFIX_COUNT}", item.get("count", 0)),
            0,
        )
        if count <= 0:
            # 没填 → 整块不生成，项次不占号
            continue

        design = str(
            form_values.get(f"{key}_{FIELD_SUFFIX_DESIGN}", item.get("design", "")) or ""
        ).strip()
        offset = _to_float(
            form_values.get(f"{key}_{FIELD_SUFFIX_OFFSET}", item.get("offset", 0)), 0.0
        )
        tolerance_raw = item.get("tolerance")
        tolerance = None if tolerance_raw is None else _to_float(tolerance_raw, 0.0)

        values = _generate_values(design, count, offset)
        rate = _calc_pass_rate(values, design, tolerance, offset)

        category = str(item.get("category") or "general")
        if category not in ("control", "general"):
            category = "general"
        counters[category] = counters.get(category, 0) + 1

        blocks.append(
            ItemBlock(
                marker=category,
                category=category,
                index=str(counters[category]),
                name=str(item.get("label") or key),
                design=design,
                values=values,
                rate=rate,
            )
        )

    return blocks


def rows_per_block(count: int) -> int:
    """供规则校验/前端提示：给定测点数需要几行。"""
    return max(1, math.ceil(max(count, 1) / VALUES_PER_ROW))
