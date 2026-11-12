"""工程资料助手 —— 图形启动窗口（正式版）。

和 `运行程序.bat` 做同一件事，只是把黑框换成一个窗口：
- 开窗口就自动起后端（同进程子线程跑 uvicorn），起来后自动打开浏览器；
- 状态显示「正在启动… / 运行中 / 启动失败：原因」；
- 链接可「复制」，复制后冒一个「已复制」小气泡；
- **没有托盘、没有软件图标**：点窗口的 X 就是停服务并退出。

直接双击 `GUI运行.bat` 即可（用 pythonw 静默启动，不弹黑框）。
常量与服务控制都在 `launch_basic.py`，与 `launch-debug.py` 共用。
"""

from __future__ import annotations

import ctypes
import traceback

import customtkinter as ctk

import launch_basic as core

COLOR_OK = "#13977f"
COLOR_ERROR = "#d93026"
COLOR_BG = "#f5f6f8"
COLOR_ACCENT = "#2a7de1"
COLOR_ACCENT_FG = "#ffffff"
COLOR_TEXT = "#1a1a1a"
COLOR_MUTED = "#6b7280"
COLOR_FG_DISABLED = "#8c9196"

# 等后端真的起来：轮询间隔（毫秒）× 最多次数
POLL_INTERVAL_MS = 200
POLL_MAX_ATTEMPTS = 40

TOAST_X = 278
TOAST_Y = 102

CRASH_LOG = core.DATA_DIR / "launch-error.log"


def _safe(func, *args):
    try:
        return func(*args)
    except Exception:
        return None


def _set_button(btn, active_color: str, enabled: bool) -> None:
    """按钮可点/不可点：连底色一起换，否则灰字配彩底看不出已禁用。"""
    if enabled:
        btn.configure(state="normal", fg_color=active_color, text_color=COLOR_ACCENT_FG)
    else:
        btn.configure(
            state="disabled",
            fg_color=core.COLOR_BUTTON_OFF,
            text_color=core.COLOR_BUTTON_OFF_FG,
        )


class LauncherApp:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.runner = core.ServerRunner()
        self.port = core.PORT
        self._toast = None
        self._toast_after_id = None
        self._poll_id = None
        self._opened = False

        width, height = core.WINDOW_SIZE
        root.title(core.WINDOW_TITLE)
        root.geometry(f"{width}x{height}")
        root.resizable(False, False)
        root.configure(fg_color=COLOR_BG)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.WebOpen = ctk.CTkButton(
            root,
            text=core.BUTTON_OPEN,
            command=self.on_open,
            fg_color=COLOR_ACCENT,
            text_color=COLOR_ACCENT_FG,
            text_color_disabled=COLOR_FG_DISABLED,
            width=180,
            height=42,
            state="disabled",
        )
        self.WebOpen.place(x=90, y=26)

        self.label1 = ctk.CTkLabel(
            root,
            text=core.LABEL_STATUS_PREFIX,
            width=80,
            anchor="w",
            text_color=COLOR_TEXT,
        )
        self.label1.place(x=26, y=96)

        self.label_status = ctk.CTkLabel(
            root, text=core.LABEL_STATUS_STARTING, text_color=COLOR_TEXT, anchor="w"
        )
        self.label_status.place(x=104, y=96)

        self.label_link_prefix = ctk.CTkLabel(
            root,
            text=core.LABEL_LINK_PREFIX,
            text_color=COLOR_TEXT,
            anchor="w",
            width=96,
            height=28,
        )
        self.label_link_prefix.place(x=26, y=136)

        self.label_link = ctk.CTkEntry(
            root,
            width=154,
            height=28,
            border_width=0,
            fg_color="transparent",
            text_color=COLOR_TEXT,
            state="readonly",
        )
        self.label_link.place(x=126, y=136)

        self.copy_button = ctk.CTkButton(
            root,
            text=core.COPY_BUTTON,
            command=self.on_copy,
            width=52,
            height=28,
            fg_color="#c9ccd1",
            text_color=COLOR_TEXT,
            hover_color="#b9bcc1",
        )
        self.copy_button.place(x=284, y=136)

        self._fill_link(core.PORT)
        _set_button(self.WebOpen, COLOR_ACCENT, False)
        self.start_server()

    # ---- 界面状态 ----
    def _set_status(self, text: str, color: str) -> None:
        self.label_status.configure(text=text, text_color=color)

    def _fill_link(self, port: int) -> None:
        self.label_link.configure(state="normal")
        self.label_link.delete(0, "end")
        self.label_link.insert(0, core.link_text(port))
        self.label_link.configure(state="readonly")

    # ---- 起服务 ----
    def start_server(self) -> None:
        try:
            self.port = self.runner.start(core.PORT)
        except core.ServerError as exc:
            self._set_status(f"启动失败：{exc}", COLOR_ERROR)
            _set_button(self.WebOpen, COLOR_ACCENT, False)
            # 端口被别人占着，多半就是已经开着一个，允许直接点开页面
            if core.port_is_open(core.PORT):
                _set_button(self.WebOpen, COLOR_ACCENT, True)
                self._open_browser_if_needed()
            return
        self._fill_link(self.port)
        self._poll_id = self.root.after(POLL_INTERVAL_MS, self._poll_server, 0)

    def _poll_server(self, attempt: int) -> None:
        if core.port_is_open(self.port):
            self._poll_id = None
            self._set_status(core.LABEL_STATUS_OK, COLOR_OK)
            _set_button(self.WebOpen, COLOR_ACCENT, True)
            self._open_browser_if_needed()
            return
        if not self.runner.is_running or attempt >= POLL_MAX_ATTEMPTS:
            self._poll_id = None
            self._set_status("启动失败：服务未在预期时间内运行", COLOR_ERROR)
            _set_button(self.WebOpen, COLOR_ACCENT, False)
            return
        self._poll_id = self.root.after(POLL_INTERVAL_MS, self._poll_server, attempt + 1)

    def _open_browser_if_needed(self) -> None:
        """浏览器只自动开一次，之后用户手动点按钮。"""
        if self._opened:
            return
        self._opened = True
        _safe(core.open_page, core.PORT)

    # ---- 交互 ----
    def on_open(self) -> None:
        _safe(core.open_page, core.PORT)

    def on_copy(self) -> None:
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.label_link.get())
        except Exception:
            return  # 没复制成功就不弹气泡，别骗用户
        self._show_copied_toast()

    def _show_copied_toast(self) -> None:
        if self._toast is None:
            self._toast = ctk.CTkLabel(
                self.root,
                text=core.COPY_TOAST,
                fg_color=COLOR_ACCENT,
                text_color=COLOR_ACCENT_FG,
                corner_radius=10,
                width=64,
                height=26,
            )
        self._toast.place(x=TOAST_X, y=TOAST_Y)
        self._toast.lift()
        if self._toast_after_id is not None:
            _safe(self.root.after_cancel, self._toast_after_id)
        self._toast_after_id = self.root.after(core.COPY_TOAST_MS, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_after_id = None
        if self._toast is not None:
            _safe(self._toast.place_forget)

    # ---- 关闭 = 停服务 + 退出 ----
    def on_close(self) -> None:
        if self._poll_id is not None:
            _safe(self.root.after_cancel, self._poll_id)
            self._poll_id = None
        self._set_status(core.LABEL_STATUS_STOPPING, COLOR_TEXT)
        _safe(self.root.update_idletasks)
        _safe(self.runner.stop)
        if self._toast_after_id is not None:
            _safe(self.root.after_cancel, self._toast_after_id)
            self._toast_after_id = None
        _safe(self.root.destroy)


def _report_crash(exc: BaseException) -> None:
    """pythonw 下没有黑框，兜底把异常写进 data/launch-error.log 并弹窗。"""
    try:
        core.DATA_DIR.mkdir(parents=True, exist_ok=True)
        CRASH_LOG.write_text(
            "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
            encoding="utf-8",
        )
    except Exception:
        pass
    message = f"启动窗口打不开：\n\n{exc}\n\n详细信息见：\n{CRASH_LOG}"
    try:
        ctypes.windll.user32.MessageBoxW(None, message, core.WINDOW_TITLE, 0x10)
    except Exception:
        pass


def main() -> int:
    ctk.set_appearance_mode("light")
    try:
        root = ctk.CTk()
        LauncherApp(root)
        root.mainloop()
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，避免静默退出
        _report_crash(exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
