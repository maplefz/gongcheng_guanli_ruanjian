import { client } from './client';
import type { Cell, Division, ProcessItem, Unit } from '../types';

/**
 * 工程层级（单位工程 → 分部工程 → 单元工程 → 工序）的全部接口。
 *
 * 这三层是同构的 CRUD（按上级 id 列表 + 新建 / 修改 / 删除），加字段时总是一起改，
 * 所以放在一个文件里，避免 4 个十几行的文件各自散落。
 */

// ---------------- 单位工程 ----------------
export const listUnits = (projectId: number) =>
  client.get<Unit[]>(`/projects/${projectId}/units`).then((r) => r.data);

export const createUnit = (payload: { project_id: number; name: string; code?: string }) =>
  client.post<Unit>('/units', payload).then((r) => r.data);

export const updateUnit = (id: number, payload: { name?: string; code?: string }) =>
  client.put<Unit>(`/units/${id}`, payload).then((r) => r.data);

export const deleteUnit = (id: number) => client.delete(`/units/${id}`);

// ---------------- 分部工程 ----------------
export const listDivisions = (unitId: number) =>
  client.get<Division[]>(`/units/${unitId}/divisions`).then((r) => r.data);

export const createDivision = (payload: {
  unit_id: number;
  name: string;
  code?: string;
  start_date?: string | null;
  end_date?: string | null;
}) => client.post<Division>('/divisions', payload).then((r) => r.data);

export const updateDivision = (
  id: number,
  payload: {
    name?: string;
    code?: string;
    start_date?: string | null;
    end_date?: string | null;
  },
) => client.put<Division>(`/divisions/${id}`, payload).then((r) => r.data);

export const deleteDivision = (id: number) => client.delete(`/divisions/${id}`);

// ---------------- 单元工程 ----------------
export const listCells = (divisionId: number) =>
  client.get<Cell[]>(`/divisions/${divisionId}/cells`).then((r) => r.data);

export const createCell = (payload: {
  division_id: number;
  name: string;
  unit_code?: string;
  code?: string;
  inspection_date?: string | null;
}) => client.post<Cell>('/cells', payload).then((r) => r.data);

export const updateCell = (
  id: number,
  payload: {
    name?: string;
    unit_code?: string;
    code?: string;
    inspection_date?: string | null;
  },
) => client.put<Cell>(`/cells/${id}`, payload).then((r) => r.data);

export const deleteCell = (id: number) => client.delete(`/cells/${id}`);

// ---------------- 工序 ----------------
export const listProcesses = (cellId: number) =>
  client.get<ProcessItem[]>(`/cells/${cellId}/processes`).then((r) => r.data);

export const createProcess = (payload: {
  cell_id: number;
  location_detail: string;
  process_date?: string | null;
  is_concrete?: boolean;
  concrete_grade?: string | null;
  concrete_location?: string | null;
  is_completed?: boolean;
  inspection_code?: string;
  remarks?: string;
}) => client.post<ProcessItem>('/processes', payload).then((r) => r.data);

export const updateProcess = (
  id: number,
  payload: {
    location_detail?: string;
    process_date?: string | null;
    is_concrete?: boolean;
    concrete_grade?: string | null;
    concrete_location?: string | null;
    is_completed?: boolean;
    inspection_code?: string;
    remarks?: string;
  },
) => client.put<ProcessItem>(`/processes/${id}`, payload).then((r) => r.data);

export const deleteProcess = (id: number) => client.delete(`/processes/${id}`);
