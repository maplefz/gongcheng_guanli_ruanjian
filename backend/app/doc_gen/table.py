"""表格数据区生成：按检测项目克隆原型行、填值并建立纵向合并。

为什么不用 docxtpl 的 `{%tr for %}`：
它只能整行复制，无法在 `w:tcPr` 里建立 `w:vMerge` 关系。生成出来的多行只是
「文本重复」，视觉上是彼此分开的行，而不是跨行的合并单元格。

工作方式（约定式改造）：
1. 模板数据区只保留带标记的原型行，例如首列写 `[[CTRL_ROW]]` / `[[GEN_ROW]]`；
2. 表头占位符仍由 docxtpl 渲染（本模块不碰）；
3. 本模块负责：定位原型行 → 按检测项目逐块克隆 → 填值 → 纵向合并 → 删除原型行。
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

# 合格率列里「非首行」的占位文本：与示例表一致，只保留百分号
RATE_INHERIT_TEXT = "%"

# 每个数据行最多容纳的实测值个数
VALUES_PER_ROW = 10


@dataclass
class ItemPart:
    """复合检测项目的一个子项（如「护坡与格埂尺寸」的宽 / 高）。

    子项各自有自己的设计值、实测值与不合格标记，渲染时占若干行，
    检测项目名、项次、合格率跨全部子项合并。
    """

    label: str = ""
    design: str = ""
    values: List[str] = field(default_factory=list)
    fails: List[bool] = field(default_factory=list)


@dataclass
class ItemBlock:
    """一个检测项目 = 一组需要纵向合并的数据行。"""

    marker: str  # 使用哪条原型行：control / general
    category: str  # 类别显示文本，如「主控项目」
    index: str  # 项次（类别内从 1 开始）
    name: str  # 检测项目名称
    design: str  # 设计值
    values: List[str] = field(default_factory=list)  # 全部实测值（未分行）
    rate: str = ""  # 合格率，只写在该项目第一行
    # 与 values 一一对应：True 表示该点不合格，导出时加下划线
    fails: List[bool] = field(default_factory=list)
    # 复合项目（宽 / 高）：非空时按子项分行，设计值也按子项分开
    parts: List[ItemPart] = field(default_factory=list)

    @property
    def composite(self) -> bool:
        return bool(self.parts)

    def _rows(self) -> List[Tuple[ItemPart, int]]:
        """展开成 [(子项, 子项内第几行)]；每行最多 VALUES_PER_ROW 个实测值。"""
        parts = self.parts or [ItemPart("", self.design, self.values, self.fails)]
        rows: List[Tuple[ItemPart, int]] = []
        for part in parts:
            total = max(1, math.ceil((len(part.values) or 1) / VALUES_PER_ROW))
            for row in range(total):
                rows.append((part, row))
        return rows or [(ItemPart("", self.design, self.values, self.fails), 0)]

    @property
    def row_count(self) -> int:
        return len(self._rows())

    def row_slice(self, row: int) -> List[str]:
        part, inner = self._rows()[row]
        start = inner * VALUES_PER_ROW
        return part.values[start : start + VALUES_PER_ROW]

    def fail_slice(self, row: int) -> List[bool]:
        part, inner = self._rows()[row]
        start = inner * VALUES_PER_ROW
        return part.fails[start : start + VALUES_PER_ROW]

    def design_for_row(self, row: int) -> str:
        """该行要写的设计值：复合项目按子项，普通项目只在首行写。"""
        if not self.composite:
            return self.design if row == 0 else ""
        part, inner = self._rows()[row]
        return part.design if inner == 0 else ""

    def is_part_first_row(self, row: int) -> bool:
        return self._rows()[row][1] == 0


@dataclass
class TableSpec:
    """数据区的结构约定（来自规则文件的 table 段）。"""

    table_index: int = 0
    markers: Dict[str, str] = field(
        default_factory=lambda: {"control": "[[CTRL_ROW]]", "general": "[[GEN_ROW]]"}
    )
    # tc 索引（注意不是 grid 列索引：实测值第 5 格 gridSpan=2）
    col_category: int = 0
    col_index: int = 1
    col_name: int = 2
    col_design: int = 3
    col_values: List[int] = field(default_factory=lambda: [4, 5, 6, 7, 8, 9, 10, 11, 12, 13])
    col_rate: int = 14
    # 每个项目内部纵向合并的列（项次 / 检测项目 / 设计值）
    merge_columns: List[int] = field(default_factory=lambda: [1, 2, 3])
    # 整个类别合并的列（主控项目 / 一般项目竖排文字）
    category_column: int = 0
    category_labels: Dict[str, str] = field(
        default_factory=lambda: {"control": "主控项目", "general": "一般项目"}
    )
    # 合格率列是否跟着项目一起纵向合并（同一项目只占 1 格）
    rate_merge: bool = True

    @classmethod
    def from_rule(cls, data: Optional[Dict[str, Any]]) -> "TableSpec":
        data = data or {}
        spec = cls()
        spec.table_index = int(data.get("table_index", spec.table_index))
        if isinstance(data.get("markers"), dict):
            spec.markers = {str(k): str(v) for k, v in data["markers"].items()}
        if isinstance(data.get("columns"), dict):
            cols = data["columns"]
            spec.col_category = int(cols.get("category", spec.col_category))
            spec.col_index = int(cols.get("index", spec.col_index))
            spec.col_name = int(cols.get("name", spec.col_name))
            spec.col_design = int(cols.get("design", spec.col_design))
            if isinstance(cols.get("values"), list):
                spec.col_values = [int(v) for v in cols["values"]]
            spec.col_rate = int(cols.get("rate", spec.col_rate))
        if isinstance(data.get("merge_columns"), list):
            spec.merge_columns = [int(v) for v in data["merge_columns"]]
        if "category_column" in data:
            spec.category_column = int(data["category_column"])
        if isinstance(data.get("category_labels"), dict):
            spec.category_labels = {str(k): str(v) for k, v in data["category_labels"].items()}
        if "rate_merge" in data:
            spec.rate_merge = bool(data["rate_merge"])
        return spec


def _read_cell_text(tc) -> str:
    return "".join(node.text or "" for node in tc.iter(qn("w:t"))).strip()


def _apply_underline(run, underline: bool) -> None:
    """给 run 打开/关闭单下划线（不合格实测值的标记）。"""
    rpr = run.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        run.insert(0, rpr)
    for old in rpr.findall(qn("w:u")):
        rpr.remove(old)
    if underline:
        node = OxmlElement("w:u")
        node.set(qn("w:val"), "single")
        rpr.append(node)


def _set_cell_text(tc, text: str, underline: bool = False) -> None:
    """替换单元格文字，保留第一个 run 的字符格式（字体 / 字号 / 加粗）。

    underline=True 时给该 run 加单下划线，用于标记不合格的实测值。
    """
    runs = tc.findall(".//" + qn("w:r"))
    if not runs:
        paragraph = tc.find(qn("w:p"))
        if paragraph is None:
            paragraph = OxmlElement("w:p")
            tc.append(paragraph)
        run = OxmlElement("w:r")
        node = OxmlElement("w:t")
        node.text = text or ""
        node.set(qn("xml:space"), "preserve")
        run.append(node)
        paragraph.append(run)
        _apply_underline(run, underline)
        return

    first = runs[0]
    nodes = first.findall(qn("w:t"))
    for extra in nodes[1:]:
        first.remove(extra)
    if nodes:
        nodes[0].text = text or ""
        nodes[0].set(qn("xml:space"), "preserve")
    else:
        node = OxmlElement("w:t")
        node.text = text or ""
        node.set(qn("xml:space"), "preserve")
        first.append(node)
    for run in runs[1:]:
        run.getparent().remove(run)
    _apply_underline(first, underline)


def _set_vmerge(tc, first: bool) -> None:
    """设置纵向合并：first=True 为合并起点，否则为延续格。"""
    tc_pr = tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:vMerge")):
        tc_pr.remove(old)
    vmerge = OxmlElement("w:vMerge")
    if first:
        vmerge.set(qn("w:val"), "restart")
    tc_pr.append(vmerge)


def _merge_rows(rows: Sequence[Any], columns: Sequence[int]) -> None:
    """把一组行的指定列纵向合并；只有一行时不做处理（单行无需合并）。"""
    if len(rows) <= 1:
        return
    for col in columns:
        for position, tr in enumerate(rows):
            _set_vmerge(tr.tc_lst[col], first=(position == 0))


def _find_prototype_rows(table, markers: Dict[str, str]) -> Dict[str, Any]:
    """按标记文本定位原型行；找不到时报明确错误，避免静默生成空表。"""
    found: Dict[str, Any] = {}
    for tr in table._tbl.tr_lst:
        if not tr.tc_lst:
            continue
        text = _read_cell_text(tr.tc_lst[0])
        for key, marker in markers.items():
            if marker and text == marker:
                found[key] = tr
    missing = [f"{key}({markers[key]})" for key in markers if key not in found]
    if missing:
        raise ValueError(
            "模板数据区缺少原型行标记：" + "、".join(missing) + "。"
            "请在数据区首列写入对应标记后重试。"
        )
    return found


def _check_columns(tr, spec: TableSpec) -> None:
    needed = max(
        [spec.col_category, spec.col_index, spec.col_name, spec.col_design, spec.col_rate]
        + list(spec.col_values)
    )
    if len(tr.tc_lst) <= needed:
        raise ValueError(
            f"原型行只有 {len(tr.tc_lst)} 个单元格，规则要求的列索引最大为 {needed}，请核对 table.columns 配置。"
        )


def fill_data_rows(
    source: Path,
    blocks: Sequence[ItemBlock],
    spec: TableSpec,
    destination: Path,
) -> None:
    """把已渲染好表头的文档读入，按 blocks 生成数据行，另存为 destination。"""
    document = Document(str(source))
    if spec.table_index >= len(document.tables):
        raise ValueError(f"模板里没有第 {spec.table_index + 1} 个表格，无法生成数据区")
    table = document.tables[spec.table_index]

    prototypes = _find_prototype_rows(table, spec.markers)
    for tr in prototypes.values():
        _check_columns(tr, spec)

    # 按标记分组，保持规则文件里的顺序（主控在前、一般在后）
    grouped: Dict[str, List[ItemBlock]] = {key: [] for key in spec.markers}
    for block in blocks:
        grouped.setdefault(block.marker, []).append(block)

    created: List[Any] = []

    for key, proto_tr in prototypes.items():
        group_blocks = grouped.get(key) or []
        if not group_blocks:
            continue

        anchor = proto_tr
        rows_in_category: List[Any] = []

        for block in group_blocks:
            block_rows: List[Any] = []
            for row_index in range(block.row_count):
                new_tr = copy.deepcopy(proto_tr)
                anchor.addnext(new_tr)
                anchor = new_tr
                block_rows.append(new_tr)
                created.append(new_tr)

                tcs = new_tr.tc_lst
                first_row = row_index == 0
                # 项目级字段只在第一行写，其余行靠合并单元格遮住
                _set_cell_text(tcs[spec.col_index], block.index if first_row else "")
                _set_cell_text(tcs[spec.col_name], block.name if first_row else "")
                _set_cell_text(tcs[spec.col_design], block.design_for_row(row_index))

                values = block.row_slice(row_index)
                fails = block.fail_slice(row_index)
                for offset, col in enumerate(spec.col_values):
                    text = values[offset] if offset < len(values) else ""
                    # 只有不合格的实测值加下划线，合格值与空值都不加
                    marked = bool(text) and offset < len(fails) and fails[offset]
                    _set_cell_text(tcs[col], text, underline=marked)

                if first_row:
                    _set_cell_text(tcs[spec.col_rate], block.rate)
                else:
                    # 合格率整列合并时，续行留空（内容会被合并遮住，写 "%" 反而脏数据）
                    _set_cell_text(
                        tcs[spec.col_rate], "" if spec.rate_merge else RATE_INHERIT_TEXT
                    )

            # 项目内部：项次 / 检测项目 / 设计值（+ 合格率列）纵向合并
            merge_cols = list(spec.merge_columns)
            if block.composite:
                # 复合项目（宽/高）的设计值按子项合并，不跨子项
                merge_cols = [c for c in merge_cols if c != spec.col_design]
            if spec.rate_merge and spec.col_rate not in merge_cols:
                merge_cols.append(spec.col_rate)
            _merge_rows(block_rows, merge_cols)
            if block.composite:
                start = 0
                for part in block.parts:
                    part_rows = max(1, math.ceil((len(part.values) or 1) / VALUES_PER_ROW))
                    _merge_rows(block_rows[start : start + part_rows], [spec.col_design])
                    start += part_rows
            rows_in_category.extend(block_rows)

        # 类别列（主控项目 / 一般项目）：整个类别合并成一块
        label = spec.category_labels.get(key, "")
        for tr in rows_in_category:
            _set_cell_text(tr.tc_lst[spec.col_category], "")
        if rows_in_category and label:
            _set_cell_text(rows_in_category[0].tc_lst[spec.col_category], label)
        _merge_rows(rows_in_category, [spec.category_column])

    if not created:
        raise ValueError("没有任何检测项目被填写，无法生成表格数据行")

    # 删除原型行：它们只是克隆模板，内容已由上面生成
    for tr in prototypes.values():
        parent = tr.getparent()
        if parent is not None:
            parent.remove(tr)

    document.save(str(destination))
