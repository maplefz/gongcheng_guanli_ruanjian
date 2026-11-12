"""旧库 → 新库 一次性迁移脚本。

用法（在 backend/ 目录下执行）：
    python migrate_data.py

流程：
1. 备份项目根目录的旧库 project_data.db 为 project_data.db.bak；
2. 用新模型在 软件目录/data/project_data.db 建表（新增 projects.start_date 列）；
3. 逐表复制数据并保留原 id；
4. 把 project_attributes 中 attr_key=="开工日期" 的值归一化后写入 Project.start_date，
   并从属性表中移除该行（其余自定义属性原样保留）。
"""
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app import models  # noqa: F401  注册模型
from app.database import Base, engine

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
OLD_DB = ROOT_DIR / "project_data.db"
NEW_DB = ROOT_DIR / "data" / "project_data.db"
BACKUP_DB = OLD_DB.with_name(OLD_DB.name + ".bak")

DATE_COLUMNS = {"start_date", "end_date", "inspection_date", "process_date"}

COPY_TABLES = ["unit_projects", "division_projects", "cell_projects", "process_items"]


def normalize_date(value):
    """把各种写法的日期字符串归一化为 ISO YYYY-MM-DD。"""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    parts = text.replace("/", "-").replace(".", "-").split("-")
    if len(parts) == 3:
        try:
            return date(int(parts[0]), int(parts[1]), int(parts[2])).isoformat()
        except ValueError:
            return None
    return None


def read_rows(conn, table):
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(f"select * from {table}")
        rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.row_factory = None
    return rows


def main():
    if not OLD_DB.exists():
        raise SystemExit(f"旧库不存在：{OLD_DB}")
    if NEW_DB.resolve() == OLD_DB.resolve():
        raise SystemExit("新旧库路径相同，终止以免覆盖")

    shutil.copy2(OLD_DB, BACKUP_DB)
    print(f"[1/5] 已备份旧库 -> {BACKUP_DB}")

    Base.metadata.create_all(bind=engine)
    engine.dispose()
    print(f"[2/5] 新库已建表 -> {NEW_DB}")

    src = sqlite3.connect(OLD_DB)
    dst = sqlite3.connect(NEW_DB)
    dst.execute("PRAGMA foreign_keys=ON")

    for table in reversed(COPY_TABLES + ["project_attributes", "projects"]):
        dst.execute(f"delete from {table}")

    # ---- 项目：拆分「开工日期」属性 ----
    start_dates = {}
    kept_attrs = []
    for row in read_rows(src, "project_attributes"):
        if row.get("attr_key") == "开工日期":
            start_dates[row["project_id"]] = normalize_date(row.get("attr_value"))
        else:
            kept_attrs.append(row)

    project_columns = [
        "id", "name", "engineering_name", "unit_construction", "unit_design",
        "unit_survey", "unit_supervision", "unit_builder", "start_date",
    ]
    projects = read_rows(src, "projects")
    insert_sql = (
        f"insert into projects ({','.join(project_columns)}) "
        f"values ({','.join(['?'] * len(project_columns))})"
    )
    for p in projects:
        dst.execute(
            insert_sql,
            [p.get("id"), p.get("name"), p.get("engineering_name"),
             p.get("unit_construction"), p.get("unit_design"), p.get("unit_survey"),
             p.get("unit_supervision"), p.get("unit_builder"),
             start_dates.get(p.get("id"))],
        )
    print(f"[3/5] 迁移项目 {len(projects)} 条，开工日期 {len(start_dates)} 条")

    # ---- 属性表（去掉开工日期行）----
    if kept_attrs:
        cols = ["id", "project_id", "attr_key", "attr_value"]
        sql = f"insert into project_attributes ({','.join(cols)}) values (?,?,?,?)"
        for r in kept_attrs:
            dst.execute(sql, [r.get("id"), r.get("project_id"), r.get("attr_key"), r.get("attr_value")])

    # ---- 其余层级表：原样复制，日期列归一化 ----
    for table in COPY_TABLES:
        rows = read_rows(src, table)
        if not rows:
            continue
        cols = list(rows[0].keys())
        sql = f"insert into {table} ({','.join(cols)}) values ({','.join(['?'] * len(cols))})"
        for r in rows:
            values = [
                normalize_date(r[c]) if c in DATE_COLUMNS else r[c] for c in cols
            ]
            dst.execute(sql, values)
        print(f"[4/5] 迁移 {table}: {len(rows)} 条")

    dst.commit()

    print("[5/5] 校验新库计数：")
    for table in ["projects", "project_attributes", "unit_projects",
                  "division_projects", "cell_projects", "process_items"]:
        n = dst.execute(f"select count(*) from {table}").fetchone()[0]
        print(f"    {table}: {n}")

    src.close()
    dst.close()
    print("迁移完成。")


if __name__ == "__main__":
    main()
