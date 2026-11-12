"""工序资料生成接口：部位类型选项、表单字段定义、以及生成下载。"""
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..doc_gen import context as doc_context
from ..doc_gen import engine, items as doc_items, locator

router = APIRouter(prefix="/api", tags=["doc-gen"])


class DocGenRequest(BaseModel):
    cell_id: int
    location_detail: str
    doc_type: str
    form_values: dict = Field(default_factory=dict)
    # 对话框 Switch：True = 合并导出，False = 打包 ZIP
    merge: bool = False
    # 预留：产物全部转 PDF 再合并成一个文件，前端暂未接入
    to_pdf: bool = False


@router.get("/doc-types")
def list_doc_types():
    """扫描 rules/ 生成两级 Cascader 树（一级 = 大类，二级 = 部位类型）。"""
    return locator.build_doc_type_tree()


@router.get("/doc-types/{doc_type}")
def get_doc_type(doc_type: str):
    """返回某个部位类型的对话框表单定义（表单字段 + 产物清单）。"""
    rule = locator.get_rule(doc_type)
    if rule is None:
        raise HTTPException(status_code=404, detail="部位类型不存在，请重新选择")
    return {
        "doc_type": rule.doc_type,
        "title": rule.title,
        "category": rule.category,
        # items（检测项目清单）在这里展开成普通表单字段，前端无需专用控件
        "form_fields": doc_items.expand_form_fields(rule.data),
        "documents": [
            {"name": item.get("name"), "kind": item.get("kind")}
            for item in rule.data.get("documents") or []
        ],
    }


@router.post("/doc-generate")
def generate_doc(payload: DocGenRequest, db: Session = Depends(get_db)):
    """按部位类型渲染文档，返回可下载的文件（合并的 Word 或打包 zip）。"""
    rule = locator.get_rule(payload.doc_type)
    if rule is None:
        raise HTTPException(
            status_code=404, detail="部位类型不存在或规则已被删除，请重新选择部位类型"
        )

    location = payload.location_detail.strip()
    if not location:
        raise HTTPException(status_code=400, detail="请先填写施工部位，再生成工序资料")

    try:
        raw = doc_context.collect_raw(db, payload.cell_id, location)
        ctx = engine.collect_context(raw, rule, payload.form_values)
        result = engine.generate_documents(
            rule, ctx, payload.merge, payload.to_pdf, form_values=payload.form_values
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    headers = {
        # 中文文件名按 RFC 5987 编码，避免 Content-Disposition 乱码
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(result.filename)}",
        # 请求了合并导出但产物含 Excel 会降级为 zip，前端据此提示
        "X-Doc-Degraded": "1" if result.degraded else "0",
        "Access-Control-Expose-Headers": "Content-Disposition, X-Doc-Degraded",
    }
    return Response(content=result.content, media_type="application/octet-stream", headers=headers)
