"""Talk to the local control plane. Secrets stay on the server."""

from __future__ import annotations

import ipaddress
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

OFFLINE_SKIP = "底座控制面未启动，跳过底座模型调用"
BINDINGS_NAME = "platform-bindings.json"


def bindings_path(root: Path) -> Path:
    return Path(root) / "var" / BINDINGS_NAME


def read_bindings(root: Path) -> dict:
    path = bindings_path(root)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_bindings(root: Path, payload: dict) -> None:
    path = bindings_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _platform_root(news_root: Path) -> Path | None:
    for parent in [Path(news_root), *Path(news_root).parents]:
        if (parent / "services" / "control-plane").is_dir() and (parent / "tools").is_dir():
            return parent
    return None


def platform_endpoint(news_root: Path) -> tuple[str, str]:
    env_url = str(os.environ.get("OH_PLATFORM_URL") or "").strip().rstrip("/")
    env_token = str(os.environ.get("OH_PLATFORM_TOKEN") or "").strip()
    if env_url and env_token:
        return env_url, env_token
    base = _platform_root(news_root)
    if base is None:
        return "", ""
    runtime = base / ".oharness" / "runtime.json"
    port = 0
    if runtime.is_file():
        try:
            payload = json.loads(runtime.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        platform = payload.get("platform") if isinstance(payload, dict) else {}
        if isinstance(platform, dict):
            try:
                port = int(platform.get("admin_port") or 0)
            except (TypeError, ValueError):
                port = 0
    token_path = base / ".oharness" / "platform" / "session.token"
    token = ""
    if token_path.is_file():
        token = token_path.read_text(encoding="utf-8").strip()
    if not port or not token:
        return "", ""
    return f"http://127.0.0.1:{port}", token


def _host_bypasses_proxy(url: str) -> bool:
    host = (urlsplit(str(url or "")).hostname or "").strip().lower()
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(address.is_private or address.is_loopback)


def _open_url(request: urllib.request.Request, timeout: float):
    target = getattr(request, "full_url", None) or request.get_full_url()
    if _host_bypasses_proxy(target):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)


def _request(url: str, token: str, method: str = "GET", payload: dict | None = None, timeout: float = 2) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method)
    if token:
        request.add_header("Authorization", "Bearer " + token)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with _open_url(request, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            body = json.loads(raw) if raw else {}
            return int(resp.status), body if isinstance(body, dict) else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace") if exc.fp else ""
        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {"detail": "控制面请求失败"}
        return int(exc.code), body if isinstance(body, dict) else {"detail": "控制面请求失败"}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return 0, {}


def platform_status(news_root: Path) -> dict:
    base, token = platform_endpoint(news_root)
    if not base or not token:
        return {"ok": False, "online": False, "detail": "底座控制面未启动"}
    status, body = _request(base + "/api/v1/health", "", timeout=1.5)
    online = status == 200 and bool(body.get("ok"))
    return {
        "ok": online,
        "online": online,
        "detail": "" if online else "底座控制面未启动",
    }


def list_platform_providers(news_root: Path) -> dict:
    status = platform_status(news_root)
    if not status["online"]:
        return {"ok": False, "online": False, "items": [], "detail": status["detail"]}
    base, token = platform_endpoint(news_root)
    code, body = _request(base + "/api/v1/ai/providers", token, timeout=3)
    if code != 200:
        return {"ok": False, "online": True, "items": [], "detail": "控制面拒绝了模型列表请求"}
    items = []
    for item in body.get("items") or []:
        if not isinstance(item, dict):
            continue
        capability = str(item.get("capability") or "chat").strip().lower() or "chat"
        enabled = True if "enabled" not in item else bool(item.get("enabled"))
        if capability != "chat" or not enabled:
            continue
        items.append(
            {
                "id": item.get("id") or "",
                "name": item.get("name") or item.get("id") or "",
                "models": list(item.get("models") or ([item.get("model")] if item.get("model") else [])),
                "default_model": item.get("default_model") or item.get("model") or "",
                "has_key": bool(item.get("has_key")),
                "key_tail": item.get("key_tail") or "",
                "capability": capability,
                "enabled": enabled,
            }
        )
    return {"ok": True, "online": True, "items": items, "detail": ""}


def platform_targets(news_root: Path) -> list[dict]:
    listed = list_platform_providers(news_root)
    if not listed.get("ok"):
        return []
    base, token = platform_endpoint(news_root)
    rows = []
    for item in listed["items"]:
        if not item.get("has_key"):
            continue
        models = item.get("models") or []
        for model in models:
            rows.append(
                {
                    "id": item["id"],
                    "provider_id": item["id"],
                    "via": "platform",
                    "model": model,
                    "base_url": base,
                    "api_key": token,
                    "enabled": True,
                    "timeout_seconds": 60,
                    "max_tokens": 800,
                    "temperature": 0.2,
                    "retry_limit": 1,
                }
            )
    return rows


def bound_provider_ids(news_root: Path) -> set[str]:
    found = set()
    for item in read_bindings(news_root).values():
        if isinstance(item, dict):
            provider_id = str(item.get("provider_id") or "").strip()
            if provider_id:
                found.add(provider_id)
    return found


def resolve_targets(news_root: Path, local_targets: list[dict]) -> tuple[list[dict], str]:
    bound = bound_provider_ids(news_root)
    status = platform_status(news_root)
    if status.get("online") and bound:
        remote = [row for row in platform_targets(news_root) if row.get("provider_id") in bound]
        if remote:
            return remote + list(local_targets), ""
    if bound and not local_targets:
        return [], OFFLINE_SKIP
    return list(local_targets), ""


def remember_route_note(news_root: Path, note: str) -> None:
    path = Path(news_root) / "var" / "model-route-note.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"note": note}, ensure_ascii=False) + "\n", encoding="utf-8")


def read_route_note(news_root: Path) -> str:
    path = Path(news_root) / "var" / "model-route-note.json"
    if not path.is_file():
        return ""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    return str(payload.get("note") or "") if isinstance(payload, dict) else ""
