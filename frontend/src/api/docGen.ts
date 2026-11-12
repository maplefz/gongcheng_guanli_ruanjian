import { client, filenameFrom, saveBlob } from './client';
import type { DocTypeDetail, DocTypeNode } from '../types';

export const listDocTypes = () => client.get<DocTypeNode[]>('/doc-types').then((r) => r.data);

export const getDocType = (docType: string) =>
  client.get<DocTypeDetail>(`/doc-types/${encodeURIComponent(docType)}`).then((r) => r.data);

export interface DocGenPayload {
  cell_id: number;
  /** 施工部位（工序项 location_detail） */
  location_detail: string;
  doc_type: string;
  form_values: Record<string, unknown>;
  /** true = 合并导出为一个 docx；false = 打包 ZIP */
  merge: boolean;
}

/**
 * 生成工序资料并触发下载。
 * 返回 degraded：请求了「合并导出」但产物含 Excel，后端已自动降级为 ZIP。
 */
export async function generateDoc(payload: DocGenPayload): Promise<{ degraded: boolean }> {
  const response = await client.post('/doc-generate', payload, {
    responseType: 'blob',
    timeout: 60000,
  });
  saveBlob(
    response.data as Blob,
    filenameFrom(response.headers['content-disposition'], '工序资料.zip'),
  );
  return { degraded: response.headers['x-doc-degraded'] === '1' };
}
