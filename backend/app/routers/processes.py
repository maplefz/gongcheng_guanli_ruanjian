"""工序接口。保存时调用 28 天龄期逻辑，并把混凝土信息推送到 Cloudflare KV。"""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas, test_blocks
from ..database import SessionLocal, get_db
from ..services import merge_concrete_remarks

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["processes"])

# 只有这几个字段变化才可能影响 KV 里的试块记录（备注、资料完成等不推送）
CONCRETE_FIELDS = ("is_concrete", "process_date", "concrete_grade", "concrete_location")


def _push_test_block(process_id: int) -> None:
    """后台推送混凝土试块记录：失败只记日志，绝不影响本地保存。"""
    if not test_blocks.push_enabled():
        return
    db = SessionLocal()
    try:
        obj = db.get(models.ProcessItem, process_id)
        if obj is None or not obj.is_concrete:
            return
        project = test_blocks.project_name(db, obj.cell_id)
        key = test_blocks.push_record(
            db, project, obj.process_date, obj.concrete_grade, obj.concrete_location
        )
        if key:
            logger.info("已推送混凝土试块记录 %s", key)
    except Exception as exc:  # noqa: BLE001 - 网络 / KV 配置缺失都不应影响保存
        logger.warning("推送混凝土试块记录失败：%s", exc)
    finally:
        db.close()


@router.get("/cells/{cell_id}/processes", response_model=list[schemas.ProcessOut])
def list_processes(cell_id: int, db: Session = Depends(get_db)):
    return (
        db.query(models.ProcessItem)
        .filter(models.ProcessItem.cell_id == cell_id)
        .order_by(models.ProcessItem.id)
        .all()
    )


@router.post("/processes", response_model=schemas.ProcessOut, status_code=201)
def create_process(
    payload: schemas.ProcessCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    if db.get(models.CellProject, payload.cell_id) is None:
        raise HTTPException(status_code=404, detail="所属单元工程不存在")
    remarks = merge_concrete_remarks(
        payload.remarks,
        payload.is_concrete,
        payload.process_date,
        payload.concrete_grade,
        payload.concrete_location,
    )
    obj = models.ProcessItem(
        cell_id=payload.cell_id,
        location_detail=payload.location_detail,
        process_date=payload.process_date,
        is_concrete=payload.is_concrete,
        concrete_grade=payload.concrete_grade,
        concrete_location=payload.concrete_location,
        is_completed=payload.is_completed,
        inspection_code=payload.inspection_code,
        remarks=remarks,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    background.add_task(_push_test_block, obj.id)
    return obj


@router.put("/processes/{process_id}", response_model=schemas.ProcessOut)
def update_process(
    process_id: int,
    payload: schemas.ProcessUpdate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    obj = db.get(models.ProcessItem, process_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="工序不存在")

    data = payload.model_dump(exclude_unset=True)
    for key in (
        "location_detail",
        "process_date",
        "is_concrete",
        "concrete_grade",
        "concrete_location",
        "is_completed",
        "inspection_code",
    ):
        if key in data:
            setattr(obj, key, data[key])

    # 依据最新值重新应用混凝土 28 天龄期逻辑
    obj.remarks = merge_concrete_remarks(
        data.get("remarks", obj.remarks),
        obj.is_concrete,
        obj.process_date,
        obj.concrete_grade,
        obj.concrete_location,
    )

    db.commit()
    db.refresh(obj)
    # 只改备注 / 资料完成 / 施工部位时不动 KV；混凝土相关字段变了才推送
    if any(key in data for key in CONCRETE_FIELDS):
        background.add_task(_push_test_block, obj.id)
    return obj


@router.delete("/processes/{process_id}", status_code=204)
def delete_process(process_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.ProcessItem, process_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="工序不存在")
    db.delete(obj)
    db.commit()
