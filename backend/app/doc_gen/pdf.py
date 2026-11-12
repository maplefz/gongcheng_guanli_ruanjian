"""Word / Excel 转 PDF，并把多份 PDF 合并成一个文件。

Windows 上直接调用本机 Office（COM）导出，表格、页眉页脚、分页与打印效果
都按 Office 自身的排版来，保真度最高；缺少 Office 或 pywin32 时抛
PdfUnavailable，由调用方降级为打包 ZIP。
"""
from __future__ import annotations

import ctypes
import gc
import os
import signal
import threading
import time
from pathlib import Path
from typing import List

# COM 组件非线程安全，FastAPI 的同步端点跑在线程池里，这里串行化调用
_LOCK = threading.Lock()

# 线程池会复用线程，COM 每线程只初始化一次且不卸载：
# 卸载后残留的 COM 代理会变成悬空引用，后续调用会触发 RPC 异常。
_thread_com = threading.local()

# Word: wdExportFormatPDF；Excel: xlTypePDF
_WD_EXPORT_PDF = 17
_XL_TYPE_PDF = 0

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259


class PdfUnavailable(RuntimeError):
    """本机无法完成 Office → PDF 转换（缺少 Office 或 pywin32）。"""


def _com():
    """确保当前线程已初始化 COM，返回 win32com.client。"""
    client = getattr(_thread_com, "client", None)
    if client is not None:
        return client
    try:
        import pythoncom
        import win32com.client as client
    except ImportError as exc:  # 未安装 pywin32
        raise PdfUnavailable("未安装 pywin32，无法调用 Office 转换 PDF") from exc
    pythoncom.CoInitialize()
    _thread_com.client = client
    return client


def _start(app_name: str):
    """启动一个独立 Office 实例（DispatchEx 避免复用用户正在编辑的窗口）。"""
    client = _com()
    try:
        app = client.DispatchEx(app_name)
    except Exception as exc:
        raise PdfUnavailable(f"无法启动 {app_name}，请确认本机已安装 Office") from exc

    app.Visible = False
    app.DisplayAlerts = 0
    return app


def _process_pid(app) -> int:
    """取 Office 实例的进程号，Quit 后用它确认进程是否真的退出。"""
    try:
        import win32process

        return int(win32process.GetWindowThreadProcessId(app.Hwnd)[1])
    except Exception:
        return 0


def _is_alive(pid: int) -> bool:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == _STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _kill_if_alive(pid: int) -> None:
    """Office 的 Quit 偶尔不彻底，残留的隐藏进程会累积，这里兜底结束。"""
    if not pid:
        return
    deadline = time.time() + 2
    while time.time() < deadline:
        if not _is_alive(pid):
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass  # 已自行退出


def _shutdown(app) -> None:
    """退出 Office，并回收没退干净的进程。"""
    pid = _process_pid(app)
    try:
        app.Quit()
    except Exception:
        pass
    del app
    gc.collect()
    _kill_if_alive(pid)


def _export_word(app, src: Path, dst: Path) -> None:
    """打开 docx 导出 PDF，并在返回前关掉文档、释放代理。

    文档代理必须在 Word 退出之前释放：Word 退出后再释放代理，COM 会抛出
    RPC_E_SERVER_DIED，虽然被兜住，但会污染日志。
    """
    document = app.Documents.Open(str(src), ReadOnly=True, AddToRecentFiles=False)
    try:
        document.ExportAsFixedFormat(str(dst), _WD_EXPORT_PDF)
    finally:
        document.Close(False)


def _export_excel(app, src: Path, dst: Path) -> None:
    """打开 xlsx 导出 PDF（按「一页宽」缩放，避免表格列被拆到下一页）。"""
    workbook = app.Workbooks.Open(str(src), ReadOnly=True, UpdateLinks=0)
    try:
        worksheets = workbook.Worksheets
        try:
            for index in range(1, worksheets.Count + 1):
                # 图表页等没有 PageSetup 的工作表跳过，不影响导出
                sheet = worksheets.Item(index)
                try:
                    sheet.PageSetup.Zoom = False
                    sheet.PageSetup.FitToPagesWide = 1
                    sheet.PageSetup.FitToPagesTall = False
                except Exception:
                    continue
                finally:
                    # 及时释放 sheet 引用，否则 Excel 进程不会真正退出
                    del sheet
        finally:
            del worksheets
        workbook.ExportAsFixedFormat(_XL_TYPE_PDF, str(dst))
    finally:
        workbook.Close(False)


def docx_to_pdf(src: Path, dst: Path) -> None:
    """用 Word 把 docx 导出为 PDF。"""
    with _LOCK:
        app = _start("Word.Application")
        try:
            _export_word(app, src, dst)
        except Exception as exc:
            raise PdfUnavailable(f"Word 转换 PDF 失败：{exc}") from exc
        finally:
            _shutdown(app)


def xlsx_to_pdf(src: Path, dst: Path) -> None:
    """用 Excel 把 xlsx 导出为 PDF。"""
    with _LOCK:
        app = _start("Excel.Application")
        try:
            _export_excel(app, src, dst)
        except Exception as exc:
            raise PdfUnavailable(f"Excel 转换 PDF 失败：{exc}") from exc
        finally:
            _shutdown(app)


def merge_pdf(paths: List[Path], out_path: Path) -> Path:
    """按产物顺序把多份 PDF 拼成一个文件。"""
    if not paths:
        raise ValueError("没有可合并的 PDF")
    try:
        from pypdf import PdfWriter
    except ImportError as exc:
        raise PdfUnavailable("未安装 pypdf，无法合并 PDF") from exc

    writer = PdfWriter()
    for path in paths:
        writer.append(str(path))
    with open(out_path, "wb") as handle:
        writer.write(handle)
    return out_path
