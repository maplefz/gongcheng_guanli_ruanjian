"""工程资料助手 —— 调试窗口。

跟 `launch.py` 的区别只有两点：
1. **多出「运行 / 停止」两个按钮**，它们只驱动后端服务：窗口不关、浏览器不刷；
2. 开窗口**不自动起服务**，初始是「未运行」，要跑再点「运行」。

用途：改完后端代码后，用「停止 → 运行」重起服务；配合 `调试.bat` 启动时留着黑框，
uvicorn 的访问日志和报错会直接打在控制台上，方便排查。

没有托盘、没有软件图标：关窗口就停服务并退出。
常量与服务控制都在 `launch_basic.py`，与 `launch.py` 共用。

用法：
    python launch-debug.py      （或直接双击 调试.bat）
"""

from __future__ import annotations

import ctypes
import queue
import threading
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

POLL_INTERVAL_MS = 200
POLL_MAX_ATTEMPTS = 40
MAIN_QUEUE_TICK_MS = 50
QUIT_STOP_TIMEOUT = 3.0

TOAST_X = 278
TOAST_Y = 106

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


class DebugLauncherApp:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.runner = core.ServerRunner()
        self.port = 0
        self._toast = None
        self._toast_after_id = None
        self._poll_id = None
        self._main_queue: queue.Queue = queue.Queue()
        self._running = True

        width, height = core.WINDOW_SIZE
        root.title(core.DEBUG_WINDOW_TITLE)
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
        self.WebOpen.place(x=90, y=22)

        self.run_button = ctk.CTkButton(
            root,
            text=core.BUTTON_RUN,
            command=self.on_run,
            fg_color=COLOR_OK,
            text_color=COLOR_ACCENT_FG,
            text_color_disabled=COLOR_FG_DISABLED,
            width=88,
            height=28,
        )
        self.run_button.place(x=88, y=72)

        self.stop_button = ctk.CTkButton(
            root,
            text=core.BUTTON_STOP,
            command=self.on_stop,
            fg_color=COLOR_ERROR,
            text_color=COLOR_ACCENT_FG,
            text_color_disabled=COLOR_FG_DISABLED,
            width=88,
            height=28,
            state="disabled",
        )
        self.stop_button.place(x=184, y=72)

        self.label1 = ctk.CTkLabel(
            root,
            text=core.LABEL_STATUS_PREFIX,
            width=80,
            anchor="w",
            text_color=COLOR_TEXT,
        )
        self.label1.place(x=26, y=108)

        self.label_status = ctk.CTkLabel(
            root, text=core.LABEL_STATUS_STOPPED, text_color=COLOR_TEXT, anchor="w"
        )
        self.label_status.place(x=104, y=108)

        self.label_link_prefix = ctk.CTkLabel(
            root,
            text=core.LABEL_LINK_PREFIX,
            text_color=COLOR_TEXT,
            anchor="w",
            width=96,
            height=28,
        )
        self.label_link_prefix.place(x=26, y=144)

        self.label_link = ctk.CTkEntry(
            root,
            width=154,
            height=28,
            border_width=0,
            fg_color="transparent",
            text_color=COLOR_TEXT,
            state="readonly",
        )
        self.label_link.place(x=126, y=144)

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
        self.copy_button.place(x=284, y=144)

        self._set_service_buttons(running=False)
        self.root.after(MAIN_QUEUE_TICK_MS, self._drain_main_queue)

    # ---- 跨线程投递：子线程 → Tk 主线程 ----
    def _post_main(self, func, *args) -> None:
        self._main_queue.put((func, args))

    def _drain_main_queue(self) -> None:
        while True:
            try:
                func, args = self._main_queue.get_nowait()
            except queue.Empty:
                break
            _safe(func, *args)
        if self._running:
            self.root.after(MAIN_QUEUE_TICK_MS, self._drain_main_queue)

    # ---- 界面状态 ----
    def _set_status(self, text: str, color: str) -> None:
        self.label_status.configure(text=text, text_color=color)

    def _set_service_buttons(self, running: bool) -> None:
        _set_button(self.run_button, COLOR_OK, not running)
        _set_button(self.stop_button, COLOR_ERROR, running)
        _set_button(self.WebOpen, COLOR_ACCENT, running)

    def _fill_link(self, port: int) -> None:
        self.label_link.configure(state="normal")
        self.label_link.delete(0, "end")
        self.label_link.insert(0, core.link_text(port))
        self.label_link.configure(state="readonly")

    def _clear_link(self) -> None:
        self.label_link.configure(state="normal")
        self.label_link.delete(0, "end")
        self.label_link.configure(state="readonly")

    def _cancel_poll(self) -> None:
        if self._poll_id is not None:
            _safe(self.root.after_cancel, self._poll_id)
            self._poll_id = None

    # ---- 运行 / 停止：只动后端 ----
    def on_run(self) -> None:
        if self.runner.is_running:
            return
        self._cancel_poll()
        self._set_status(core.LABEL_STATUS_STARTING, COLOR_TEXT)
        _set_button(self.run_button, COLOR_OK, False)
        _set_button(self.stop_button, COLOR_ERROR, False)
        _set_button(self.WebOpen, COLOR_ACCENT, False)
        try:
            self.port = self.runner.start(self.port or core.PORT)
        except core.ServerError as exc:
            self._set_status(f"启动失败：{exc}", COLOR_ERROR)
            self._set_service_buttons(running=False)
            return
        self._fill_link(self.port)
        self._poll_id = self.root.after(POLL_INTERVAL_MS, self._poll_server, 0)

    def _poll_server(self, attempt: int) -> None:
        if core.port_is_open(self.port):
            self._poll_id = None
            self._set_status(core.LABEL_STATUS_OK, COLOR_OK)
            self._set_service_buttons(running=True)
            return
        if not self.runner.is_running or attempt >= POLL_MAX_ATTEMPTS:
            self._poll_id = None
            self._set_status("启动失败：服务未在预期时间内运行", COLOR_ERROR)
            self._set_service_buttons(running=False)
            return
        self._poll_id = self.root.after(POLL_INTERVAL_MS, self._poll_server, attempt + 1)

    def on_stop(self) -> None:
        if not self.runner.is_running:
            return
        self._cancel_poll()
        self._set_status(core.LABEL_STATUS_STOPPING, COLOR_TEXT)
        _set_button(self.run_button, COLOR_OK, False)
        _set_button(self.stop_button, COLOR_ERROR, False)
        # uvicorn 收尾可能几秒，扔后台线程，别卡住窗口
        threading.Thread(target=self._stop_in_background, daemon=True).start()

    def _stop_in_background(self) -> None:
        self.runner.stop()
        self._post_main(self._after_stopped)

    def _after_stopped(self) -> None:
        self._clear_link()
        self._set_status(core.LABEL_STATUS_STOPPED, COLOR_TEXT)
        self._set_service_buttons(running=False)

    # ---- 交互 ----
    def on_open(self) -> None:
        if self.port:
            _safe(core.open_page, self.port)

    def on_copy(self) -> None:
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.label_link.get())
        except Exception:
            return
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

    # ---- 关闭 = 停服务 + 退出（没有托盘） ----
    def on_close(self) -> None:
        self._cancel_poll()
        self._set_status(core.LABEL_STATUS_STOPPING, COLOR_TEXT)
        _safe(self.root.update_idletasks)
        _safe(self.runner.stop, QUIT_STOP_TIMEOUT)
        self._running = False
        if self._toast_after_id is not None:
            _safe(self.root.after_cancel, self._toast_after_id)
            self._toast_after_id = None
        _safe(self.root.destroy)


def _report_crash(exc: BaseException) -> None:
    try:
        core.DATA_DIR.mkdir(parents=True, exist_ok=True)
        CRASH_LOG.write_text(
            "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
            encoding="utf-8",
        )
    except Exception:
        pass
    message = f"调试窗口打不开：\n\n{exc}\n\n详细信息见：\n{CRASH_LOG}"
    try:
        ctypes.windll.user32.MessageBoxW(None, message, core.DEBUG_WINDOW_TITLE, 0x10)
    except Exception:
        print(message)


def main() -> int:
    ctk.set_appearance_mode("light")
    try:
        root = ctk.CTk()
        DebugLauncherApp(root)
        root.mainloop()
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，避免静默退出
        _report_crash(exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
