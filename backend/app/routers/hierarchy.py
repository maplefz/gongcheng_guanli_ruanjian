"""工程层级接口：单位工程 / 分部工程 / 单元工程。

三层是完全同构的 CRUD（按上级 id 列表 + 新建 / 修改 / 删除），原先拆成三个文件，
每次加字段要同时改三处；合并后「层级结构」这一件事集中在一个文件里。
工序（processes）有混凝土龄期与 KV 推送等业务规则，仍单独成文件。

路由与调用方完全不变：/api/projects/{id}/units、/api/units/{id} 等。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api", tags=["hierarchy"])


# ---------------- 单位工程 ----------------
@router.get("/projects/{project_id}/units", response_model=list[schemas.UnitOut])
def list_units(project_id: int, db: Session = Depends(get_db)):
    return (
        db.query(models.UnitProject)
        .filter(models.UnitProject.project_id == project_id)
        .order_by(models.UnitProject.id)
        .all()
    )


@router.post("/units", response_model=schemas.UnitOut, status_code=201)
def create_unit(payload: schemas.UnitCreate, db: Session = Depends(get_db)):
    if db.get(models.Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail="所属项目不存在")
    obj = models.UnitProject(
        project_id=payload.project_id, name=payload.name, code=payload.code
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.put("/units/{unit_id}", response_model=schemas.UnitOut)
def update_unit(unit_id: int, payload: schemas.UnitUpdate, db: Session = Depends(get_db)):
    obj = db.get(models.UnitProject, unit_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="单位工程不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/units/{unit_id}", status_code=204)
def delete_unit(unit_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.UnitProject, unit_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="单位工程不存在")
    db.delete(obj)
    db.commit()


# ---------------- 分部工程 ----------------
@router.get("/units/{unit_id}/divisions", response_model=list[schemas.DivisionOut])
def list_divisions(unit_id: int, db: Session = Depends(get_db)):
    return (
        db.query(models.DivisionProject)
        .filter(models.DivisionProject.unit_id == unit_id)
        .order_by(models.DivisionProject.id)
        .all()
    )


@router.post("/divisions", response_model=schemas.DivisionOut, status_code=201)
def create_division(payload: schemas.DivisionCreate, db: Session = Depends(get_db)):
    if db.get(models.UnitProject, payload.unit_id) is None:
        raise HTTPException(status_code=404, detail="所属单位工程不存在")
    obj = models.DivisionProject(
        unit_id=payload.unit_id,
        name=payload.name,
        code=payload.code,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.put("/divisions/{division_id}", response_model=schemas.DivisionOut)
def update_division(
    division_id: int, payload: schemas.DivisionUpdate, db: Session = Depends(get_db)
):
    obj = db.get(models.DivisionProject, division_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="分部工程不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/divisions/{division_id}", status_code=204)
def delete_division(division_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.DivisionProject, division_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="分部工程不存在")
    db.delete(obj)
    db.commit()


# ---------------- 单元工程 ----------------
@router.get("/divisions/{division_id}/cells", response_model=list[schemas.CellOut])
def list_cells(division_id: int, db: Session = Depends(get_db)):
    return (
        db.query(models.CellProject)
        .filter(models.CellProject.division_id == division_id)
        .order_by(models.CellProject.id)
        .all()
    )


@router.post("/cells", response_model=schemas.CellOut, status_code=201)
def create_cell(payload: schemas.CellCreate, db: Session = Depends(get_db)):
    if db.get(models.DivisionProject, payload.division_id) is None:
        raise HTTPException(status_code=404, detail="所属分部工程不存在")
    obj = models.CellProject(
        division_id=payload.division_id,
        name=payload.name,
        unit_code=payload.unit_code,
        code=payload.code,
        inspection_date=payload.inspection_date,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.put("/cells/{cell_id}", response_model=schemas.CellOut)
def update_cell(cell_id: int, payload: schemas.CellUpdate, db: Session = Depends(get_db)):
    obj = db.get(models.CellProject, cell_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="单元工程不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/cells/{cell_id}", status_code=204)
def delete_cell(cell_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.CellProject, cell_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="单元工程不存在")
    db.delete(obj)
    db.commit()
