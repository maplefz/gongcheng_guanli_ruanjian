"""数据库连接层：engine / SessionLocal / get_db 依赖。
- SQLite 开启 WAL 模式与外键约束。
- DATABASE_URL 可通过 .env 覆盖（多人时换成 PostgreSQL 只需改这一处）。
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

_IS_FROZEN = getattr(sys, "frozen", False)

# 软件目录：源码运行时取工程根目录；打包成 exe 后取可执行文件所在目录。
# 以它为基准，整个软件文件夹被移动、改名或打包给别人安装后，依然能找到数据库。
APP_DIR = (
    Path(sys.executable).resolve().parent
    if _IS_FROZEN
    else Path(__file__).resolve().parents[2]
)

# 配置目录：开发时为 backend/（.env 所在处），打包后为软件目录
CONFIG_DIR = APP_DIR if _IS_FROZEN else Path(__file__).resolve().parents[1]

load_dotenv(CONFIG_DIR / ".env")

DATA_DIR = APP_DIR / "data"  # 数据库统一放在软件目录的 data 文件夹
DEFAULT_DB_PATH = DATA_DIR / "project_data.db"

_SQLITE_PREFIX = "sqlite:///"
# .env 里写相对路径即可，例如：sqlite:///./data/project_data.db
# 这里再把相对路径锚定到「软件目录」后才交给 SQLAlchemy，原因是：
#   1) 不受启动时工作目录(CWD)影响 —— 运行程序.bat 会 pushd 到 backend/，
#      若按 CWD 解析相对路径会跑到 backend/data/ 去；
#   2) 全程没有任何写死的盘符或绝对路径，文件夹整体搬迁/打包后依然有效。
DATABASE_URL = os.getenv("DATABASE_URL") or f"{_SQLITE_PREFIX}{DEFAULT_DB_PATH.as_posix()}"

if DATABASE_URL.startswith(_SQLITE_PREFIX) and not DATABASE_URL.startswith(_SQLITE_PREFIX + "/"):
    _rel = Path(DATABASE_URL[len(_SQLITE_PREFIX):])
    if not _rel.is_absolute():
        DATABASE_URL = f"{_SQLITE_PREFIX}{(APP_DIR / _rel).as_posix()}"

_is_sqlite = DATABASE_URL.startswith("sqlite")

# 确保 data 目录存在，首次启动即可自动创建数据库
if _is_sqlite:
    Path(DATABASE_URL[len(_SQLITE_PREFIX):]).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

Base = declarative_base()


def get_db():
    """FastAPI 依赖：每个请求一个独立 Session，请求结束自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_columns(table: str, columns: dict[str, str]) -> None:
    """轻量迁移：给已存在的 SQLite 表补缺失列（幂等）。

    create_all 只建新表、不改老表，所以新增字段必须在启动时补列，
    否则用户机器上的旧 data/project_data.db 会报 "no such column"。
    """
    if not _is_sqlite:
        return
    with engine.begin() as conn:
        existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
        for name, ddl in columns.items():
            if name not in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
