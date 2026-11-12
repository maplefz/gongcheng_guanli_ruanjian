"""项目划分表（xlsx）识别与写库。

模板结构（第 1 行为标题行，不参与识别）：
  A 列：单位工程名称 + 换行 + 单位工程编号（纵向合并，覆盖其下属所有行）
  B 列：分部工程名称 + 换行 + 分部工程编号（按分部纵向合并）
  C 列：单元工程名称（与 D 列横向合并，值落在 C 列）
  E 列：单元工程编号

合并单元格的次要格子在 xlsx 里是空的，所以解析前先把主格的值铺满整个合并区域，
这样每一行都能取到它所属的单位工程与分部工程；单元格内的换行符则用来拆出名称与编号。
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import openpyxl
from sqlalchemy.orm import Session

from . import models

HEADER_ROWS = 1
COL_UNIT = 1
COL_DIVISION = 2
COL_CELL_NAME = 3
COL_CELL_CODE = 5


@dataclass
class ParsedCell:
    name: str
    unit_code: str = ""


@dataclass
class ParsedDivision:
    name: str
    code: str = ""
    cells: List[ParsedCell] = field(default_factory=list)


@dataclass
class ParsedUnit:
    name: str
    code: str = ""
    divisions: List[ParsedDivision] = field(default_factory=list)


@dataclass
class ImportStats:
    unit_total: int = 0
    division_total: int = 0
    cell_total: int = 0
    unit_created: int = 0
    division_created: int = 0
    cell_created: int = 0
    cell_updated: int = 0


def _text(value) -> str:
    """单元格文本：去掉首尾空白，换行符统一成 \n。"""
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def split_name_code(value) -> Tuple[str, str]:
    """把「名称\n编号」拆成 (名称, 编号)；只有名称时编号为空。"""
    lines = [line.strip() for line in _text(value).split("\n")]
    lines = [line for line in lines if line]
    if not lines:
        return "", ""
    return lines[0], " ".join(lines[1:])


def parse_division_workbook(content: bytes) -> List[ParsedUnit]:
    """解析项目划分表，返回单位工程 → 分部工程 → 单元工程 三级结构。"""
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    except Exception as exc:  # noqa: BLE001  openpyxl 抛出的异常类型较多，统一转成可读错误
        raise ValueError("无法解析该文件，请确认上传的是 .xlsx 格式的项目划分表") from exc

    sheet = workbook.worksheets[0]

    # 合并单元格：把主格值铺满整个区域，行与列都能按下标直接取到值
    filled: Dict[Tuple[int, int], object] = {}
    for rng in sheet.merged_cells.ranges:
        top_left = sheet.cell(row=rng.min_row, column=rng.min_col).value
        for row in range(rng.min_row, rng.max_row + 1):
            for col in range(rng.min_col, rng.max_col + 1):
                filled[(row, col)] = top_left

    def value_at(row: int, col: int):
        if (row, col) in filled:
            return filled[(row, col)]
        return sheet.cell(row=row, column=col).value

    units: List[ParsedUnit] = []
    unit_map: Dict[str, ParsedUnit] = {}
    division_map: Dict[Tuple[str, str], ParsedDivision] = {}

    for row in range(HEADER_ROWS + 1, sheet.max_row + 1):
        unit_raw = _text(value_at(row, COL_UNIT))
        if not unit_raw:
            continue
        unit = unit_map.get(unit_raw)
        if unit is None:
            name, code = split_name_code(unit_raw)
            unit = ParsedUnit(name=name, code=code)
            unit_map[unit_raw] = unit
            units.append(unit)

        division_raw = _text(value_at(row, COL_DIVISION))
        division = None
        if division_raw:
            key = (unit_raw, division_raw)
            division = division_map.get(key)
            if division is None:
                name, code = split_name_code(division_raw)
                division = ParsedDivision(name=name, code=code)
                division_map[key] = division
                unit.divisions.append(division)

        cell_name = _text(value_at(row, COL_CELL_NAME))
        if not cell_name or division is None:
            continue
        division.cells.append(
            ParsedCell(name=cell_name, unit_code=_text(value_at(row, COL_CELL_CODE)))
        )

    return units


def apply_parsed_units(db: Session, project_id: int, units: List[ParsedUnit]) -> ImportStats:
    """把解析结果写入数据库：同名的单位/分部工程复用，单元工程按编号（无编号时按名称）更新或新建。"""
    stats = ImportStats()

    for parsed_unit in units:
        stats.unit_total += 1
        unit = (
            db.query(models.UnitProject)
            .filter(models.UnitProject.project_id == project_id)
            .filter(models.UnitProject.name == parsed_unit.name)
            .first()
        )
        if unit is None:
            unit = models.UnitProject(
                project_id=project_id, name=parsed_unit.name, code=parsed_unit.code
            )
            db.add(unit)
            db.flush()
            stats.unit_created += 1
        elif parsed_unit.code and not unit.code:
            unit.code = parsed_unit.code

        for parsed_division in parsed_unit.divisions:
            stats.division_total += 1
            division = (
                db.query(models.DivisionProject)
                .filter(models.DivisionProject.unit_id == unit.id)
                .filter(models.DivisionProject.name == parsed_division.name)
                .first()
            )
            if division is None:
                division = models.DivisionProject(
                    unit_id=unit.id, name=parsed_division.name, code=parsed_division.code
                )
                db.add(division)
                db.flush()
                stats.division_created += 1
            elif parsed_division.code and not division.code:
                division.code = parsed_division.code

            for parsed_cell in parsed_division.cells:
                stats.cell_total += 1
                if parsed_cell.unit_code:
                    cell = (
                        db.query(models.CellProject)
                        .filter(models.CellProject.division_id == division.id)
                        .filter(models.CellProject.unit_code == parsed_cell.unit_code)
                        .first()
                    )
                else:
                    cell = (
                        db.query(models.CellProject)
                        .filter(models.CellProject.division_id == division.id)
                        .filter(models.CellProject.name == parsed_cell.name)
                        .first()
                    )
                if cell is None:
                    db.add(
                        models.CellProject(
                            division_id=division.id,
                            name=parsed_cell.name,
                            unit_code=parsed_cell.unit_code,
                        )
                    )
                    stats.cell_created += 1
                else:
                    cell.name = parsed_cell.name
                    cell.unit_code = parsed_cell.unit_code
                    stats.cell_updated += 1

    db.commit()
    return stats
