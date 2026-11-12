"""项目相关接口。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..division_import import apply_parsed_units, parse_division_workbook

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("", response_model=list[schemas.ProjectListItem])
def list_projects(db: Session = Depends(get_db)):
    return db.query(models.Project).order_by(models.Project.id).all()


@router.post("", response_model=schemas.ProjectOut, status_code=201)
def create_project(payload: schemas.ProjectCreate, db: Session = Depends(get_db)):
    obj = models.Project(name=payload.name, engineering_name=payload.engineering_name)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/{project_id}", response_model=schemas.ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.Project, project_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return obj


@router.put("/{project_id}", response_model=schemas.ProjectOut)
def update_project(
    project_id: int, payload: schemas.ProjectUpdate, db: Session = Depends(get_db)
):
    obj = db.get(models.Project, project_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


@router.put("/{project_id}/attributes", response_model=schemas.ProjectOut)
def replace_attributes(
    project_id: int,
    payload: list[schemas.ProjectAttributeIn],
    db: Session = Depends(get_db),
):
    """整体替换项目的自定义属性（档案卡中的非基础字段）。"""
    obj = db.get(models.Project, project_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    obj.attributes.clear()
    for item in payload:
        obj.attributes.append(
            models.ProjectAttribute(attr_key=item.attr_key, attr_value=item.attr_value)
        )
    db.commit()
    db.refresh(obj)
    return obj


@router.post("/{project_id}/import-division", response_model=schemas.DivisionImportResult)
async def import_division(
    project_id: int, request: Request, db: Session = Depends(get_db)
):
    """导入项目划分表：请求体直接是 xlsx 文件字节。

    第 1 行为标题行不识别；A 列单位工程名称及编号、B 列分部工程名称及编号、
    C 列单元工程名称、E 列单元工程编号，单元格内换行后为编号。
    """
    if db.get(models.Project, project_id) is None:
        raise HTTPException(status_code=404, detail="项目不存在")

    content = await request.body()
    if not content:
        raise HTTPException(status_code=400, detail="未收到文件内容，请重新选择项目划分表")

    try:
        parsed = parse_division_workbook(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not parsed:
        raise HTTPException(
            status_code=400,
            detail="未识别到任何单位工程，请核对表格是否为项目划分表模板格式",
        )

    stats = apply_parsed_units(db, project_id, parsed)
    return schemas.DivisionImportResult(**stats.__dict__)


@router.put("/{project_id}/default", response_model=schemas.ProjectOut)
def set_default_project(project_id: int, db: Session = Depends(get_db)):
    """把项目设为「默认项目」：软件启动时自动打开它。

    全库最多一条为默认，所以先把其它项目的标记清掉（同一次事务内完成）。
    """
    obj = db.get(models.Project, project_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    db.query(models.Project).filter(models.Project.id != project_id).update(
        {models.Project.is_default: False}, synchronize_session=False
    )
    obj.is_default = True
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/{project_id}/default", response_model=schemas.ProjectOut)
def clear_default_project(project_id: int, db: Session = Depends(get_db)):
    """取消「默认项目」标记（再次点击已选中的标签）。"""
    obj = db.get(models.Project, project_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    obj.is_default = False
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    obj = db.get(models.Project, project_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    db.delete(obj)
    db.commit()
