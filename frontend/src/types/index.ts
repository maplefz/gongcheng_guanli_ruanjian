// 与后端 Pydantic schema 对应的类型定义

export interface ProjectListItem {
  id: number;
  name: string | null;
  engineering_name: string | null;
  /** 是否为「默认项目」（软件启动时自动打开） */
  is_default: boolean;
}

export interface ProjectAttribute {
  id: number;
  attr_key: string;
  attr_value: string | null;
}

export interface Project {
  id: number;
  name: string | null;
  engineering_name: string | null;
  unit_construction: string | null;
  unit_design: string | null;
  unit_survey: string | null;
  unit_supervision: string | null;
  unit_builder: string | null;
  start_date: string | null;
  is_default: boolean;
  attributes: ProjectAttribute[];
}

export interface Unit {
  id: number;
  project_id: number;
  name: string | null;
  code: string | null;
}

export interface Division {
  id: number;
  unit_id: number;
  name: string | null;
  code: string | null;
  start_date: string | null;
  end_date: string | null;
}

export interface Cell {
  id: number;
  division_id: number;
  name: string | null;
  unit_code: string | null;
  code: string | null;
  inspection_date: string | null;
}

export interface ProcessItem {
  id: number;
  cell_id: number;
  location_detail: string | null;
  process_date: string | null;
  is_concrete: boolean;
  concrete_grade: string | null;
  concrete_location: string | null;
  is_completed: boolean;
  inspection_code: string | null;
  remarks: string | null;
}

export interface DivisionImportResult {
  unit_total: number;
  division_total: number;
  cell_total: number;
  unit_created: number;
  division_created: number;
  cell_created: number;
  cell_updated: number;
}

export type BatchItemType = 'unit' | 'division' | 'cell';

// ---------------- 工序资料生成 ----------------

/** Cascader 二级节点：一个部位类型对应一份规则文件。 */
export interface DocTypeLeaf {
  value: string;
  label: string;
  rule: string;
}

/** Cascader 一级节点：按大类（category）分组。 */
export interface DocTypeNode {
  value: string;
  label: string;
  children: DocTypeLeaf[];
}

export type DocFormFieldType =
  | 'number'
  | 'text'
  | 'textarea'
  | 'date'
  | 'select'
  | 'boolean'
  | 'radio'
  /** 数值 + 单位：右侧带一个单位下拉，渲染成「1200m³」 */
  | 'measure';

/** 规则文件里的 form_fields：对话框要渲染的填写项（一套模板 = 一套填写页）。 */
export interface DocFormField {
  key: string;
  label: string;
  type: DocFormFieldType;
  alias?: string[];
  unit?: string;
  default?: unknown;
  help?: string;
  options?: { label: string; value: string }[];
  /** 分区标题：连续的、section 相同的字段归为同一组，标题下显示 note */
  section?: string;
  /** 分区小字说明（质量要求等），显示在分区标题下方 */
  note?: string;
  /** 输入框占位文案 */
  placeholder?: string;
  /** 标签右侧问号图标的提示文案（监理抽检比例等） */
  popup?: string;
  /** 单选是否允许再次点击取消勾选（默认 true） */
  allow_uncheck?: boolean;
  /** type=measure：单位下拉的选项，缺省用全局 m / m² / m³ / t / 个 / 自定义 */
  unit_options?: string[];
  /** type=measure：默认选中的单位，缺省用全局 m³ */
  default_unit?: string;
}

/** GET /doc-types/{doc_type} 的返回：表单定义 + 产物清单。 */
export interface DocTypeDetail {
  doc_type: string;
  title: string;
  category: string;
  form_fields: DocFormField[];
  documents: { name: string; kind: string }[];
}

/** 送检记录（送检管理页，按项目隔离）。 */
export interface InspectionRecord {
  id: number;
  project_id: number;
  /** 送检项目 / 材料名称 */
  project: string | null;
  send_date: string | null;
  report_date: string | null;
  report_no: string | null;
  result: string | null;
  remark: string | null;
  updated_at: string | null;
}

/** 后端 PATCH 可改的字段（内联编辑只传改动项）。 */
export type InspectionRecordPatch = Partial<
  Pick<
    InspectionRecord,
    'project' | 'send_date' | 'report_date' | 'report_no' | 'result' | 'remark'
  >
>;

/** 送检指南（由 YAML 生成，后端按文件摘要缓存）。 */
export interface InspectionGuide {
  rows: {
    category: string;
    project: string;
    item: string;
    sample_count: string;
    standard: string;
    remark: string;
  }[];
  version: string;
  generated_at: string | null;
  cached: boolean;
  error: string | null;
}

// ---------------- 施工日志 ----------------

/** 施工日志：一个项目一天一条。 */
export interface ConstructionLog {
  id: number;
  project_id: number;
  log_date: string;
  weather: string | null;
  temp_max: string | null;
  temp_min: string | null;
  production: string | null;
  quality_safety: string | null;
  materials: string | null;
  updated_at: string | null;
}

/** 页面上可编辑的六个字段（表单值恒为字符串；项目与日期由页面带入）。 */
export interface ConstructionLogDraft {
  weather: string;
  temp_max: string;
  temp_min: string;
  production: string;
  quality_safety: string;
  materials: string;
}

// ---------------- 试块记录（Cloudflare Workers KV） ----------------

/** KV 连接配置（Token 只回显尾部 4 位）。 */
export interface KVConfig {
  account_id: string;
  namespace_id: string;
  token_hint: string;
  configured: boolean;
}

export interface KVKeyItem {
  name: string;
  expiration?: number | null;
  metadata?: unknown;
}

export interface KVKeysPage {
  keys: KVKeyItem[];
  cursor: string;
}

/** 一条试块记录（由 KV value + 本地索引拼出）。 */
export interface KVRecord {
  key: string;
  project: string;
  grade: string;
  location: string;
  date: string;
  inspected: boolean;
  expiration?: number | null;
  error: string;
}

export interface KVRecordsResult {
  records: KVRecord[];
  /** 当前筛选条件下的总条数（不是本次返回的条数） */
  total: number;
  page: number;
  page_size: number;
  pages: number;
  projects: string[];
  locations: string[];
  /** KV 里存在、本地索引还没收录的条数（点「立即同步」补齐） */
  unknown_count: number;
  /** 本地索引里有、KV 里已删除的条数（加载时自动清理） */
  orphan_count: number;
  /** 本次是否真的发起了 list 请求（false = 命中 60 秒缓存） */
  listed: boolean;
  /** 本次为补索引读了多少条 value（0 = 没补） */
  backfilled: number;
  synced_at: string;
}
