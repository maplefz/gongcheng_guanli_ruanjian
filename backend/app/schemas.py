"""Pydantic v2 请求/响应模型。所有写操作经此校验。"""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- 项目 ----------------
class ProjectAttributeIn(BaseModel):
    attr_key: str
    attr_value: Optional[str] = ""


class ProjectAttributeOut(ORMModel):
    id: int
    attr_key: str
    attr_value: Optional[str] = None


class ProjectCreate(BaseModel):
    name: str
    engineering_name: Optional[str] = ""


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    engineering_name: Optional[str] = None
    unit_construction: Optional[str] = None
    unit_design: Optional[str] = None
    unit_survey: Optional[str] = None
    unit_supervision: Optional[str] = None
    unit_builder: Optional[str] = None
    start_date: Optional[date] = None


class ProjectListItem(ORMModel):
    id: int
    name: Optional[str] = None
    engineering_name: Optional[str] = None
    is_default: bool = False


class ProjectOut(ORMModel):
    id: int
    name: Optional[str] = None
    engineering_name: Optional[str] = None
    unit_construction: Optional[str] = None
    unit_design: Optional[str] = None
    unit_survey: Optional[str] = None
    unit_supervision: Optional[str] = None
    unit_builder: Optional[str] = None
    start_date: Optional[date] = None
    is_default: bool = False
    attributes: List[ProjectAttributeOut] = []


class DivisionImportResult(BaseModel):
    """项目划分表导入结果：总量用于核对，created/updated 用于提示。"""

    unit_total: int
    division_total: int
    cell_total: int
    unit_created: int
    division_created: int
    cell_created: int
    cell_updated: int


# ---------------- 单位工程 ----------------
class UnitCreate(BaseModel):
    project_id: int
    name: str
    code: Optional[str] = ""


class UnitUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None


class UnitOut(ORMModel):
    id: int
    project_id: int
    name: Optional[str] = None
    code: Optional[str] = None


# ---------------- 分部工程 ----------------
class DivisionCreate(BaseModel):
    unit_id: int
    name: str
    code: Optional[str] = ""
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class DivisionUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class DivisionOut(ORMModel):
    id: int
    unit_id: int
    name: Optional[str] = None
    code: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


# ---------------- 单元工程 ----------------
class CellCreate(BaseModel):
    division_id: int
    name: str
    unit_code: Optional[str] = ""
    code: Optional[str] = ""
    inspection_date: Optional[date] = None


class CellUpdate(BaseModel):
    name: Optional[str] = None
    unit_code: Optional[str] = None
    code: Optional[str] = None
    inspection_date: Optional[date] = None


class CellOut(ORMModel):
    id: int
    division_id: int
    name: Optional[str] = None
    unit_code: Optional[str] = None
    code: Optional[str] = None
    inspection_date: Optional[date] = None


# ---------------- 工序 ----------------
class ProcessCreate(BaseModel):
    cell_id: int
    location_detail: str
    process_date: Optional[date] = None
    is_concrete: bool = False
    concrete_grade: Optional[str] = ""
    concrete_location: Optional[str] = ""
    is_completed: bool = False
    inspection_code: Optional[str] = ""
    remarks: Optional[str] = ""


class ProcessUpdate(BaseModel):
    location_detail: Optional[str] = None
    process_date: Optional[date] = None
    is_concrete: Optional[bool] = None
    concrete_grade: Optional[str] = None
    concrete_location: Optional[str] = None
    is_completed: Optional[bool] = None
    inspection_code: Optional[str] = None
    remarks: Optional[str] = None


class ProcessOut(ORMModel):
    id: int
    cell_id: int
    location_detail: Optional[str] = None
    process_date: Optional[date] = None
    is_concrete: Optional[bool] = False
    concrete_grade: Optional[str] = None
    concrete_location: Optional[str] = None
    is_completed: Optional[bool] = False
    inspection_code: Optional[str] = None
    remarks: Optional[str] = None


# ---------------- 送检管理 ----------------
class InspectionRecordCreate(BaseModel):
    project_id: int
    project: str
    send_date: Optional[date] = None


class InspectionRecordUpdate(BaseModel):
    """表格内联编辑：只传改动过的字段（exclude_unset）。"""

    project: Optional[str] = None
    send_date: Optional[date] = None
    report_date: Optional[date] = None
    report_no: Optional[str] = None
    result: Optional[str] = None
    remark: Optional[str] = None


class InspectionRecordOut(ORMModel):
    id: int
    project_id: int
    project: Optional[str] = None
    send_date: Optional[date] = None
    report_date: Optional[date] = None
    report_no: Optional[str] = None
    result: Optional[str] = None
    remark: Optional[str] = None
    updated_at: Optional[datetime] = None


class InspectionGuideRow(BaseModel):
    category: Optional[str] = None
    project: Optional[str] = None
    item: Optional[str] = None
    sample_count: Optional[str] = None
    standard: Optional[str] = None
    remark: Optional[str] = None


class InspectionGuideOut(BaseModel):
    """送检指南：rows 由 YAML 生成；cached=true 表示本次未重新解析。"""

    rows: List[InspectionGuideRow]
    version: str
    generated_at: Optional[datetime] = None
    cached: bool = False
    error: Optional[str] = None


# ---------------- 施工日志 ----------------
class ConstructionLogSave(BaseModel):
    """保存某项目某天的施工日志（同日重复保存走覆盖更新）。"""

    project_id: int
    log_date: date
    weather: Optional[str] = ""
    temp_max: Optional[str] = ""
    temp_min: Optional[str] = ""
    production: Optional[str] = ""
    quality_safety: Optional[str] = ""
    materials: Optional[str] = ""


class ConstructionLogOut(ORMModel):
    id: int
    project_id: int
    log_date: date
    weather: Optional[str] = None
    temp_max: Optional[str] = None
    temp_min: Optional[str] = None
    production: Optional[str] = None
    quality_safety: Optional[str] = None
    materials: Optional[str] = None
    updated_at: Optional[datetime] = None
