"""Cloudflare Workers KV 读写封装（REST API）。

背景：混凝土试块到期提醒网站部署在 Worker 上、数据绑在 KV 里，本程序需要
① 把混凝土（浇筑）信息推送上去；② 浏览 / 修改 / 删除 KV 里的脏数据。

- 配置存在 `data/kv_config.json`（与数据库同目录，随软件一起走，不进仓库）。
- KV 的「值」是原始字节，这里统一按 UTF-8 文本处理；非文本内容返回 base64 标记。
- KV 是最终一致的边缘存储：写入后全球传播最长 60 秒，同一 key 每秒只能写 1 次。
"""
import base64
import json
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

import httpx

from .database import APP_DIR

CONFIG_PATH = APP_DIR / "data" / "kv_config.json"
API_ROOT = "https://api.cloudflare.com/client/v4"
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class KVError(RuntimeError):
    """KV 调用失败（配置缺失 / 网络 / Cloudflare 业务错误）。"""


# ---------------- 配置 ----------------
def load_config() -> dict[str, str]:
    if not CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_config(account_id: str, namespace_id: str, api_token: str) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "account_id": account_id.strip(),
        "namespace_id": namespace_id.strip(),
        "api_token": api_token.strip(),
    }
    CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def mask_token(token: Optional[str]) -> str:
    """只回显尾部 4 位，避免把完整 Token 送到前端。"""
    if not token:
        return ""
    return f"****{token[-4:]}" if len(token) > 8 else "****"


def _require_config() -> dict[str, str]:
    cfg = load_config()
    missing = [k for k in ("account_id", "namespace_id", "api_token") if not cfg.get(k)]
    if missing:
        raise KVError("尚未配置 Cloudflare KV（缺少 " + "、".join(missing) + "）")
    return cfg


def _namespace_url(cfg: dict[str, str]) -> str:
    return f"{API_ROOT}/accounts/{cfg['account_id']}/storage/kv/namespaces/{cfg['namespace_id']}"


def _request(
    method: str, url: str, extra_headers: Optional[dict[str, str]] = None, **kwargs
) -> httpx.Response:
    cfg = _require_config()
    headers = {"Authorization": f"Bearer {cfg['api_token']}"}
    if extra_headers:
        headers.update(extra_headers)
    try:
        resp = httpx.request(method, url, headers=headers, timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as exc:
        raise KVError(f"连接 Cloudflare 失败：{exc}") from exc

    if resp.status_code in (401, 403):
        raise KVError("Cloudflare 拒绝访问：API Token 无效，或缺少 Workers KV Storage 权限")
    if resp.status_code == 429:
        raise KVError("Cloudflare 限流：请求过于频繁，请稍后再试")
    return resp


def _json_result(resp: httpx.Response) -> Any:
    if resp.status_code >= 400:
        message = ""
        try:
            errors = resp.json().get("errors") or []
            message = "; ".join(str(e.get("message", e)) for e in errors)
        except ValueError:
            message = resp.text[:200]
        raise KVError(f"Cloudflare 返回 {resp.status_code}：{message or '未知错误'}")
    body = resp.json()
    if not body.get("success", False):
        errors = body.get("errors") or []
        message = "; ".join(str(e.get("message", e)) for e in errors) or "未知错误"
        raise KVError(f"Cloudflare 返回错误：{message}")
    return body.get("result")


# ---------------- 读写 ----------------
def list_keys(prefix: str = "", limit: int = 100, cursor: Optional[str] = None) -> dict[str, Any]:
    """列 key（不含 value）。返回 {keys: [{name, expiration, metadata}], cursor}。"""
    cfg = _require_config()
    params: dict[str, Any] = {"limit": max(1, min(limit, 1000))}
    if prefix:
        params["prefix"] = prefix
    if cursor:
        params["cursor"] = cursor
    resp = _request("GET", f"{_namespace_url(cfg)}/keys", params=params)
    result = _json_result(resp) or []
    # cursor 在 result_info 里
    cursor_next = ""
    if resp.status_code == 200:
        try:
            cursor_next = (resp.json().get("result_info") or {}).get("cursor") or ""
        except ValueError:
            cursor_next = ""
    return {"keys": result, "cursor": cursor_next}


def get_value(key: str) -> Optional[dict[str, str]]:
    """读一个 key 的值。不存在返回 None；非 UTF-8 内容用 base64 返回。"""
    cfg = _require_config()
    resp = _request("GET", f"{_namespace_url(cfg)}/values/{quote(key, safe='')}")
    if resp.status_code == 404:
        return None
    if resp.status_code >= 400:
        _json_result(resp)  # 抛出友好错误
    raw = resp.content
    try:
        return {"text": raw.decode("utf-8"), "encoding": "utf-8"}
    except UnicodeDecodeError:
        return {"text": base64.b64encode(raw).decode("ascii"), "encoding": "base64"}


def put_value(key: str, value: str) -> None:
    cfg = _require_config()
    resp = _request(
        "PUT",
        f"{_namespace_url(cfg)}/values/{quote(key, safe='')}",
        extra_headers={"Content-Type": "text/plain; charset=utf-8"},
        content=value.encode("utf-8"),
    )
    if resp.status_code >= 400:
        _json_result(resp)


def delete_value(key: str) -> bool:
    """删除一个 key。已不存在时返回 False（幂等）。"""
    cfg = _require_config()
    resp = _request("DELETE", f"{_namespace_url(cfg)}/values/{quote(key, safe='')}")
    if resp.status_code == 404:
        return False
    if resp.status_code >= 400:
        _json_result(resp)
    return True


def bulk_delete(keys: list[str]) -> None:
    """批量删除（Cloudflare 单次上限 10000 个 key，计为 1 次操作）。"""
    if not keys:
        return
    cfg = _require_config()
    resp = _request("DELETE", f"{_namespace_url(cfg)}/bulk", json=keys[:10000])
    _json_result(resp)


def test_connection() -> dict[str, Any]:
    """试连：列 1 个 key，确认 Token / 账号 / namespace 三者匹配。

    注意：Cloudflare 的 /keys 接口要求 limit >= 10，传 1 会报
    「limit argument must be at least 10」。
    """
    cfg = _require_config()
    resp = _request("GET", f"{_namespace_url(cfg)}/keys", params={"limit": 10})
    keys = _json_result(resp) or []
    return {"ok": True, "sample_keys": [k.get("name") for k in keys][:1]}


def get_values_many(keys: list[str], max_workers: int = 8) -> dict[str, Optional[str]]:
    """并发批量读值（KV 没有批量读接口，只能并发；单次最多 8 个并发）。"""
    from concurrent.futures import ThreadPoolExecutor

    def fetch(name: str) -> tuple[str, Optional[str]]:
        try:
            result = get_value(name)
        except KVError:
            return name, None
        if result and result.get("encoding") == "utf-8":
            return name, result["text"]
        return name, None

    if not keys:
        return {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return dict(pool.map(fetch, keys))
