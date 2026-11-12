"""启动器公共件：常量、端口探测、后端服务线程。

`launch.py`（正式窗口）与 `launch-debug.py`（调试窗口）共用，
避免两套窗口各写一份常量/端口/服务控制而慢慢跑偏。

约定：
- 端口固定 61731，和 `运行程序.bat`、前端 `/api` 代理、FastAPI 托管 `frontend/dist` 保持一致；
- 后端以「同进程 + 子线程」方式跑 uvicorn，随窗口一起生灭，不留孤儿进程；
- 数据库路径由 `backend/app/database.py` 锚定到软件目录，所以这里**不需要**切工作目录。
"""

from __future__ import annotations

import importlib.util
import socket
import sys
import threading
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = BASE_DIR / "backend"
DIST_INDEX = BASE_DIR / "frontend" / "dist" / "index.html"
DATA_DIR = BASE_DIR / "data"

HOST = "127.0.0.1"
PORT = 61731
LOG_FILE = DATA_DIR / "launch.log"

# ---- 窗口文案 ----
WINDOW_TITLE = "工程资料助手"
DEBUG_WINDOW_TITLE = "工程资料助手（调试）"
WINDOW_SIZE = (360, 200)

BUTTON_OPEN = "打开页面"
BUTTON_RUN = "运行"
BUTTON_STOP = "停止"
COPY_BUTTON = "复制"
COPY_TOAST = "已复制"
COPY_TOAST_MS = 1200

LABEL_STATUS_PREFIX = "软件状态："
LABEL_LINK_PREFIX = "页面："
LABEL_STATUS_STARTING = "正在启动…"
LABEL_STATUS_OK = "运行中"
LABEL_STATUS_STOPPED = "未运行"
LABEL_STATUS_STOPPING = "正在停止…"

# 按钮「不可点」时的底色/文字色。
# CustomTkinter 的 state="disabled" 只改文字颜色、底色雷打不动，
# 不自己换底色的话红绿按钮配灰字，看着像坏掉了。
COLOR_BUTTON_OFF = "#d7dade"
COLOR_BUTTON_OFF_FG = "#8c9196"

# 运行程序依赖（只做存在性检查，不真正 import，省启动时间）
REQUIRED_MODULES = (
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("sqlalchemy", "sqlalchemy"),
    ("pydantic", "pydantic"),
    ("dotenv", "python-dotenv"),
    ("openpyxl", "openpyxl"),
    ("docxtpl", "docxtpl"),
    ("docxcompose", "docxcompose"),
    ("yaml", "pyyaml"),
    ("pypdf", "pypdf"),
    ("multipart", "python-multipart"),
)


class ServerError(RuntimeError):
    """起服务失败（端口占用、缺依赖等），消息直接给用户看。"""


def link_text(port: int = PORT) -> str:
    return f"http://{HOST}:{port}/"


def port_is_open(port: int = PORT, host: str = HOST, timeout: float = 0.2) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def open_page(port: int = PORT) -> None:
    webbrowser.open(link_text(port))


def dist_ready() -> bool:
    return DIST_INDEX.exists()


def missing_packages() -> list[str]:
    """返回缺失的第三方包（pip 名），空列表表示齐了。"""
    missing = []
    for module, pip_name in REQUIRED_MODULES:
        try:
            if importlib.util.find_spec(module) is None:
                missing.append(pip_name)
        except (ImportError, ValueError):
            missing.append(pip_name)
    return missing


def uvicorn_log_config() -> dict | None:
    """没有控制台时（pythonw 双击启动）改用文件日志。

    uvicorn 默认日志配置往 `sys.stdout` 挂 handler，pythonw 下 `sys.stdout` 是 None，
    `logging.dictConfig` 会直接抛 `ValueError: Unable to configure formatter 'default'`。
    所以这里：有控制台 → 返回 None（用 uvicorn 默认，打屏幕上）；
    没有 → 返回写 `data/launch.log` 的配置，出问题也有据可查。
    """
    if sys.stdout is not None and sys.stderr is not None:
        return None
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "file": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}
        },
        "handlers": {
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(LOG_FILE),
                "maxBytes": 2_000_000,
                "backupCount": 1,
                "encoding": "utf-8",
                "formatter": "file",
            }
        },
        "loggers": {
            "uvicorn": {"handlers": ["file"], "level": "INFO", "propagate": False},
            "uvicorn.error": {"handlers": ["file"], "level": "INFO", "propagate": False},
            "uvicorn.access": {"handlers": ["file"], "level": "INFO", "propagate": False},
        },
    }


class ServerRunner:
    """在后台线程里跑 uvicorn；start / stop 可以反复调用。

    只负责后端：窗口、浏览器一概不碰，谁调谁负责界面反馈。
    """

    def __init__(self) -> None:
        self.port = 0
        self._server = None
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, port: int | None = None) -> int:
        """起服务，返回实际端口。失败抛 ServerError。"""
        if self.is_running:
            return self.port
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))

        missing = missing_packages()
        if missing:
            raise ServerError("缺少依赖（" + "、".join(missing) + "），请先运行 运行程序.bat")
        if not dist_ready():
            raise ServerError("前端未构建，请先运行 运行程序.bat 完成首次构建")

        try:
            import uvicorn  # 延迟 import：窗口先出来，依赖问题才好报错
        except ImportError as exc:  # pragma: no cover - 缺依赖时才会走到
            raise ServerError(f"缺少 uvicorn：{exc}") from exc

        target = port or PORT
        if port_is_open(target):
            raise ServerError(f"端口 {target} 已被占用（可能已有一个窗口在运行）")

        log_config = uvicorn_log_config()
        if log_config is not None:
            # 文件日志所在目录先建好，否则 handler 建不起来
            try:
                LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ServerError(f"无法创建日志目录：{exc}") from exc

        kwargs = {"log_level": "info"}
        if log_config is not None:
            kwargs["log_config"] = log_config

        try:
            config = uvicorn.Config("app.main:app", host=HOST, port=target, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 交给界面显示，别让窗口直接崩
            raise ServerError(str(exc)) from exc

        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, daemon=True, name="uvicorn-server"
        )
        self._thread.start()
        self.port = target
        return target

    def stop(self, timeout: float = 3.0) -> None:
        """停服务。uvicorn 收尾可能要几秒，调用方别在界面线程上卡太久。"""
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        self._server = None
        self._thread = None
