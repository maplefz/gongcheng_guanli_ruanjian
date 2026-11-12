import { client } from './client';
import type {
  InspectionGuide,
  InspectionRecord,
  InspectionRecordPatch,
} from '../types';

/** 某个项目的送检记录（按送检日期倒序）。 */
export const listInspectionRecords = (projectId: number) =>
  client
    .get<InspectionRecord[]>('/inspections', { params: { project_id: projectId } })
    .then((r) => r.data);

export const createInspectionRecord = (payload: {
  project_id: number;
  project: string;
  send_date?: string | null;
}) => client.post<InspectionRecord>('/inspections', payload).then((r) => r.data);

/** 内联编辑：只提交改动字段，后端逐个 setattr。 */
export const updateInspectionRecord = (id: number, patch: InspectionRecordPatch) =>
  client.patch<InspectionRecord>(`/inspections/${id}`, patch).then((r) => r.data);

export const deleteInspectionRecord = (id: number) => client.delete(`/inspections/${id}`);

/**
 * 送检指南：YAML 没改动时后端直接返回缓存（cached=true），
 * refresh=true 可强制重新解析。
 */
export const getInspectionGuide = (projectId: number, refresh = false) =>
  client
    .get<InspectionGuide>('/inspections/guide', {
      params: { project_id: projectId, refresh },
    })
    .then((r) => r.data);
