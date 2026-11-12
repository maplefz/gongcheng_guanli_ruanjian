"""生成施工日志展示数据：按各项目施工期（开工日 → 该项目最后一道工序日）逐日一条。

用法（在任意目录执行均可）：
    python backend/gen_demo_logs.py             # 生成/覆盖（固定随机种子，可重复运行）
    python backend/gen_demo_logs.py --clear     # 清空 construction_logs 表

只写施工日志表，不动项目 / 层级 / 工序 / 送检记录。
同一 (项目, 日期) 重复运行为覆盖更新（依赖唯一索引 uq_construction_log_day）。
内容为展示用模拟文本，天气、气温、部位、机械、班组、材料按行业模板与月份随机组合。
"""
from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
DB_PATH = APP_DIR / "data" / "project_data.db"
SEED = 20261110

# 三个展示项目按行业各配一套词汇，避免三个项目日志内容雷同
STYLES = {
    "青溪泵站": {
        "works": [
            "泵房底板钢筋绑扎", "进水池模板安装", "出水涵洞混凝土浇筑", "翼墙砌筑",
            "上下游护坡土方回填", "消力池底板浇筑", "渠道衬砌", "节制闸闸墩浇筑",
            "基坑排水与清基", "土方开挖及外运",
        ],
        "machines": ["反铲挖掘机 2 台", "混凝土泵车 1 台", "装载机 1 台", "汽车吊 1 台", "振动碾 1 台"],
        "crews": ["土方班 12 人", "钢筋班 16 人", "模板班 14 人", "混凝土班 18 人", "砌筑班 10 人"],
        "checks": ["基底验槽复核", "钢筋隐蔽验收", "模板尺寸复核", "混凝土浇筑旁站", "回填压实度检测", "沉降观测"],
        "materials": ["C30 混凝土 86 m³", "HRB400E 钢筋 12 t", "P.O 42.5 水泥 20 t",
                      "中砂 60 t", "碎石 80 t", "橡胶止水带 120 m"],
    },
    "滨河路改造": {
        "works": [
            "K0+400~K0+800 路基填筑", "雨水管沟开挖与管道安装", "检查井砌筑",
            "水泥稳定碎石基层摊铺", "沥青下面层摊铺", "人行道铺装", "路缘石安装",
            "交通标线施工", "绿化种植土换填",
        ],
        "machines": ["摊铺机 1 台", "双钢轮压路机 2 台", "挖掘机 2 台", "自卸汽车 6 辆", "洒水车 1 辆"],
        "crews": ["路基班 14 人", "管道班 10 人", "摊铺班 16 人", "砌筑班 8 人", "标线班 6 人"],
        "checks": ["路基弯沉检测", "管道闭水试验", "基层压实度检测", "沥青到场温度检查", "井盖标高复核"],
        "materials": ["AC-20C 沥青混合料 320 t", "水泥稳定碎石 480 t", "HDPE 双壁波纹管 200 m",
                      "钢筋混凝土排水管 120 m", "球墨铸铁井盖 20 套", "C30 混凝土 24 m³"],
    },
    "云川安置小区": {
        "works": [
            "1# 楼基础底板施工", "2# 楼地下一层墙柱钢筋", "3# 楼主体三层梁板浇筑",
            "4# 楼砌体工程", "地下室外墙防水", "屋面找平层施工", "构造柱与圈梁浇筑",
            "室内抹灰", "外墙保温板粘贴",
        ],
        "machines": ["塔式起重机 2 台", "混凝土泵车 1 台", "施工电梯 2 台", "钢筋切断机 2 台", "砂浆搅拌机 1 台"],
        "crews": ["钢筋班 22 人", "木工班 26 人", "混凝土班 16 人", "砌筑班 18 人", "防水班 8 人"],
        "checks": ["钢筋隐蔽验收", "模板支撑体系检查", "混凝土试块留置", "砌体拉结筋检查",
                   "防水层闭水试验", "沉降观测"],
        "materials": ["HRB400E 钢筋 28 t", "C35 混凝土 160 m³", "蒸压加气混凝土砌块 120 m³",
                      "SBS 防水卷材 600 m²", "P.O 42.5 水泥 16 t", "预拌砂浆 40 t"],
    },
}

DEFAULT_STYLE = {
    "works": ["主体结构施工", "土方开挖与回填", "模板支架搭设", "钢筋安装", "混凝土浇筑"],
    "machines": ["挖掘机 1 台", "混凝土泵车 1 台", "装载机 1 台"],
    "crews": ["土建班 12 人", "钢筋班 10 人", "混凝土班 12 人"],
    "checks": ["隐蔽工程验收", "工序交接检查", "安全检查"],
    "materials": ["C30 混凝土 60 m³", "HRB400E 钢筋 8 t", "P.O 42.5 水泥 10 t"],
}

MONTH_TEMP = {1: 6, 2: 8, 3: 13, 4: 19, 5: 24, 6: 28, 7: 32, 8: 31, 9: 27, 10: 21, 11: 14, 12: 8}
PROGRESS = ["当日计划完成", "完成计划工程量的 85%", "按进度计划推进", "作业面展开顺利", "完成当日浇筑任务"]
SAFETY = ["班前安全技术交底", "临边防护与临时用电巡查", "特种作业人员持证核查", "起重设备例行检查"]
RESULT = ["未发现质量安全隐患", "发现问题已当场整改并复查", "检查评定合格，资料同步签认"]
MATERIAL_TAIL = ["见证取样送检 1 组", "合格证与质保书齐全，已报监理验收", "进场验收合格并按批次堆放"]


def make_row(style: dict, day: date, rng: random.Random) -> tuple[str, ...]:
    weather = rng.choices(
        ["晴", "多云", "阴", "雨", "雪", "雨夹雪"],
        weights=[30, 20, 18, 12, 10, 10] if day.month in (12, 1, 2) else [42, 25, 15, 18, 0, 0],
    )[0]
    high = MONTH_TEMP[day.month] + rng.randint(-3, 3)
    low = high - rng.randint(6, 10)

    work = rng.choice(style["works"])
    production = (
        f"{work}，投入{rng.choice(style['machines'])}、{rng.choice(style['crews'])}，"
        f"{rng.choice(PROGRESS)}。"
    )
    quality = (
        f"{rng.choice(style['checks'])}；{rng.choice(SAFETY)}；{rng.choice(RESULT)}。"
    )
    if rng.random() < 0.72:
        materials = f"{rng.choice(style['materials'])} 进场，{rng.choice(MATERIAL_TAIL)}。"
    else:
        materials = "本日无材料、构配件进场。"
    return weather, f"{high}℃", f"{low}℃", production, quality, materials


def project_ranges(con: sqlite3.Connection):
    return con.execute(
        """
        SELECT p.id, p.name, p.start_date, MAX(pi.process_date) AS last_process
        FROM projects p
        LEFT JOIN unit_projects u ON u.project_id = p.id
        LEFT JOIN division_projects d ON d.unit_id = u.id
        LEFT JOIN cell_projects c ON c.division_id = d.id
        LEFT JOIN process_items pi ON pi.cell_id = c.id
        GROUP BY p.id, p.name, p.start_date
        ORDER BY p.id
        """
    ).fetchall()


UPSERT = """
INSERT INTO construction_logs
    (project_id, log_date, weather, temp_max, temp_min, production,
     quality_safety, materials, created_at, updated_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(project_id, log_date) DO UPDATE SET
    weather = excluded.weather,
    temp_max = excluded.temp_max,
    temp_min = excluded.temp_min,
    production = excluded.production,
    quality_safety = excluded.quality_safety,
    materials = excluded.materials,
    updated_at = excluded.updated_at
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="生成/清除施工日志展示数据")
    parser.add_argument("--clear", action="store_true", help="只清空 construction_logs 表")
    args = parser.parse_args()

    if not DB_PATH.is_file():
        raise SystemExit(f"数据库不存在：{DB_PATH}")
    con = sqlite3.connect(DB_PATH)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "construction_logs" not in tables:
            raise SystemExit("construction_logs 表不存在，请先启动一次程序（create_all 会自动建表）")
        # 幂等保障：老库可能没有这个唯一索引
        con.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_construction_log_day "
            "ON construction_logs(project_id, log_date)"
        )

        if args.clear:
            removed = con.execute("SELECT COUNT(*) FROM construction_logs").fetchone()[0]
            con.execute("DELETE FROM construction_logs")
            con.commit()
            print(f"已清空 construction_logs：删除 {removed} 条")
            return

        now = datetime.now().isoformat(sep=" ", timespec="seconds")
        total = 0
        for pid, name, start_raw, last_raw in project_ranges(con):
            start = date.fromisoformat(start_raw) if start_raw else date(2026, 1, 1)
            end = date.fromisoformat(last_raw) if last_raw else start + timedelta(days=60)
            if end < start:
                end = start
            style = STYLES.get(name, DEFAULT_STYLE)
            rng = random.Random(SEED + pid)
            rows = []
            day = start
            while day <= end:
                rows.append((pid, day.isoformat(), *make_row(style, day, rng), now, now))
                day += timedelta(days=1)
            con.executemany(UPSERT, rows)
            total += len(rows)
            print(f"{name}（id={pid}）：{len(rows)} 条，{start} ~ {end}")
        con.commit()

        print(f"合计写入 {total} 条施工日志")
        sample = con.execute(
            "SELECT project_id, log_date, weather, temp_max, temp_min, production "
            "FROM construction_logs ORDER BY project_id, log_date LIMIT 1"
        ).fetchone()
        print("抽样：", sample)
        counts = con.execute(
            "SELECT project_id, COUNT(*), MIN(log_date), MAX(log_date) "
            "FROM construction_logs GROUP BY project_id ORDER BY project_id"
        ).fetchall()
        for row in counts:
            print(f"  核对 project_id={row[0]}：{row[1]} 条，{row[2]} ~ {row[3]}")
    finally:
        con.close()


if __name__ == "__main__":
    main()
