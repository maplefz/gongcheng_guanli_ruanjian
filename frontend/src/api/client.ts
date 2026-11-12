import axios from 'axios';

/** 统一 axios 实例：开发期经 Vite 代理到 FastAPI（见 vite.config.ts）。 */
export const client = axios.create({
  baseURL: '/api',
  timeout: 15000,
});

// 把后端 detail / 网络错误统一转成可读的错误消息
client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const detail = error?.response?.data?.detail;
    let message = typeof detail === 'string' && detail ? detail : '';

    // 下载类接口用 responseType: 'blob'，出错时 detail 藏在 Blob 里，需要解出来
    if (!message && error?.response?.data instanceof Blob) {
      try {
        const parsed = JSON.parse(await error.response.data.text());
        if (typeof parsed?.detail === 'string') message = parsed.detail;
      } catch {
        /* 不是 JSON 时保持默认提示 */
      }
    }

    return Promise.reject(
      new Error(message || error?.message || '请求失败，请检查后端服务是否已启动'),
    );
  },
);

// ---------------- 下载辅助 ----------------
// 与 axios 实例同属「传输层」，凡是拿文件响应的接口都要用，故合并在一个文件。

/** 从 Content-Disposition 里取回中文文件名（后端按 RFC 5987 编码）。 */
export function filenameFrom(disposition: string | undefined, fallback: string): string {
  const match = disposition ? /filename\*=UTF-8''([^;]+)/i.exec(disposition) : null;
  if (match) {
    try {
      return decodeURIComponent(match[1]);
    } catch {
      /* 解码失败则用兜底名 */
    }
  }
  return fallback;
}

/** 把 Blob 存成文件（a[download]，用完即撤掉 URL）。 */
export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
