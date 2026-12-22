"""Local control page. Bind is loopback only."""

from __future__ import annotations

import json
import os
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

from . import http
from .config import ConfigError, load_config
from .discover import inspect_bytes
from .feeds import parse_rss
from .jobs import job_types
from .launch import apply_login_launch, launch_at_login
from .overlay import (
    OverlayError,
    add_endpoint,
    add_feed,
    add_task,
    apply_overlay,
    clean_base_url,
    delete_endpoint,
    delete_feed,
    delete_task,
    disable_feed,
    disable_task,
    endpoint_rows,
    endpoint_targets,
    factory_prompts,
    feed_rows,
    limits_from_payload,
    load_overlay,
    move_endpoint,
    public_endpoints,
    public_limits,
    read_model_keys,
    save_overlay,
    set_endpoint_enabled,
    task_rows,
    update_endpoint,
    update_feed,
    update_task,
    write_model_key,
)
from .poll import LockHeld, acquire_lock, execute, release_lock, utc_now
from .runner import Runner
from .schedule import slot_for
from .serve import browser_probe
from .sources import UnknownSource, get_source, source_types
from .store import (
    connect,
    create_goal,
    delete_goal,
    delete_indicator,
    init_db,
    latest_fire_statuses,
    list_goals,
    list_indicators,
    list_recent_runs,
    retire_indicator,
    save_indicator,
    set_goal_enabled,
    update_goal,
)
from .tick import tick

HOST = "127.0.0.1"
PORT = 8766
TICK_INTERVAL_SECONDS = 30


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


def due_slot(schedule, timezone: str, now: datetime | None = None) -> str:
    """Today's slot if the clock has reached it. Blank when it is still early."""
    if not isinstance(schedule, dict) or not schedule.get("freq"):
        return ""
    moment = now or datetime.now(ZoneInfo(timezone))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(timezone))
    else:
        moment = moment.astimezone(ZoneInfo(timezone))
    try:
        return slot_for(schedule, moment) or ""
    except (KeyError, TypeError, ValueError):
        return ""


def _latest_fire_slots(conn, task_ids: list[str]) -> dict[str, str]:
    if not task_ids:
        return {}
    marks = ",".join("?" for _ in task_ids)
    rows = conn.execute(
        f"""
        SELECT task_id, slot
        FROM task_fires
        WHERE task_id IN ({marks})
        ORDER BY started_at DESC, slot DESC
        """,
        tuple(task_ids),
    ).fetchall()
    found: dict[str, str] = {}
    for row in rows:
        found.setdefault(str(row["task_id"]), str(row["slot"]))
    return found


def _next_text(schedule) -> str:
    if not isinstance(schedule, dict):
        return ""
    freq = schedule.get("freq")
    if freq == "daily":
        return f"每天 {schedule.get('time', '')}"
    if freq == "weekdays":
        return f"每个工作日 {schedule.get('time', '')}"
    if freq == "hourly":
        return f"每小时第 {schedule.get('minute')} 分钟"
    return ""


def _mapping(payload: dict, key: str) -> dict:
    value = payload.get(key)
    return value if isinstance(value, dict) else {}


class AdminApp:
    def __init__(
        self,
        root: Path,
        client=None,
        runner=None,
        startup_dir: Path | None = None,
    ) -> None:
        self.root = root
        self.client = client or self._live_client()
        self.page = self._read_page()
        self.runner = runner or Runner(self._worker)
        self.startup_dir = startup_dir
        config = load_config(root / "config.yaml")
        conn = connect(config.database)
        try:
            init_db(conn)
        finally:
            conn.close()

    def _worker(self, kind: str, task_id: str = "") -> None:
        if kind == "tick":
            config = load_config(self.root / "config.yaml")
            tick(
                self.root,
                utc_now(),
                client=_http_client(config),
                environ=dict(os.environ),
                progress=self.runner.report,
                should_stop=self.runner.stopping,
            )
            return
        if kind == "poll":
            _run_manual(
                self.root,
                task_id,
                progress=self.runner.report,
                should_stop=self.runner.stopping,
            )
            return
        raise OverlayError(f"还没有这个任务类型：{kind}")

    def _live_client(self):
        config = load_config(self.root / "config.yaml")

        def send(method, url, *, timeout, headers, data=None, landed=None):
            return http.exchange(
                method,
                url,
                timeout=timeout,
                headers=headers,
                proxy=config.proxy,
                data=data,
                max_bytes=config.max_response_bytes,
                landed=landed,
            )

        return send

    def _read_page(self) -> str:
        return (self.root / "templates" / "admin.html").read_text(encoding="utf-8")

    def _config(self):
        return load_config(self.root / "config.yaml")

    def state(self) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        rows = endpoint_rows(config, overlay)
        plans = task_rows(config, overlay)
        statuses, slots, runs, goals, indicators = self._board_snapshot(
            config, [row["id"] for row in plans]
        )
        return {
            "ok": True,
            "feeds": feed_rows(config, overlay),
            "source_types": source_types(),
            "models": public_endpoints(rows, read_model_keys(self.root)),
            "defaults": public_limits(config, overlay),
            "factory_prompts": factory_prompts(self.root),
            "tasks": [
                {
                    **row,
                    "next_text": _next_text(row.get("schedule")),
                    "last_status": statuses.get(row["id"], ""),
                    "fire_slot": slots.get(row["id"], ""),
                    "due_slot": due_slot(row.get("schedule"), config.timezone),
                }
                for row in plans
            ],
            "job_types": job_types(),
            "launch_at_login": launch_at_login(overlay),
            "login_launch_supported": _startup_dir() is not None,
            "poll_status": self.runner.snapshot(),
            "runs": runs,
            "goals": goals,
            "indicators": indicators,
            "platform": self.platform_status(),
            "model_route_note": self.model_route_note(),
        }

    def platform_status(self) -> dict:
        from .platform_link import platform_status

        return platform_status(self.root)

    def platform_providers(self) -> dict:
        from .platform_link import list_platform_providers

        return list_platform_providers(self.root)

    def model_route_note(self) -> str:
        from .platform_link import read_route_note

        return read_route_note(self.root)

    def _board_snapshot(self, config, task_ids: list[str]):
        conn = connect(config.database)
        try:
            return (
                latest_fire_statuses(conn, task_ids),
                _latest_fire_slots(conn, task_ids),
                list_recent_runs(conn, limit=8),
                list_goals(conn),
                list_indicators(conn),
            )
        finally:
            conn.close()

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
        del payload
        raise OverlayError("密钥不再回显")

    def _guard_all_feeds(self, payload: dict, *, enabled: bool, feed_ids: list) -> None:
        if str(payload.get("id") or "") == "pv" and enabled and not feed_ids:
            raise OverlayError("光储的源名单为空，不能启用。空名单会让每一轮抓全部启用源。")
        if not enabled or feed_ids or payload.get("confirm_all_feeds"):
            return
        config = apply_overlay(self._config(), load_overlay(self.root))
        count = sum(1 for feed in config.feeds if feed.enabled)
        raise OverlayError(
            f"源名单为空，启用后每一轮会抓全部 {count} 个启用源，"
            "打开模型的任务还会消耗额度。请二次确认后再保存。"
        )

    def _goals_conn(self):
        config = load_config(self.root / "config.yaml")
        overlay = load_overlay(self.root)
        config = apply_overlay(config, overlay)
        return connect(config.database)

    def _save_binding(self, payload: dict) -> None:
        from .platform_link import read_bindings, write_bindings

        goal_id = str(payload.get("id") or "")
        if not goal_id or "provider_id" not in payload:
            return
        rows = read_bindings(self.root)
        provider_id = str(payload.get("provider_id") or "").strip()
        if provider_id:
            rows[goal_id] = {"provider_id": provider_id, "model": str(payload.get("score_model") or payload.get("model") or "")}
        else:
            rows.pop(goal_id, None)
        write_bindings(self.root, rows)

    def save_goal(self, payload: dict) -> dict:
        self._guard_all_feeds(
            payload,
            enabled=bool(payload.get("enabled", True)),
            feed_ids=list(payload.get("feed_ids") or []),
        )
        conn = self._goals_conn()
        try:
            goal_id = create_goal(conn, payload)
        finally:
            conn.close()
        bound = dict(payload)
        bound["id"] = goal_id
        self._save_binding(bound)
        return {"ok": True}

    def save_goal_edit(self, payload: dict) -> dict:
        self._guard_all_feeds(
            payload,
            enabled=bool(payload.get("enabled", True)),
            feed_ids=list(payload.get("feed_ids") or []),
        )
        conn = self._goals_conn()
        try:
            update_goal(conn, payload)
        finally:
            conn.close()
        self._save_binding(payload)
        return {"ok": True}

    def stop_goal(self, payload: dict) -> dict:
        conn = self._goals_conn()
        try:
            set_goal_enabled(conn, str(payload.get("id") or ""), False)
        finally:
            conn.close()
        return {"ok": True}

    def enable_goal(self, payload: dict) -> dict:
        conn = self._goals_conn()
        try:
            goal_id = str(payload.get("id") or "")
            row = next((goal for goal in list_goals(conn) if goal["id"] == goal_id), None)
            if row is not None:
                self._guard_all_feeds(payload, enabled=True, feed_ids=row["feed_ids"])
            set_goal_enabled(conn, goal_id, True)
        finally:
            conn.close()
        return {"ok": True}

    def remove_goal(self, payload: dict) -> dict:
        conn = self._goals_conn()
        try:
            delete_goal(conn, str(payload.get("id") or ""))
        finally:
            conn.close()
        return {"ok": True}

    def save_indicator_row(self, payload: dict) -> dict:
        conn = self._goals_conn()
        try:
            save_indicator(conn, payload)
        finally:
            conn.close()
        return {"ok": True}

    def retire_indicator_row(self, payload: dict) -> dict:
        conn = self._goals_conn()
        try:
            retire_indicator(conn, str(payload.get("id") or ""))
        finally:
            conn.close()
        return {"ok": True}

    def remove_indicator(self, payload: dict) -> dict:
        conn = self._goals_conn()
        try:
            delete_indicator(conn, str(payload.get("id") or ""))
        finally:
            conn.close()
        return {"ok": True}

    def run_poll(self) -> dict:
        self.runner.start("poll")
        return {"ok": True, "message": "已开始抓取"}

    def stop_poll(self) -> dict:
        self.runner.request_stop()
        return {"ok": True, "message": "这一条结束后暂停"}

    def save_task(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        overlay["tasks"] = add_task(
            task_rows(config, overlay),
            name=payload.get("name", ""),
            schedule=_mapping(payload, "schedule"),
            scope=_mapping(payload, "scope"),
            kind=payload.get("kind") or "poll",
        )
        save_overlay(self.root, overlay)
        return {"ok": True}

    def save_task_edit(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        enabled = True if "enabled" not in payload else bool(payload.get("enabled"))
        overlay["tasks"] = update_task(
            task_rows(config, overlay),
            task_id=str(payload.get("id") or ""),
            name=payload.get("name", ""),
            schedule=_mapping(payload, "schedule"),
            scope=_mapping(payload, "scope"),
            kind=payload.get("kind") or "poll",
            enabled=enabled,
        )
        save_overlay(self.root, overlay)
        return {"ok": True}

    def stop_task(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        overlay["tasks"] = disable_task(
            task_rows(config, overlay),
            str(payload.get("id") or ""),
        )
        save_overlay(self.root, overlay)
        return {"ok": True}

    def remove_task(self, payload: dict) -> dict:
        config = self._config()
        overlay = load_overlay(self.root)
        overlay["tasks"] = delete_task(
            task_rows(config, overlay),
            str(payload.get("id") or ""),
        )
        save_overlay(self.root, overlay)
        return {"ok": True}

    def run_task(self, payload: dict) -> dict:
        self.runner.start("poll", str(payload.get("id") or ""))
        return {"ok": True, "message": "已开始抓取"}

    def set_launch(self, enabled: bool) -> dict:
        overlay = load_overlay(self.root)
        settings = dict(overlay.get("settings") or {})
        settings["launch_at_login"] = bool(enabled)
        overlay["settings"] = settings
        save_overlay(self.root, overlay)
        startup = self.startup_dir if self.startup_dir is not None else _startup_dir()
        if startup is not None:
            apply_login_launch(self.root, bool(enabled), startup)
        return {"ok": True}

    def _get(self, url: str) -> tuple[int, bytes]:
        config = self._config()
        return self.client(
            "GET",
            url,
            timeout=config.timeout_seconds,
            headers={"User-Agent": config.user_agent},
        )


def request_allowed(host: str, origin: str, port: int) -> bool:
    names = (f"127.0.0.1:{port}", f"localhost:{port}")
    if host.strip().lower() not in names:
        return False
    if not origin:
        return True
    return origin.strip().lower() in {f"http://{name}" for name in names}


_STATIC_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _static_file(root: Path, path: str) -> tuple[bytes, str] | None:
    prefixes = ("/web/admin/", "/vendor/oh/", "/vendor/oh-admin-kit/")
    if not path.startswith(prefixes):
        return None
    relative = path.lstrip("/").replace("\\", "/")
    if ".." in relative.split("/"):
        return None
    target = (root / relative).resolve()
    allowed = [(root / "web" / "admin").resolve(), (root / "vendor" / "oh").resolve(), (root / "vendor" / "oh-admin-kit").resolve()]
    if not any(target == folder or folder in target.parents for folder in allowed):
        return None
    if not target.is_file():
        return None
    content_type = _STATIC_TYPES.get(target.suffix.lower())
    if not content_type:
        return None
    return target.read_bytes(), content_type


def make_handler(app: AdminApp, port: int = PORT):
    class Handler(BaseHTTPRequestHandler):
        def _guard(self) -> bool:
            if request_allowed(self.headers.get("Host", ""), self.headers.get("Origin", ""), port):
                return True
            self._json({"ok": False, "error": "只接受本机控制台页面的请求"}, 403)
            return False

        def do_GET(self) -> None:
            if not self._guard():
                return
            path = self.path.split("?", 1)[0]
            if path == "/":
                body = app._read_page().encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8")
                return
            if path == "/api/state":
                self._json(app.state())
                return
            if path == "/api/changelog":
                from .changelog import load_changelog

                self._json({"ok": True, "entries": load_changelog(app.root)})
                return
            if path == "/api/platform/status":
                self._json(app.platform_status())
                return
            if path == "/api/platform/providers":
                self._json(app.platform_providers())
                return
            static = _static_file(app.root, path)
            if static is not None:
                body, content_type = static
                self._send(200, body, content_type)
                return
            self._json({"ok": False, "error": "找不到页面"}, 404)

        def do_POST(self) -> None:
            if not self._guard():
                return
            path = self.path.split("?", 1)[0]
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._json({"ok": False, "error": "请求不是 JSON"}, 400)
                return
            if path == "/api/models/reveal":
                self._json({"ok": False, "error": "密钥不再回显"}, 410)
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
                "/api/models/list": lambda: app.list_models(payload),
                "/api/tasks": lambda: app.save_task(payload),
                "/api/tasks/update": lambda: app.save_task_edit(payload),
                "/api/tasks/disable": lambda: app.stop_task(payload),
                "/api/tasks/delete": lambda: app.remove_task(payload),
                "/api/tasks/run": lambda: app.run_task(payload),
                "/api/goals": lambda: app.save_goal(payload),
                "/api/goals/update": lambda: app.save_goal_edit(payload),
                "/api/goals/disable": lambda: app.stop_goal(payload),
                "/api/goals/enable": lambda: app.enable_goal(payload),
                "/api/goals/delete": lambda: app.remove_goal(payload),
                "/api/indicators": lambda: app.save_indicator_row(payload),
                "/api/indicators/retire": lambda: app.retire_indicator_row(payload),
                "/api/indicators/delete": lambda: app.remove_indicator(payload),
                "/api/launch": lambda: app.set_launch(bool(payload.get("enabled"))),
                "/api/poll": lambda: app.run_poll(),
                "/api/poll/stop": lambda: app.stop_poll(),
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
            if browser_probe(self.path):
                return
            print(f"{self.address_string()} {fmt % args}")

        def _json(self, payload: dict, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def schedule_loop(
    runner: Runner,
    stop: threading.Event,
    interval: float = TICK_INTERVAL_SECONDS,
) -> None:
    """Tick on this thread, then wait. A busy runner or a failed tick stays in the loop."""
    while not stop.is_set():
        try:
            runner.start("tick", wait=True)
        except OverlayError as exc:
            if str(exc) != "上一次还在跑":
                print(f"定时轮询没有跑成：{exc}")
        except Exception as exc:
            print(f"定时轮询没有跑成：{exc}")
        if stop.wait(interval):
            return


def _startup_dir() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def _enable_login_launch(root: Path) -> None:
    try:
        overlay = load_overlay(root)
        if not launch_at_login(overlay):
            return
        startup = _startup_dir()
        if startup is None:
            return
        apply_login_launch(root, True, startup)
    except (OSError, OverlayError, ValueError) as exc:
        print(exc)


def _http_client(config):
    def send(method, url, *, timeout, headers, data=None, landed=None):
        return http.exchange(
            method,
            url,
            timeout=timeout,
            headers=headers,
            proxy=config.proxy,
            data=data,
            max_bytes=config.max_response_bytes,
            landed=landed,
        )

    return send


def _run_manual(root: Path, task_id: str, *, progress=None, should_stop=None) -> None:
    config = load_config(root / "config.yaml")
    overlay = load_overlay(root)
    config = apply_overlay(config, overlay)
    only = _manual_scope(config, overlay, task_id)
    try:
        fd = acquire_lock(config.lock)
    except LockHeld as exc:
        raise OverlayError("上一次还在跑") from exc
    try:
        targets, note = _manual_targets(root, config, overlay)
        execute(
            config,
            client=_http_client(config),
            environ=dict(os.environ),
            now=utc_now(),
            targets=targets,
            only_feed_ids=only,
            task_id=task_id,
            trigger="manual",
            progress=progress,
            should_stop=should_stop,
            route_note=note,
        )
    finally:
        release_lock(fd, config.lock)


def _manual_targets(root: Path, config, overlay) -> tuple[list[dict], str]:
    from .platform_link import remember_route_note, resolve_targets

    targets, note = resolve_targets(root, endpoint_targets(config, overlay, read_model_keys(root)))
    remember_route_note(root, note)
    if note:
        print(note)
    return targets, note


def _manual_scope(config, overlay, task_id: str) -> set[str] | None:
    if not task_id:
        return None
    plan = next((row for row in task_rows(config, overlay) if row["id"] == task_id), None)
    if plan is None:
        raise OverlayError("找不到这个任务")
    del plan
    return None


def _stop_for_exit(runner) -> None:
    try:
        runner.request_stop()
    except OverlayError:
        pass


def main(argv: list[str] | None = None, cwd: Path | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="News admin console")
    parser.add_argument("--port", type=int, default=PORT)
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "admin":
        raw = raw[1:]
    args = parser.parse_args(raw)
    port = int(args.port)
    root = Path.cwd() if cwd is None else Path(cwd)
    try:
        load_config(root / "config.yaml")
        app = AdminApp(root)
    except (ConfigError, OSError) as exc:
        print(exc)
        return 2
    try:
        server = ThreadingHTTPServer((HOST, port), make_handler(app, port=port))
    except OSError as exc:
        print(f"控制台没有启动：{exc}")
        return 2
    print(f"控制台已启动：http://{HOST}:{port}")
    _enable_login_launch(root)
    stop = threading.Event()
    scheduler = threading.Thread(
        target=schedule_loop,
        args=(app.runner, stop),
        daemon=True,
        name="news-board-scheduler",
    )
    scheduler.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("控制台已停止")
    finally:
        stop.set()
        _stop_for_exit(app.runner)
        try:
            scheduler.join()
            app.runner.join()
        finally:
            server.server_close()
    return 0
