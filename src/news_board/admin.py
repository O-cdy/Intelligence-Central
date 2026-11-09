"""Local control page. Bind is loopback only."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import http
from .config import ConfigError, load_config
from .discover import inspect_bytes
from .feeds import parse_rss
from .overlay import (
    SLOTS,
    OverlayError,
    add_feed,
    apply_overlay,
    clean_settings,
    disable_feed,
    effective_prompts,
    feed_rows,
    load_overlay,
    public_settings,
    read_key,
    save_overlay,
    update_feed,
    write_key,
)
from .poll import main as poll_main

HOST = "127.0.0.1"
PORT = 8766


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
        effective = apply_overlay(config, overlay)
        env_key = str(os.environ.get(config.api_key_env, "") or "").strip()
        key_configured = bool(read_key(self.root) or env_key)
        return {
            "ok": True,
            "feeds": feed_rows(config, overlay),
            "settings": public_settings(effective, overlay, key_configured),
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

    def save_feed(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        feeds = add_feed(
            feed_rows(config, overlay),
            name=payload.get("name", ""),
            url=payload.get("url", ""),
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
        )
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

    def save_settings(self, payload: dict) -> dict:
        settings = clean_settings(payload)
        api_key = payload.get("api_key")
        overlay = load_overlay(self.root)
        overlay["settings"] = settings
        save_overlay(self.root, overlay)
        if isinstance(api_key, str) and api_key != "":
            write_key(self.root, api_key)
        return {"ok": True}

    def reveal_key(self) -> dict:
        config = self._config()
        env_key = str(os.environ.get(config.api_key_env, "") or "").strip()
        if env_key:
            return {"ok": True, "api_key": env_key, "source": "env"}
        saved = read_key(self.root)
        if not saved:
            raise OverlayError("密钥未配置")
        return {"ok": True, "api_key": saved, "source": "file"}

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
                "/api/settings": lambda: app.save_settings(payload),
                "/api/key/reveal": lambda: app.reveal_key(),
                "/api/prompts": lambda: app.save_prompts(payload),
                "/api/poll": lambda: app.run_poll(),
            }
            action = routes.get(path)
            if action is None:
                self._json({"ok": False, "error": "找不到页面"}, 404)
                return
            try:
                self._json(action())
            except (OverlayError, ConfigError, ValueError, http.HttpFailure) as exc:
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
