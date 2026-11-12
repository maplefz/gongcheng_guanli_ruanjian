import { client } from './client';
import type { ConstructionLog, ConstructionLogDraft } from '../types';

/** 该项目已填写施工日志的日期（YYYY-MM-DD），用于日期选择器打小蓝点。 */
export const listConstructionLogDates = (projectId: number) =>
  client
    .get<string[]>('/construction-logs/dates', { params: { project_id: projectId } })
    .then((r) => r.data);

/** 某项目某天的日志；没填过返回 null。 */
export const getConstructionLog = (projectId: number, logDate: string) =>
  client
    .get<ConstructionLog | null>('/construction-logs', {
      params: { project_id: projectId, log_date: logDate },
    })
    .then((r) => r.data);

/** 保存/覆盖当天日志；六个字段全空时后端删除记录并返回 null。 */
export const saveConstructionLog = (
  payload: ConstructionLogDraft & { project_id: number; log_date: string },
) => client.put<ConstructionLog | null>('/construction-logs', payload).then((r) => r.data);
