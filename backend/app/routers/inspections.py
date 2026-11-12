"""送检管理接口：送检记录的增删改查 + 由 YAML 生成的送检指南。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import inspection_guide, models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/inspections", tags=["inspections"])


@router.get("/guide", response_model=schemas.InspectionGuideOut)
def get_inspection_guide(
    project_id: int = Query(..., description="数据库项目 id，用于取项目专属条目"),
    refresh: bool = Query(False, description="true = 忽略缓存，强制重新解析 YAML"),
    db: Session = Depends(get_db),
):
    """送检指南：YAML 无改动时直接返回缓存，只有内容变了才重新生成。"""
    project = db.get(models.Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    # 项目专属条目的键是项目简称（与顶栏一致），不是 id
    return inspection_guide.build_guide(project.name, refresh=refresh)


@router.get("", response_model=list[schemas.InspectionRecordOut])
def list_records(project_id: int = Query(...), db: Session = Depends(get_db)):
    """某个项目的送检记录，按送检日期倒序（未填日期的排最后）。"""
    return (
        db.query(models.InspectionRecord)
        .filter(models.InspectionRecord.project_id == project_id)
        .order_by(
            models.InspectionRecord.send_date.is_(None),
            models.InspectionRecord.send_date.desc(),
            models.InspectionRecord.id.desc(),
        )
        .all()
    )


@router.post("", response_model=schemas.InspectionRecordOut, status_code=201)
def create_record(payload: schemas.InspectionRecordCreate, db: Session = Depends(get_db)):
    if db.get(models.Project, payload.project_id) is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    name = payload.project.strip()
    if not name:
        raise HTTPException(status_code=400, detail="请填写送检项目")
    now = datetime.now()
    obj = models.InspectionRecord(
        project_id=payload.project_id,
        project=name,
        send_date=payload.send_date,
        created_at=now,
        updated_at=now,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/{record_id}", response_model=schemas.InspectionRecordOut)
def update_record(
    record_id: int, payload: schemas.InspectionRecordUpdate, db: Session = Depends(get_db)
):
    obj = db.get(models.InspectionRecord, record_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="送检记录不存在")
    changes = payload.model_dump(exclude_unset=True)
    if "project" in changes:
        name = (changes["project"] or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="送检项目不能为空")
        changes["project"] = name
    for key, value in changes.items():
        setattr(obj, key, value)
    obj.updated_at = datetime.now()
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/{record_id}", status_code=204)
def delete_record(record_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.InspectionRecord, record_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="送检记录不存在")
    db.delete(obj)
    db.commit()
