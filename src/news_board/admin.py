"""Local control page. Bind is loopback only."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import http
from .config import ConfigError, load_config
from .discover import inspect_bytes
from .feeds import parse_rss
from .overlay import (
    SLOTS,
    OverlayError,
    add_endpoint,
    add_feed,
    clean_base_url,
    delete_endpoint,
    delete_feed,
    disable_feed,
    effective_prompts,
    endpoint_rows,
    feed_rows,
    limits_from_payload,
    load_overlay,
    move_endpoint,
    public_endpoints,
    public_limits,
    read_model_keys,
    save_overlay,
    set_endpoint_enabled,
    update_endpoint,
    update_feed,
    write_model_key,
)
from .poll import main as poll_main
from .sources import UnknownSource, get_source, source_types

HOST = "127.0.0.1"
PORT = 8766


def model_ids_from_body(body: bytes) -> list[str]:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OverlayError("没有读到模型列表") from exc
    rows = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise OverlayError("没有读到模型列表")
    models: list[str] = []
    for row in rows:
        if isinstance(row, str):
            text = row.strip()
        elif isinstance(row, dict):
            text = str(row.get("id") or "").strip()
        else:
            text = ""
        if text and text not in models:
            models.append(text)
    if not models:
        raise OverlayError("没有读到模型列表")
    return models


class AdminApp:
    def __init__(self, root: Path, client=None) -> None:
        self.root = root
        self.client = client or self._live_client()
        self.page = (root / "templates" / "admin.html").read_text(encoding="utf-8")

    def _live_client(self):
        config = load_config(self.root / "config.yaml")

        def send(method, url, *, timeout, headers, data=None):
            return http.exchange(
                method,
                url,
                timeout=timeout,
                headers=headers,
                proxy=config.proxy,
                data=data,
            )

        return send

    def _config(self):
        return load_config(self.root / "config.yaml")

    def state(self) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        rows = endpoint_rows(config, overlay)
        return {
            "ok": True,
            "feeds": feed_rows(config, overlay),
            "source_types": source_types(),
            "models": public_endpoints(rows, read_model_keys(self.root)),
            "defaults": public_limits(config, overlay),
            "prompts": effective_prompts(self.root, overlay),
        }

    def discover(self, url: str) -> dict:
        status, body = self._get(url)
        if status != 200:
            raise OverlayError(f"HTTP {status}")
        found = inspect_bytes(body, url)
        return {"ok": True, **found}

    def preview(self, url: str) -> dict:
        status, body = self._get(url)
        if status != 200:
            raise OverlayError(f"HTTP {status}")
        if inspect_bytes(body, url)["kind"] != "feed":
            raise OverlayError("这不是订阅源")
        items = parse_rss(body, url)
        return {"ok": True, "titles": [item["title"] for item in items[:5]]}

    def _kind(self, payload: dict) -> str:
        kind = str(payload.get("kind") or "rss").strip() or "rss"
        get_source(kind)
        return kind

    def probe_feed(self, payload: dict) -> dict:
        source = get_source(self._kind(payload))
        url = str(payload.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            raise OverlayError("订阅地址需要以 http:// 或 https:// 开头")
        try:
            status, body = self._get(url)
        except http.HttpFailure as exc:
            return {
                "ok": True,
                "kind": source.kind,
                "connected": False,
                "accepted": False,
                "message": f"连接失败：{exc}",
                "titles": [],
                "candidates": [],
                "suggested_name": "",
            }
        return {"ok": True, "kind": source.kind, **source.describe(status, body, url)}

    def save_feed(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        feeds = add_feed(
            feed_rows(config, overlay),
            name=payload.get("name", ""),
            url=payload.get("url", ""),
            kind=self._kind(payload),
        )
        overlay["feeds"] = feeds
        save_overlay(self.root, overlay)
        return {"ok": True}

    def save_feed_edit(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        feeds = update_feed(
            feed_rows(config, overlay),
            feed_id=str(payload.get("id") or ""),
            name=payload.get("name", ""),
            url=payload.get("url", ""),
            enabled=bool(payload.get("enabled")),
            kind=self._kind(payload),
        )
        overlay["feeds"] = feeds
        save_overlay(self.root, overlay)
        return {"ok": True}

    def remove_feed(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        feeds = delete_feed(feed_rows(config, overlay), str(payload.get("id") or ""))
        overlay["feeds"] = feeds
        save_overlay(self.root, overlay)
        return {"ok": True}

    def stop_feed(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        feeds = disable_feed(feed_rows(config, overlay), str(payload.get("id") or ""))
        overlay["feeds"] = feeds
        save_overlay(self.root, overlay)
        return {"ok": True}

    def _materialize(self, config, overlay) -> list[dict]:
        rows = endpoint_rows(config, overlay)
        overlay["endpoints"] = rows
        return rows

    def save_model(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        rows = add_endpoint(
            self._materialize(config, overlay),
            name=str(payload.get("name") or ""),
            base_url=str(payload.get("base_url") or ""),
            models=payload.get("models"),
            limits=limits_from_payload(payload, public_limits(config, overlay)),
        )
        overlay["endpoints"] = rows
        save_overlay(self.root, overlay)
        api_key = payload.get("api_key")
        if isinstance(api_key, str) and api_key.strip():
            write_model_key(self.root, rows[-1]["id"], api_key)
        return {"ok": True}

    def save_model_edit(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        endpoint_id = str(payload.get("id") or "")
        rows = update_endpoint(
            self._materialize(config, overlay),
            endpoint_id=endpoint_id,
            name=str(payload.get("name") or ""),
            base_url=str(payload.get("base_url") or ""),
            models=payload.get("models"),
            enabled=bool(payload.get("enabled")),
            limits=limits_from_payload(payload, public_limits(config, overlay)),
        )
        overlay["endpoints"] = rows
        save_overlay(self.root, overlay)
        api_key = payload.get("api_key")
        if isinstance(api_key, str) and api_key != "":
            write_model_key(self.root, endpoint_id, api_key)
        return {"ok": True}

    def stop_model(self, payload: dict) -> dict:
        return self._set_model_enabled(payload, False)

    def enable_model(self, payload: dict) -> dict:
        return self._set_model_enabled(payload, True)

    def _set_model_enabled(self, payload: dict, enabled: bool) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        rows = set_endpoint_enabled(
            self._materialize(config, overlay),
            str(payload.get("id") or ""),
            enabled,
        )
        overlay["endpoints"] = rows
        save_overlay(self.root, overlay)
        return {"ok": True}

    def remove_model(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        endpoint_id = str(payload.get("id") or "")
        rows = delete_endpoint(self._materialize(config, overlay), endpoint_id)
        overlay["endpoints"] = rows
        save_overlay(self.root, overlay)
        write_model_key(self.root, endpoint_id, "")
        return {"ok": True}

    def move_model(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        rows = move_endpoint(
            self._materialize(config, overlay),
            str(payload.get("id") or ""),
            str(payload.get("direction") or ""),
        )
        overlay["endpoints"] = rows
        save_overlay(self.root, overlay)
        return {"ok": True}

    def list_models(self, payload: dict) -> dict:
        base = clean_base_url(str(payload.get("base_url") or ""))
        api_key = payload.get("api_key")
        typed = api_key.strip() if isinstance(api_key, str) else ""
        if not typed:
            typed = read_model_keys(self.root).get(str(payload.get("id") or ""), "")
        if not typed:
            raise OverlayError("先填写密钥")
        config = self._config()
        status, body = self.client(
            "GET",
            base + "/models",
            timeout=config.timeout_seconds,
            headers={"Authorization": f"Bearer {typed}", "Accept": "application/json"},
        )
        if status != 200:
            raise OverlayError(f"HTTP {status}")
        return {"ok": True, "models": model_ids_from_body(body)}

    def reveal_model(self, payload: dict) -> dict:
        endpoint_id = str(payload.get("id") or "")
        own = read_model_keys(self.root).get(endpoint_id, "")
        if not own:
            raise OverlayError("密钥未配置")
        return {"ok": True, "api_key": own}

    def save_prompts(self, payload: dict) -> dict:
        prompts = {}
        for slot in SLOTS:
            text = payload.get(slot)
            if not isinstance(text, str) or not text.strip():
                raise OverlayError(f"{slot} 不能为空")
            prompts[slot] = text
        overlay = load_overlay(self.root)
        overlay["prompts"] = prompts
        save_overlay(self.root, overlay)
        return {"ok": True}

    def run_poll(self) -> dict:
        code = poll_main(["poll"], cwd=self.root)
        if code != 0:
            raise OverlayError(f"抓取退出码 {code}")
        return {"ok": True, "message": "抓取完成，看板已更新"}

    def _get(self, url: str) -> tuple[int, bytes]:
        config = self._config()
        return self.client(
            "GET",
            url,
            timeout=config.timeout_seconds,
            headers={"User-Agent": config.user_agent},
        )


def make_handler(app: AdminApp):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/":
                body = app.page.encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8")
                return
            if path == "/api/state":
                self._json(app.state())
                return
            self._json({"ok": False, "error": "找不到页面"}, 404)

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json({"ok": False, "error": "请求不是 JSON"}, 400)
                return
            routes = {
                "/api/discover": lambda: app.discover(str(payload.get("url") or "")),
                "/api/preview": lambda: app.preview(str(payload.get("url") or "")),
                "/api/feeds": lambda: app.save_feed(payload),
                "/api/feeds/update": lambda: app.save_feed_edit(payload),
                "/api/feeds/disable": lambda: app.stop_feed(payload),
                "/api/feeds/delete": lambda: app.remove_feed(payload),
                "/api/feeds/probe": lambda: app.probe_feed(payload),
                "/api/models": lambda: app.save_model(payload),
                "/api/models/update": lambda: app.save_model_edit(payload),
                "/api/models/disable": lambda: app.stop_model(payload),
                "/api/models/enable": lambda: app.enable_model(payload),
                "/api/models/delete": lambda: app.remove_model(payload),
                "/api/models/move": lambda: app.move_model(payload),
                "/api/models/reveal": lambda: app.reveal_model(payload),
                "/api/models/list": lambda: app.list_models(payload),
                "/api/prompts": lambda: app.save_prompts(payload),
                "/api/poll": lambda: app.run_poll(),
            }
            action = routes.get(path)
            if action is None:
                self._json({"ok": False, "error": "找不到页面"}, 404)
                return
            try:
                self._json(action())
            except (OverlayError, ConfigError, ValueError, http.HttpFailure, UnknownSource) as exc:
                self._json({"ok": False, "error": str(exc)}, 400)

        def log_message(self, fmt: str, *args) -> None:
            print(f"{self.address_string()} {fmt % args}")

        def _json(self, payload: dict, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main(argv: list[str] | None = None, cwd: Path | None = None) -> int:
    del argv
    root = Path.cwd() if cwd is None else Path(cwd)
    try:
        load_config(root / "config.yaml")
        app = AdminApp(root)
    except (ConfigError, OSError) as exc:
        print(exc)
        return 2
    try:
        server = ThreadingHTTPServer((HOST, PORT), make_handler(app))
    except OSError as exc:
        print(f"控制台没有启动：{exc}")
        return 2
    print(f"控制台已启动：http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("控制台已停止")
    finally:
        server.server_close()
    return 0
