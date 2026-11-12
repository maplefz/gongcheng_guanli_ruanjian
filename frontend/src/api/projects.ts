import { client } from './client';
import type {
  DivisionImportResult,
  Project,
  ProjectAttribute,
  ProjectListItem,
} from '../types';

export const listProjects = () =>
  client.get<ProjectListItem[]>('/projects').then((r) => r.data);

export const getProject = (id: number) =>
  client.get<Project>(`/projects/${id}`).then((r) => r.data);

export const createProject = (payload: { name: string; engineering_name?: string }) =>
  client.post<Project>('/projects', payload).then((r) => r.data);

export const updateProject = (id: number, payload: Partial<Project>) =>
  client.put<Project>(`/projects/${id}`, payload).then((r) => r.data);

export const replaceProjectAttributes = (
  id: number,
  attributes: Pick<ProjectAttribute, 'attr_key' | 'attr_value'>[],
) => client.put<Project>(`/projects/${id}/attributes`, attributes).then((r) => r.data);

export const deleteProject = (id: number) => client.delete(`/projects/${id}`);

/**
 * 「默认项目」开关：软件启动时自动打开该项目。
 * 设为默认会清掉其它项目的标记（后端在同一事务里保证唯一）；
 * 传 false 表示取消当前项目的默认标记。
 */
export const setProjectDefault = (id: number, isDefault: boolean) =>
  (isDefault
    ? client.put<Project>(`/projects/${id}/default`)
    : client.delete<Project>(`/projects/${id}/default`)
  ).then((r) => r.data);

/**
 * 导入项目划分表：把 xlsx 文件本身作为请求体直接上传，
 * 后端解析出单位工程 / 分部工程 / 单元工程并写入该项目。
 */
export const importDivision = (id: number, file: File) =>
  client
    .post<DivisionImportResult>(`/projects/${id}/import-division`, file, { timeout: 60000 })
    .then((r) => r.data);
