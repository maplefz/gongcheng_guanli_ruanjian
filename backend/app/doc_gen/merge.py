"""产物汇聚：把多份 Word 合并成一个 Word，或把多份产物打包成一个 zip。"""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import List


def _bake_style_alignment(document) -> None:
    """把「靠段落样式继承的对齐」固化成直接格式。

    docxcompose 按样式名合并：目标文档已有同名样式时（如 Plain Text），
    后续文档的段落会沿用目标文档那份定义，样式里的居中就丢了，
    标题会突然变居左。这里在追加前把生效的 alignment 写成 w:jc。
    """
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph

    for element in document.element.body.iter(qn("w:p")):
        ppr = element.find(qn("w:pPr"))
        if ppr is not None and ppr.find(qn("w:jc")) is not None:
            continue
        try:
            paragraph = Paragraph(element, document)
            alignment = paragraph.style.paragraph_format.alignment
        except Exception:  # noqa: BLE001  样式缺失时保持原样
            continue
        if alignment is not None:
            paragraph.alignment = alignment


def _prepend_page_break(document) -> None:
    """在文档最前面插入一个分页符。

    加在「下一份文档的第一个段落开头」而不是「上一份文档末尾新起一段」，
    这样新页第一行就是标题，不会多出一个空行。
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    body = document.element.body
    first_para = body.find(qn("w:p"))
    first_table = body.find(qn("w:tbl"))

    if first_para is None:
        # 文档以表格开头：在表格前补一个只含分页符的段落
        first_para = OxmlElement("w:p")
        if first_table is not None:
            first_table.addprevious(first_para)
        else:
            body.insert(0, first_para)

    run = OxmlElement("w:r")
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    run.append(br)

    ppr = first_para.find(qn("w:pPr"))
    if ppr is not None:
        ppr.addnext(run)
    else:
        first_para.insert(0, run)


def merge_documents(paths: List[Path], out_path: Path) -> Path:
    """把多份 docx 按顺序合并成一个 docx（保留各自的样式），文档之间插入换页符。

    docxcompose 的 `append` 只做内容拼接，不会自动分页：不加换页符时，
    第二份文档的标题会紧接在第一份的最后一行后面。这里在每份后续文档的
    第一个段落开头放入分页符，保证「一份模板 = 从新页开始」。
    """
    if not paths:
        raise ValueError("没有可合并的文档")
    # 延迟导入，未安装 docxcompose 时只有走到这条分支才会报错
    from docx import Document
    from docxcompose.composer import Composer

    composer = Composer(Document(str(paths[0])))
    _bake_style_alignment(composer.doc)
    for path in paths[1:]:
        document = Document(str(path))
        # 先固化样式对齐，再插分页符：顺序反了会把分页段落也当成普通段落处理
        _bake_style_alignment(document)
        _prepend_page_break(document)
        composer.append(document)
    composer.save(str(out_path))
    return out_path


def zip_files(paths: List[Path], out_path: Path) -> Path:
    """把所有产物打包成一个 zip（docx / xlsx 各自独立），返回输出路径。"""
    if not paths:
        raise ValueError("没有可打包的产物")
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, arcname=path.name)
    return out_path
