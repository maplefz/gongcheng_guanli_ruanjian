"""生成演示用测试数据 -> data/test_data.db（不改动真实库）。

用法（在 backend 目录或任意目录均可）：
    python gen_test_data.py

做法：从 data/project_data.db 只读复制表结构（含后期补列和索引），
再写入 3 个演示项目（水利 / 市政 / 房建各 1 个，开工年份跨 2026 与 2027）、
单位/分部/单元/工序层级、按项目隔离的送检记录。
所有建设单位、勘察设计、监理、施工单位名称均为虚构，与现实企业无关。

程序默认读 data/project_data.db；要用本演示库，把 backend/.env 的
DATABASE_URL 改成 sqlite:///./data/test_data.db 后重启程序即可。
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "project_data.db"
DST = ROOT / "data" / "test_data.db"

# ---------------------------------------------------------------- 层级配置
# 每个分部下的单元工程名称；工序按单元名 + 施工区段自动派生。
# 地名「云川 / 青溪 / 岚汀 / 云汀 / 禹泽 / 恒岳 / 广宇」均为虚构，不对应真实机构。
PROJECTS = [
    {
        "code": "SL",
        "category": "水利",
        "name": "青溪泵站",
        "engineering_name": "云川市青溪县青溪排涝泵站更新改造工程",
        "units": {
            "construction": "云川市青溪县水利建设事务中心",
            "design": "岚汀水利勘测设计有限公司",
            "survey": "云川岩土勘察有限公司",
            "supervision": "云汀工程管理咨询有限公司",
            "builder": "禹泽水利工程有限公司",
        },
        "contract": "YS-SL-2026-001",
        "builder_short": "禹泽水利",
        "supervision_short": "云汀咨询",
        "start_date": date(2026, 2, 10),
        "is_default": 1,
        "segments": [
            "0+000~0+050", "0+050~0+100", "0+100~0+150",
            "左岸 K1+200~K1+260", "右岸 K2+080~K2+140",
            "上游段", "下游段", "Ⅰ仓面", "Ⅱ仓面", "前池段", "出水渠段",
        ],
        "materials": [
            "水泥 P.O 42.5", "钢筋 HRB400E Φ20", "C30 混凝土抗压试块",
            "C25 混凝土抗压试块", "混凝土抗渗试块", "砂（中砂）",
            "碎石 5~31.5mm", "土工击实", "回填土压实度", "橡胶止水带",
            "粉煤灰 Ⅱ 级", "混凝土外加剂",
        ],
        "structure": [
            ("泵站主体工程", [
                ("地基与基础", ["土方开挖", "土方回填", "垫层", "钢筋混凝土底板"]),
                ("主体结构", ["模板", "钢筋", "混凝土浇筑", "砌体工程"]),
                ("金属结构及设备安装", ["闸门埋件安装", "启闭机安装", "水泵机组安装"]),
            ]),
            ("进水渠及前池工程", [
                ("土方开挖与填筑", ["渠道土方开挖", "渠堤土方回填", "基底清理"]),
                ("渠道衬砌", ["砂石垫层", "混凝土预制板铺砌", "伸缩缝施工"]),
                ("护坡工程", ["坡面修整", "格埂混凝土", "草皮护坡"]),
            ]),
            ("附属管理用房", [
                ("地基与基础", ["土方开挖", "基础垫层", "独立基础混凝土"]),
                ("主体结构", ["模板", "钢筋", "混凝土浇筑"]),
            ]),
        ],
    },
    {
        "code": "SZ",
        "category": "市政",
        "name": "滨河路改造",
        "engineering_name": "云川市滨河路雨污分流及道路改造工程（一标段）",
        "units": {
            "construction": "云川市市政工程建设事务中心",
            "design": "岚汀市政工程设计有限公司",
            "survey": "云川岩土勘察有限公司",
            "supervision": "恒岳建设管理有限公司",
            "builder": "云川路桥建设有限公司",
        },
        "contract": "YS-SZ-2026-007",
        "builder_short": "云川路桥",
        "supervision_short": "恒岳管理",
        "start_date": date(2026, 6, 1),
        "is_default": 0,
        "segments": [
            "K0+000~K0+200", "K0+200~K0+400", "K0+400~K0+600",
            "北侧车行道", "南侧车行道", "北侧人行道", "南侧人行道",
            "Y1~Y5 井段", "W3~W8 井段", "交叉口 A 区", "道路东段",
        ],
        "materials": [
            "水泥 P.O 42.5", "水泥稳定碎石", "沥青混合料 AC-13",
            "沥青混合料 AC-20", "C30 混凝土抗压试块", "钢筋 HRB400E Φ12",
            "HDPE 双壁波纹管 DN600", "钢筋混凝土管 DN800", "球墨铸铁检查井盖",
            "土工击实", "路基压实度", "砂浆试块 M7.5",
        ],
        "structure": [
            ("道路工程", [
                ("路基处理", ["清表与基底处理", "路基土方填筑", "软基换填"]),
                ("道路基层", ["水泥稳定碎石下基层", "水泥稳定碎石上基层", "路缘石基础"]),
                ("沥青面层", ["下面层 AC-25", "中面层 AC-20", "上面层 AC-13", "透层油施工"]),
            ]),
            ("排水工程", [
                ("沟槽土方", ["沟槽开挖", "沟槽回填", "基底验槽"]),
                ("管道基础与安装", ["砂石基础", "雨水主管安装", "污水主管安装", "支管连接"]),
                ("检查井", ["井室砌筑", "井筒安装", "井盖座安装"]),
            ]),
            ("交通及照明工程", [
                ("交通设施", ["标志基础", "标线施工", "护栏安装"]),
                ("照明工程", ["路灯基础", "电缆保护管敷设", "灯杆安装"]),
            ]),
        ],
    },
    {
        "code": "FJ",
        "category": "房建",
        "name": "云川安置小区",
        "engineering_name": "云川市城东安置小区（一期）1#~3#楼及地下车库工程",
        "units": {
            "construction": "云川市安居置业发展有限公司",
            "design": "岚汀建筑设计有限公司",
            "survey": "云川岩土勘察有限公司",
            "supervision": "云汀工程管理咨询有限公司",
            "builder": "云川广宇建筑工程有限公司",
        },
        "contract": "YS-FJ-2027-003",
        "builder_short": "广宇建筑",
        "supervision_short": "云汀咨询",
        "start_date": date(2027, 3, 15),
        "is_default": 0,
        "segments": [
            "1~3 轴 / A~B 轴", "4~6 轴 / C~D 轴", "7~9 轴 / E~F 轴",
            "地下一层 Ⅰ 区", "地下一层 Ⅱ 区", "首层 1 单元", "二层 2 单元",
            "屋面层", "东侧外墙", "西侧外墙", "车库坡道段",
        ],
        "materials": [
            "钢筋 HRB400E Φ16", "钢筋 HRB400E Φ20", "钢筋 HRB400E Φ25",
            "水泥 P.O 42.5", "C30 混凝土抗压试块", "C25 混凝土抗压试块",
            "砂浆试块 M7.5", "蒸压加气混凝土砌块", "SBS 防水卷材",
            "砂（中砂）", "碎石 5~31.5mm", "混凝土外加剂",
        ],
        "structure": [
            ("1#楼", [
                ("地基与基础", ["土方开挖", "基础垫层", "基础钢筋", "基础混凝土"]),
                ("主体结构", ["一层梁板模板", "一层梁板钢筋", "一层梁板混凝土", "二层砌体"]),
                ("建筑装饰装修", ["内墙抹灰", "外墙保温", "门窗安装"]),
            ]),
            ("2#楼", [
                ("地基与基础", ["土方开挖", "基础垫层", "基础混凝土"]),
                ("主体结构", ["首层柱钢筋", "首层柱模板", "首层柱混凝土", "二层梁板混凝土"]),
            ]),
            ("地下车库", [
                ("基坑与底板", ["基坑支护", "垫层混凝土", "底板钢筋", "底板混凝土"]),
                ("防水工程", ["底板卷材防水", "侧墙卷材防水", "顶板防水保护层"]),
            ]),
        ],
    },
]

# 混凝土工序识别：单元名含以下关键字，或按序号兜底
CONCRETE_HINTS = ("混凝土", "浇筑", "衬砌", "垫层", "护坡", "压顶", "底板", "基层", "防水保护层")
GRADES = ("C20", "C25", "C30", "C35")

REMARKS = [
    "见证取样，监理旁站", "资料已归档", "送第三方检测", "复检合格",
    "同一批次送检", "待出报告", "监理见证取样", "常规抽检",
]


def d(value: date | None) -> str | None:
    """SQLAlchemy Date 在 SQLite 里存 YYYY-MM-DD 文本。"""
    return value.isoformat() if value else None


def dt(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S.%f")


def build_schema(dst: sqlite3.Connection) -> None:
    """只读复制真实库的表/索引定义，保证与程序期望的 schema 完全一致。"""
    src = sqlite3.connect(SRC.as_uri() + "?mode=ro", uri=True)
    try:
        rows = src.execute(
            "SELECT type, sql FROM sqlite_master "
            "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
            "ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END, name"
        ).fetchall()
    finally:
        src.close()
    for _type, sql in rows:
        dst.execute(sql)
    dst.commit()


def main() -> None:
    if DST.name != "test_data.db":
        raise RuntimeError("目标文件名防呆检查失败")
    # 重新生成时连 WAL 附属文件一起清掉，保证交付的是独立单文件
    for suffix in ("", "-wal", "-shm"):
        path = Path(str(DST) + suffix)
        if path.exists():
            path.unlink()
    dst = sqlite3.connect(DST)
    dst.execute("PRAGMA foreign_keys=ON")
    build_schema(dst)

    counters = {t: 0 for t in (
        "projects", "project_attributes", "unit_projects", "division_projects",
        "cell_projects", "process_items", "inspection_records",
    )}

    def add(table: str, **values) -> int:
        counters[table] += 1
        values["id"] = counters[table]
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        dst.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))
        return values["id"]

    for p in PROJECTS:
        year = p["start_date"].year
        pid = add(
            "projects",
            name=p["name"],
            engineering_name=p["engineering_name"],
            unit_construction=p["units"]["construction"],
            unit_design=p["units"]["design"],
            unit_survey=p["units"]["survey"],
            unit_supervision=p["units"]["supervision"],
            unit_builder=p["units"]["builder"],
            start_date=d(p["start_date"]),
            is_default=p["is_default"],
        )
        for key, value in [
            ("工程类别", p["category"]),
            ("项目合同编号", p["contract"]),
            ("施工简称", p["builder_short"]),
            ("监理简称", p["supervision_short"]),
            ("项目部", f"{p['units']['builder']}\n{p['engineering_name']}项目经理部"),
            ("监理部", f"{p['units']['supervision']}\n{p['engineering_name']}项目监理部"),
        ]:
            add("project_attributes", project_id=pid, attr_key=key, attr_value=value)

        div_seq = 0
        for u_idx, (unit_name, divisions) in enumerate(p["structure"], start=1):
            unit_code = f"{p['code']}-{u_idx:02d}"
            uid = add("unit_projects", project_id=pid, name=unit_name, code=unit_code)

            for d_idx, (div_name, cells) in enumerate(divisions, start=1):
                div_code = f"{unit_code}-{d_idx:02d}"
                div_start = p["start_date"] + timedelta(days=14 * div_seq)
                div_end = div_start + timedelta(days=45)
                div_seq += 1
                did = add(
                    "division_projects",
                    unit_id=uid,
                    name=f"{unit_name}{div_name}",
                    code=div_code,
                    start_date=d(div_start),
                    end_date=d(div_end),
                )

                for c_idx, cell_name in enumerate(cells, start=1):
                    inspection_date = div_start + timedelta(days=6 + 7 * c_idx)
                    cid = add(
                        "cell_projects",
                        division_id=did,
                        name=cell_name,
                        unit_code=f"{div_code}-{c_idx:02d}",
                        code=f"BY-{year}-{p['code']}-{counters['cell_projects'] + 1:03d}",
                        inspection_date=d(inspection_date) if c_idx % 4 != 0 else None,
                    )

                    for pr_idx in range(2 + (c_idx + d_idx) % 2):
                        seq = counters["process_items"] + 1
                        seg = p["segments"][(seq + pr_idx) % len(p["segments"])]
                        location = f"{cell_name}（{seg}）"
                        process_date = inspection_date - timedelta(days=3) + timedelta(days=3 * pr_idx)
                        concrete = (
                            any(k in cell_name for k in CONCRETE_HINTS) and pr_idx == 0
                        ) or seq % 9 == 0
                        grade = GRADES[seq % len(GRADES)]
                        concrete_location = location if concrete else None
                        if concrete:
                            remarks = (
                                f"浇筑时间：{d(process_date)}；浇筑标号：{grade}；"
                                f"浇筑部位：{location}；28天：{d(process_date + timedelta(days=28))}"
                            )
                        else:
                            remarks = REMARKS[seq % len(REMARKS)] if seq % 3 == 0 else ""
                        add(
                            "process_items",
                            cell_id=cid,
                            location_detail=location,
                            process_date=d(process_date),
                            is_concrete=int(concrete),
                            is_completed=int(seq % 3 == 0),
                            remarks=remarks,
                            inspection_code=f"BY-{year}-{p['code']}-P{seq:03d}",
                            concrete_grade=grade if concrete else None,
                            concrete_location=concrete_location,
                        )

        # 送检记录：每项目 12 条，覆盖合格 / 不合格 / 待出报告三种显示状态
        for i, material in enumerate(p["materials"][:12]):
            send_date = p["start_date"] + timedelta(days=20 + 12 * i)
            report_year = send_date.year
            pending = i % 5 == 0
            report_date = None if pending else send_date + timedelta(days=4 + i % 3)
            report_no = None if pending else f"JC-{report_year}-{p['code']}-{i + 1:03d}"
            if pending:
                result, remark = None, "待出报告"
            elif i % 7 == 3:
                result, remark = "不合格", "已复检，待闭环"
            else:
                result, remark = "合格", REMARKS[i % len(REMARKS)]
            stamp = datetime.combine(send_date, datetime.min.time()) + timedelta(hours=9, minutes=12 + i)
            add(
                "inspection_records",
                project_id=pid,
                project=material,
                send_date=d(send_date),
                report_date=d(report_date),
                report_no=report_no,
                result=result,
                remark=remark,
                created_at=dt(stamp),
                updated_at=dt(stamp + timedelta(hours=1, minutes=8)),
            )

    dst.commit()
    print("生成完成:", DST)
    for p in PROJECTS:
        print(f"  {p['category']} / {p['name']} / 开工 {d(p['start_date'])}")
    for table, count in counters.items():
        print(f"  {table:22s} {count:4d}")
    print("  test_block_links      0  (试块页读线上 KV，演示库不伪造 KV key)")

    # 自检：完整性与外键，任何异常直接抛错
    assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert dst.execute("PRAGMA foreign_key_check").fetchall() == []
    dst.close()


if __name__ == "__main__":
    main()
