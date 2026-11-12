"""FastAPI 应用入口：CORS + 路由注册 + 建表（+ 可选托管前端构建产物）。"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import models  # noqa: F401  确保模型在 create_all 前完成注册
from .database import Base, engine, ensure_columns
from .routers import (
    construction_logs,
    doc_gen,
    hierarchy,
    inspections,
    kv,
    processes,
    projects,
    tools,
)

Base.metadata.create_all(bind=engine)

# 老库补列（create_all 不会改已存在的表）
ensure_columns(
    "process_items",
    {
        "concrete_grade": "VARCHAR",
        "concrete_location": "VARCHAR",
    },
)

ensure_columns("test_block_links", {"signature": "VARCHAR", "grade": "VARCHAR"})

# 默认项目标记（软件启动时自动打开的项目）
ensure_columns("projects", {"is_default": "BOOLEAN DEFAULT 0"})

app = FastAPI(title="工程资料助手 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    # 让前端能读到下载文件名与「合并降级」标记
    expose_headers=["Content-Disposition", "X-Doc-Degraded"],
)

app.include_router(projects.router)
app.include_router(hierarchy.router)
app.include_router(processes.router)
app.include_router(doc_gen.router)
app.include_router(kv.router)
app.include_router(tools.router)
app.include_router(inspections.router)
app.include_router(construction_logs.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# 若前端已构建（frontend/dist），由后端一并托管，单进程即可访问整个系统。
# 层级链接形如 /p/1/u/2/d/3/c/4 属于前端路由（SPA），后端文件系统里并不存在，
# 所以这里把所有未命中 API 的 GET 都回落到 index.html，由前端自己解析路径。
# 用「显式存在才返回文件」而不是 StaticFiles 挂载，是因为挂载在 "/" 上时会先于
# 兜底路由匹配，导致深链直接 404。
DIST_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if DIST_DIR.is_dir():

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        candidate = (DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(DIST_DIR):
            return FileResponse(candidate)
        return FileResponse(DIST_DIR / "index.html")
