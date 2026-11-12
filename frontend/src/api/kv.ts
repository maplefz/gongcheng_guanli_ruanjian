import { client } from './client';
import type { KVConfig, KVKeysPage, KVRecord, KVRecordsResult } from '../types';

/** 试块记录（Cloudflare Workers KV）接口；类型定义在 types/index.ts。 */

export const getKVConfig = () => client.get<KVConfig>('/kv/config').then((r) => r.data);

export const saveKVConfig = (payload: {
  account_id: string;
  namespace_id: string;
  api_token: string;
}) => client.put<KVConfig>('/kv/config', payload).then((r) => r.data);

export const testKVConnection = () =>
  client.post<{ ok: boolean; sample_keys: string[] }>('/kv/test').then((r) => r.data);

export const listKVKeys = (params: { prefix?: string; limit?: number; cursor?: string }) =>
  client.get<KVKeysPage>('/kv/keys', { params }).then((r) => r.data);

/**
 * 试块记录分页查询。
 *
 * 元数据（项目/标号/部位/日期）由后端本地索引提供，只对当前页读 KV value，
 * 所以翻页成本 = page_size 次 read；key 列表 60 秒内缓存，翻页不重复 list。
 * refresh=true 强制重新 list；backfill=true 顺便读未知 key 补索引。
 */
export const listKVRecords = (params?: {
  page?: number;
  pageSize?: number;
  project?: string;
  location?: string;
  refresh?: boolean;
  backfill?: boolean;
}) =>
  client
    .get<KVRecordsResult>('/kv/records', {
      params: {
        page: params?.page ?? 1,
        page_size: params?.pageSize ?? 10,
        project: params?.project || undefined,
        location: params?.location || undefined,
        refresh: params?.refresh ? 1 : 0,
        backfill: params?.backfill ? 1 : 0,
      },
    })
    .then((r) => r.data);

export const setKVInspected = (key: string, inspected: boolean) =>
  client
    .post(`/kv/records/${encodeURIComponent(key)}/inspected`, { inspected })
    .then((r) => r.data);

export const getKVValue = (key: string) =>
  client
    .get<{ key: string; text: string; encoding: string }>(`/kv/values/${encodeURIComponent(key)}`)
    .then((r) => r.data);

export const putKVValue = (key: string, value: string) =>
  client.put(`/kv/values/${encodeURIComponent(key)}`, { key, value }).then((r) => r.data);

export const deleteKVValue = (key: string) =>
  client.delete(`/kv/values/${encodeURIComponent(key)}`).then((r) => r.data);

export const bulkDeleteKVValues = (keys: string[]) =>
  client.post('/kv/values/bulk-delete', { keys }).then((r) => r.data);
