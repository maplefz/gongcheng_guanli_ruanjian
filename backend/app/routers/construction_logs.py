"""施工日志接口：按「项目 + 日期」读写，日期列表供日历小蓝点使用。

- 同一天重复保存 = 覆盖更新（数据库唯一约束兜底）；
- 内容全清空 = 删除该天记录，日期不再被标记，避免留下空日志。
"""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/construction-logs", tags=["construction-logs"])

CONTENT_FIELDS = (
    "weather",
    "temp_max",
    "temp_min",
    "production",
    "quality_safety",
    "materials",
)


def _require_project(project_id: int, db: Session) -> None:
    if db.get(models.Project, project_id) is None:
        raise HTTPException(status_code=404, detail="项目不存在")


def _find(project_id: int, log_date: date, db: Session):
    return (
        db.query(models.ConstructionLog)
        .filter(
            models.ConstructionLog.project_id == project_id,
            models.ConstructionLog.log_date == log_date,
        )
        .one_or_none()
    )


# 静态路径放在最前，避免以后新增 /{id} 时被当成路径参数吞掉
@router.get("/dates", response_model=list[str])
def list_logged_dates(project_id: int = Query(...), db: Session = Depends(get_db)):
    """该项目已填写日志的全部日期（升序），用于日期选择器打点。"""
    rows = (
        db.query(models.ConstructionLog.log_date)
        .filter(models.ConstructionLog.project_id == project_id)
        .order_by(models.ConstructionLog.log_date.asc())
        .all()
    )
    return [row[0].isoformat() for row in rows]


@router.get("", response_model=Optional[schemas.ConstructionLogOut])
def get_log(
    project_id: int = Query(...),
    log_date: date = Query(...),
    db: Session = Depends(get_db),
):
    """取某项目某天的日志；没填过返回 null，前端据此显示空表单。"""
    return _find(project_id, log_date, db)


@router.put("", response_model=Optional[schemas.ConstructionLogOut])
def save_log(payload: schemas.ConstructionLogSave, db: Session = Depends(get_db)):
    """保存/覆盖当天日志；六个字段都空则删除该天记录并返回 null。"""
    _require_project(payload.project_id, db)
    values = {key: (getattr(payload, key) or "") for key in CONTENT_FIELDS}
    obj = _find(payload.project_id, payload.log_date, db)

    if not any(str(value).strip() for value in values.values()):
        if obj is not None:
            db.delete(obj)
            db.commit()
        return None

    now = datetime.now()
    if obj is None:
        obj = models.ConstructionLog(
            project_id=payload.project_id,
            log_date=payload.log_date,
            created_at=now,
            **values,
        )
        db.add(obj)
    else:
        for key, value in values.items():
            setattr(obj, key, value)
    obj.updated_at = now
    db.commit()
    db.refresh(obj)
    return obj
