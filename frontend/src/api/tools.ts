import { client, filenameFrom, saveBlob } from './client';

/**
 * 小工具「合并文档」：按数组顺序把多份 docx 合并成一份并自动下载。
 *
 * FormData 里的顺序就是后端的合并顺序，所以调用方必须传用户排好序的列表。
 * 每份后续文档由后端在开头插入分页符，不会紧接上一份的末尾。
 */
export async function mergeDocs(files: File[]): Promise<void> {
  const form = new FormData();
  files.forEach((file) => form.append('files', file, file.name));

  const response = await client.post('/tools/merge-docs', form, {
    responseType: 'blob',
    // 大文档合并（几十份）可能要十几秒，给足超时
    timeout: 180000,
  });
  saveBlob(
    response.data as Blob,
    filenameFrom(response.headers['content-disposition'], '合并文档.docx'),
  );
}
