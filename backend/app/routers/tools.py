"""小工具接口：把多份 docx 按用户指定顺序合并成一份。

合并引擎复用 ``doc_gen.merge.merge_documents``（docxcompose + 换页符 + 样式对齐固化），
与「生成工序资料」用的是同一套逻辑，避免两处行为不一致。
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response

from ..doc_gen.merge import merge_documents

router = APIRouter(prefix="/api/tools", tags=["tools"])

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# 单份 50MB、合计 200MB：合并是在内存 + 临时目录里做的，设上限避免误传大文件把进程拖垮
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024


@router.post("/merge-docs")
async def merge_docs(files: list[UploadFile] = File(...)):
    """按 ``files`` 的顺序合并 docx，返回合并后的单个 Word 文件。

    前端把用户排序后的文件依次 append 到 FormData，所以**表单顺序即合并顺序**。
    每份后续文档在第一个段落开头插入换页符（由 merge_documents 负责），
    不会出现「后一个文件紧接在前一个文件末尾」。
    """
    if not files:
        raise HTTPException(status_code=400, detail="请至少选择一个 docx 文档")

    total = 0
    with tempfile.TemporaryDirectory(prefix="merge-docs-") as tmp_dir:
        tmp = Path(tmp_dir)
        paths: list[Path] = []
        for index, upload in enumerate(files):
            name = (upload.filename or "").strip()
            if not name.lower().endswith(".docx"):
                raise HTTPException(
                    status_code=400,
                    detail=f"「{name or '未命名文件'}」不是 .docx 文档，请重新选择",
                )
            data = await upload.read()
            if not data:
                raise HTTPException(status_code=400, detail=f"「{name}」是空文件")
            if len(data) > MAX_FILE_BYTES:
                raise HTTPException(
                    status_code=400, detail=f"「{name}」超过 50MB，请拆分后再合并"
                )
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise HTTPException(
                    status_code=400, detail="所选文档合计超过 200MB，请分批合并"
                )
            # 用序号命名，避免中文文件名 / 重名在临时目录里互相覆盖
            path = tmp / f"{index:03d}.docx"
            path.write_bytes(data)
            paths.append(path)

        out_path = tmp / "merged.docx"
        try:
            merge_documents(paths, out_path)
        except Exception as exc:  # noqa: BLE001  合并失败原因要原样告诉用户
            raise HTTPException(status_code=400, detail=f"合并失败：{exc}") from exc
        content = out_path.read_bytes()

    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote('合并文档.docx')}",
        "Access-Control-Expose-Headers": "Content-Disposition",
    }
    return Response(content=content, media_type=DOCX_MIME, headers=headers)
