"""通用渲染引擎：读规则 → 组装上下文 → 渲染模板 → 按 Switch 合并 / 打包。

一份引擎覆盖所有部位类型；新增部位只需加规则文件 + 模板目录，零代码改动。
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from docxtpl import DocxTemplate
from jinja2.sandbox import SandboxedEnvironment

from . import context as context_module
from . import items as items_module
from .locator import Rule, template_path
from .merge import merge_documents, zip_files
from .pdf import PdfUnavailable, docx_to_pdf, merge_pdf, xlsx_to_pdf
from .table import ItemBlock, TableSpec, fill_data_rows

# 模板文本渲染统一走沙箱 jinja2 环境
_sandbox = SandboxedEnvironment()

DEFAULT_FINAL_NAME = "工序资料_{{ 工程名称 }}.{ext}"

# Windows 文件名非法字符
_ILLEGAL_CHARS = '\\/:*?"<>|'

# 导出文档统一字体（只改字体，不动字号）
OUTPUT_FONT = "宋体"


def _force_font(document) -> None:
    """把文档里所有 run 的字体强制设为宋体（ascii / hAnsi / eastAsia / cs）。

    模板里数字和英文字母常沿用西文字体（Times New Roman 等），
    docxtpl 只替换文本、保留原格式，所以渲染出来仍是混排。
    这里遍历正文 + 表格 + 页眉页脚，统一写死字体系列，字号一概不动。
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    roots = [document.element.body]
    for section in document.sections:
        for holder in (
            section.header,
            section.footer,
            section.first_page_header,
            section.first_page_footer,
            section.even_page_header,
            section.even_page_footer,
        ):
            try:
                roots.append(holder._element)
            except Exception:  # noqa: BLE001  某些文档没有对应页眉页脚部件
                continue

    for root in roots:
        for run in root.iter(qn("w:r")):
            rpr = run.find(qn("w:rPr"))
            if rpr is None:
                rpr = OxmlElement("w:rPr")
                run.insert(0, rpr)
            rfonts = rpr.find(qn("w:rFonts"))
            if rfonts is None:
                rfonts = OxmlElement("w:rFonts")
                rpr.insert(0, rfonts)
            # 主题字体优先级高于显式字体名，必须移除
            for theme_attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                key = qn(f"w:{theme_attr}")
                if key in rfonts.attrib:
                    del rfonts.attrib[key]
            for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
                rfonts.set(qn(f"w:{attr}"), OUTPUT_FONT)


def _force_font_file(path: Path) -> None:
    """表格数据区是 python-docx 另存的，需要重新打开再统一一次字体系列。"""
    from docx import Document

    document = Document(str(path))
    _force_font(document)
    document.save(str(path))


@dataclass
class GeneratedFile:
    """生成结果：文件名 + 内容字节 + 是否发生了合并降级。"""

    filename: str
    content: bytes
    # 请求了「合并导出」但产物里含 Excel，已自动降级为 zip
    degraded: bool = False


def _safe_name(name: str) -> str:
    cleaned = "".join("_" if char in _ILLEGAL_CHARS else char for char in name)
    return cleaned.strip() or "工序资料"


def _render_name(pattern: str, ctx: Dict[str, Any]) -> str:
    # 规则文件里按实现思路写成 "...{ext}"，这里统一转成 jinja 占位符
    rendered = _sandbox.from_string(pattern.replace("{ext}", "{{ ext }}")).render(**ctx)
    return _safe_name(rendered)


def _render_docx(
    template: Path,
    ctx: Dict[str, Any],
    out_path: Path,
    blocks: Optional[List[ItemBlock]] = None,
    spec: Optional[TableSpec] = None,
) -> None:
    document = DocxTemplate(str(template))
    # docxtpl 在单个 run 内替换占位符，保留该处原有字符格式（仅替换文本）
    document.render(ctx)
    # 统一字体：模板里数字/英文常是西文字体，导出要求全篇宋体
    _force_font(document)

    if spec is None:
        document.save(str(out_path))
        return

    # 数据区要做纵向合并（w:vMerge），docxtpl 的 {%tr %} 做不到：
    # 先把渲染好表头的文档落到中间文件，再交给 table 模块逐行克隆生成。
    with tempfile.TemporaryDirectory(prefix="doc_table_") as work:
        staged = Path(work) / "staged.docx"
        document.save(str(staged))
        fill_data_rows(staged, blocks or [], spec, out_path)
    # 数据区是另一份 Document 写出来的，重新打开再统一一次
    _force_font_file(out_path)


def _render_xlsx(template: Path, ctx: Dict[str, Any], out_path: Path) -> None:
    workbook = openpyxl.load_workbook(str(template))
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                value = cell.value
                if not isinstance(value, str) or ("{{" not in value and "{%" not in value):
                    continue
                # 只替换单元格文本，写回同一单元格，原样式保持不变
                cell.value = _sandbox.from_string(value).render(**ctx)
    workbook.save(str(out_path))


def generate_documents(
    rule: Rule,
    ctx: Dict[str, Any],
    merge: bool,
    to_pdf: bool = False,
    form_values: Optional[Dict[str, Any]] = None,
) -> GeneratedFile:
    """按规则渲染全部文档。

    merge=True 且产物全是 Word 时合并成一个 docx，否则打包 zip；
    to_pdf=True 走预留的 PDF 路径（产物全部转 PDF 再合并），前端暂未接入。
    规则含 table 段时，docx 数据区改由 table 模块按检测项目逐行生成。
    """
    documents: List[dict] = rule.data.get("documents") or []
    if not documents:
        raise ValueError(f"规则文件「{rule.filename}」未配置 documents，无法生成")

    # 表格配置可以写在规则级（所有 docx 共用），也可以写在单个 document 上
    rule_table = rule.data.get("table")
    # 同一份规则里可能有「实测（自检）」与「复测（监理）」两套数据，按 scope 缓存
    block_cache: Dict[str, List[ItemBlock]] = {}

    with tempfile.TemporaryDirectory(prefix="doc_gen_") as tmp:
        work_dir = Path(tmp)
        products: List[Tuple[str, Path]] = []

        for index, item in enumerate(documents):
            kind = str(item.get("kind") or "").lower()
            template = item.get("template") or ""
            if kind not in ("docx", "xlsx"):
                raise ValueError(f"文档「{item.get('name') or index}」的 kind 只能是 docx 或 xlsx")
            if not template:
                raise ValueError(f"文档「{item.get('name') or index}」未配置 template")

            source = template_path(template)
            if not source.is_file():
                raise ValueError(f"模板文件不存在：{template}")

            pattern = item.get("output_name") or f"{item.get('name') or index}.{kind}"
            out_path = work_dir / _render_name(pattern, {**ctx, "ext": kind})

            if kind == "docx":
                table_cfg = item.get("table") or rule_table
                spec = TableSpec.from_rule(table_cfg) if table_cfg else None
                blocks: List[ItemBlock] = []
                if spec is not None:
                    scope = str(item.get("data") or "self")
                    if scope not in block_cache:
                        block_cache[scope] = items_module.build_item_blocks(
                            rule.data, form_values or {}, scope
                        )
                    blocks = block_cache[scope]
                _render_docx(source, ctx, out_path, blocks, spec)
            else:
                _render_xlsx(source, ctx, out_path)
            products.append((kind, out_path))

        all_paths = [path for _, path in products]
        degraded = False

        if to_pdf:
            # 预留能力：把 Word / Excel 产物都转成 PDF 再合并成一个文件。
            # 前端尚未接入（导出方式仍是「合并导出 / 打包ZIP」），等后期再完善调用入口。
            try:
                pdf_paths: List[Path] = []
                for kind, path in products:
                    pdf_path = path.with_suffix(".pdf")
                    if kind == "docx":
                        docx_to_pdf(path, pdf_path)
                    else:
                        xlsx_to_pdf(path, pdf_path)
                    pdf_paths.append(pdf_path)
                final_path = merge_pdf(pdf_paths, work_dir / "_merged.pdf")
                ext = "pdf"
            except PdfUnavailable:
                # 本机没有 Office / pywin32：退回 ZIP 打包
                final_path = zip_files(all_paths, work_dir / "_bundle.zip")
                ext = "zip"
                degraded = True
        elif merge and all(kind == "docx" for kind, _ in products):
            final_path = merge_documents(all_paths, work_dir / "_merged.docx")
            ext = "docx"
        else:
            final_path = zip_files(all_paths, work_dir / "_bundle.zip")
            ext = "zip"
            # 请求了「合并导出」但产物里有 Excel，没法并进同一份 Word，只能打包 ZIP
            degraded = merge

        pattern = str(rule.data.get("final_name") or DEFAULT_FINAL_NAME)
        filename = _render_name(pattern, {**ctx, "ext": ext})
        return GeneratedFile(filename=filename, content=final_path.read_bytes(), degraded=degraded)


def collect_context(raw: Dict[str, Any], rule: Rule, form_values: Dict[str, Any]) -> Dict[str, Any]:
    """按规则文件的 form_fields / items / derived 组装完整渲染上下文。"""
    ctx = context_module.build_context(
        raw,
        # items 展开成普通字段，模板与前端都按普通 form_fields 处理
        form_fields=items_module.expand_form_fields(rule.data),
        form_values=form_values,
        derived=rule.data.get("derived") or [],
    )
    # items 算出的测点数 / 合格点数 / 合格率 / 「共检测N点，合格Y点」文本
    if rule.data.get("items"):
        ctx.update(items_module.build_item_context(rule.data, form_values))
    return ctx
