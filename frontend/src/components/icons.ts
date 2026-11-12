import {
  ArrowDownIcon,
  BulletpointIcon,
  ArrowUpIcon,
  CatalogIcon,
  City15Icon,
  CloseIcon,
  ControlPlatformIcon,
  DeleteIcon,
  File1Icon,
  InfoCircleIcon,
  LinkIcon,
  Setting1Icon,
  StarIcon,
  ToolsCircleIcon,
  UploadIcon,
} from 'tdesign-icons-vue-next';

/**
 * 统一图标映射：只使用 `tdesign-icons-vue-next`，**按需逐个具名导入**。
 *
 * 注意：这里只登记当前真正用到的图标。新增图标时在这里加一行，
 * 不要在别处再 import 一次同名图标，避免同一图标被打包成两份。
 *
 * 当前使用点：
 * - city / file1 → 全局顶栏（AppHeader）
 * - tools / setting → 左侧导航（ProjectNav）
 * - catalog / controlPlatform / bulletpoint → 施工日志 / 试块记录 / 送检管理
 * - delete → 批量管理弹窗（BatchManageDialog）
 * - infoCircle → 字段标签的填写提示（Field）
 */
export const icons = {
  /** 项目名称前缀图标 */
  city: City15Icon,
  /** 「项目信息」按钮图标 */
  file1: File1Icon,
  /** 「小工具」菜单图标 */
  tools: ToolsCircleIcon,
  /** 「设置」菜单图标 */
  setting: Setting1Icon,
  /** 「施工日志」菜单图标 */
  catalog: CatalogIcon,
  /** 「试块记录」菜单图标 */
  controlPlatform: ControlPlatformIcon,
  /** 「送检管理」菜单图标 */
  bulletpoint: BulletpointIcon,
  /** 外链图标（试块记录页跳转到提醒网站） */
  link: LinkIcon,
  /** 「默认项目」标签图标 */
  star: StarIcon,
  /** 批量管理里的删除按钮 */
  delete: DeleteIcon,
  /** 字段标签右侧的填写提示图标 */
  infoCircle: InfoCircleIcon,
  /** 「合并文档」：选择文件 / 列表排序 / 移除 */
  upload: UploadIcon,
  arrowUp: ArrowUpIcon,
  arrowDown: ArrowDownIcon,
  close: CloseIcon,
};
