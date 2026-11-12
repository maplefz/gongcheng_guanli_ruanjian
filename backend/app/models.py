"""SQLAlchemy 数据模型（7 张表）。

沿用原 Streamlit 版表结构，改进点：把「开工日期」从 EAV 属性表提升为
Project.start_date 真实日期列。级联删除依赖 ORM 的 cascade="all, delete-orphan"。
"""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True)
    name = Column(String)               # 项目简称（侧边栏显示）
    engineering_name = Column(String)   # 工程名称（完整全称）

    unit_construction = Column(String)  # 建设单位
    unit_design = Column(String)        # 设计单位
    unit_survey = Column(String)        # 勘察单位
    unit_supervision = Column(String)   # 监理单位
    unit_builder = Column(String)       # 施工单位

    start_date = Column(Date, nullable=True)  # 开工日期（原 EAV 属性提升为真实列）

    # 是否「默认项目」：软件启动时自动打开的项目。全库最多一条为 True。
    is_default = Column(Boolean, default=False)

    attributes = relationship(
        "ProjectAttribute", back_populates="project", cascade="all, delete-orphan"
    )
    units = relationship(
        "UnitProject", back_populates="project", cascade="all, delete-orphan"
    )
    construction_logs = relationship(
        "ConstructionLog", back_populates="project", cascade="all, delete-orphan"
    )


class ProjectAttribute(Base):
    __tablename__ = "project_attributes"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    attr_key = Column(String)    # 属性名（如「开工日期」以外的自定义字段）
    attr_value = Column(String)  # 属性值

    project = relationship("Project", back_populates="attributes")


class UnitProject(Base):
    __tablename__ = "unit_projects"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    name = Column(String)  # 单位工程名称
    code = Column(String)  # 编号

    project = relationship("Project", back_populates="units")
    divisions = relationship(
        "DivisionProject", back_populates="unit", cascade="all, delete-orphan"
    )


class DivisionProject(Base):
    __tablename__ = "division_projects"

    id = Column(Integer, primary_key=True)
    unit_id = Column(Integer, ForeignKey("unit_projects.id"))
    name = Column(String)  # 分部工程名称
    code = Column(String)  # 编号
    start_date = Column(Date)  # 开工日期
    end_date = Column(Date)    # 完工日期

    unit = relationship("UnitProject", back_populates="divisions")
    cells = relationship(
        "CellProject", back_populates="division", cascade="all, delete-orphan"
    )


class CellProject(Base):
    __tablename__ = "cell_projects"

    id = Column(Integer, primary_key=True)
    division_id = Column(Integer, ForeignKey("division_projects.id"))
    name = Column(String)       # 单元工程名称
    unit_code = Column(String)  # 单元工程编号
    code = Column(String)       # 报验单编号
    inspection_date = Column(Date)  # 报验日期

    division = relationship("DivisionProject", back_populates="cells")
    processes = relationship(
        "ProcessItem", back_populates="cell", cascade="all, delete-orphan"
    )


class ProcessItem(Base):
    __tablename__ = "process_items"

    id = Column(Integer, primary_key=True)
    cell_id = Column(Integer, ForeignKey("cell_projects.id"))

    location_detail = Column(String)              # 施工部位
    process_date = Column(Date)                   # 施工日期
    is_concrete = Column(Boolean, default=False)  # 是否涉及混凝土
    concrete_grade = Column(String)               # 浇筑标号（C15~C35，仅混凝土工序）
    concrete_location = Column(String)            # 浇筑部位（仅混凝土工序）
    is_completed = Column(Boolean, default=False)  # 资料是否完成
    remarks = Column(String)                      # 备注
    inspection_code = Column(String)              # 工序内的报验单编号

    cell = relationship("CellProject", back_populates="processes")


class TestBlockLink(Base):
    """混凝土试块记录与 Cloudflare KV key 的对应关系。

    KV 没有「按值查询」能力，若每次保存都扫一遍 KV 找同一条记录，读次数会浪费额度。
    这里在本地留一份索引：(项目, 浇筑部位, 浇筑日期) -> kv_key。
    - 命中索引：直接覆盖该 key 的值；
    - 未命中：扫一次 KV（最多 1000 个 key）确认是否已有同一条记录，避免重复创建。
    """

    __tablename__ = "test_block_links"

    id = Column(Integer, primary_key=True)
    kv_key = Column(String, unique=True)   # KV 中的 key（batch-<时间戳>-<随机>）
    project = Column(String)               # 项目简称
    grade = Column(String)                 # 浇筑标号（列表筛选/展示用，避免为了排序读全量 value）
    location = Column(String)              # 浇筑部位
    block_date = Column(Date)              # 浇筑日期
    updated_at = Column(DateTime)          # 最近一次推送时间
    # 最近一次写入 KV 的内容指纹（项目|日期|标号|部位）；与本次一致就跳过 KV 读写，省额度。
    # 从 KV 反推补进来的索引行为空，下次保存会正常写一次。
    signature = Column(String)


class InspectionRecord(Base):
    """送检记录：一行 = 一次送检，按项目隔离。

    - `project_id` 归属哪个数据库项目（送检管理页按它过滤）；
    - `project` 列是「送检项目名称」（如混凝土试块、钢筋原材），不是项目简称。
    """

    __tablename__ = "inspection_records"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), index=True)
    project = Column(String)                 # 送检项目 / 材料名称
    send_date = Column(Date)                 # 送检日期
    report_date = Column(Date)               # 报告日期
    report_no = Column(String)               # 报告编号
    result = Column(String)                  # 结果（合格 / 不合格 / 实测值等）
    remark = Column(String)                  # 备注
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class ConstructionLog(Base):
    """施工日志：一行 = 某个项目某一天的日志，按项目隔离。

    同一 (项目, 日期) 只允许一条，保存时走 upsert，避免重复记录；
    日期列表单独提供（轻量），供日期选择器的「已记录」小蓝点使用。
    """

    __tablename__ = "construction_logs"
    __table_args__ = (UniqueConstraint("project_id", "log_date", name="uq_construction_log_day"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    log_date = Column(Date, nullable=False)

    weather = Column(String)        # 天气
    temp_max = Column(String)       # 最高气温（含单位，按文本保存）
    temp_min = Column(String)       # 最低气温

    production = Column(Text)       # 生产情况记录
    quality_safety = Column(Text)   # 技术质量安全工作
    materials = Column(Text)        # 材料、构配件进场记录

    created_at = Column(DateTime)
    updated_at = Column(DateTime)

    project = relationship("Project", back_populates="construction_logs")
