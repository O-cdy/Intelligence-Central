"""Local admin overrides. Does not fetch pages or open the news database."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from .config import Config, FeedConfig
from .feeds import canonicalize, propose_feed_id
from .jobs import UnknownJob, get_job

SLOTS = ("translate", "brief", "score")


class OverlayError(Exception):
    """The admin edit cannot be saved."""


def overlay_path(root: Path) -> Path:
    return root / "var" / "overlay.json"


def key_path(root: Path) -> Path:
    return root / "var" / "api-key"


def model_keys_path(root: Path) -> Path:
    return root / "var" / "model-keys.json"


def load_overlay(root: Path) -> dict:
    path = overlay_path(root)
    if not path.is_file():
        return {
            "feeds": None,
            "settings": {},
            "prompts": {},
            "endpoints": None,
            "tasks": None,
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise OverlayError("overlay file is invalid")
    feeds = data.get("feeds")
    settings = data.get("settings") or {}
    prompts = data.get("prompts") or {}
    endpoints = data.get("endpoints")
    tasks = data.get("tasks")
    if feeds is not None and not isinstance(feeds, list):
        raise OverlayError("overlay feeds are invalid")
    if endpoints is not None and not isinstance(endpoints, list):
        raise OverlayError("overlay endpoints are invalid")
    if tasks is not None and not isinstance(tasks, list):
        raise OverlayError("overlay tasks are invalid")
    if not isinstance(settings, dict) or not isinstance(prompts, dict):
        raise OverlayError("overlay file is invalid")
    return {
        "feeds": feeds,
        "settings": settings,
        "prompts": prompts,
        "endpoints": endpoints,
        "tasks": tasks,
    }


def save_overlay(root: Path, data: dict) -> None:
    path = overlay_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_key(root: Path) -> str:
    path = key_path(root)
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()


def write_key(root: Path, value: str) -> None:
    path = key_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = value.strip()
    if text:
        path.write_text(text + "\n", encoding="utf-8")
    elif path.exists():
        path.unlink()


def read_model_keys(root: Path) -> dict[str, str]:
    path = model_keys_path(root)
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise OverlayError("model key file is invalid")
    keys = {}
    for name, value in data.items():
        text = str(value or "").strip()
        if text:
            keys[str(name)] = text
    return keys


def write_model_key(root: Path, endpoint_id: str, value: str) -> None:
    keys = read_model_keys(root)
    text = value.strip()
    if text:
        keys[endpoint_id] = text
    else:
        keys.pop(endpoint_id, None)
    path = model_keys_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if keys:
        path.write_text(json.dumps(keys, ensure_ascii=False, indent=2), encoding="utf-8")
    elif path.exists():
        path.unlink()


def factory_prompts(root: Path) -> dict[str, str]:
    prompts = {}
    for slot in SLOTS:
        path = root / "prompts" / f"{slot}.md"
        if not path.is_file():
            raise OverlayError(f"missing prompt slot: {slot}")
        prompts[slot] = path.read_text(encoding="utf-8")
    return prompts


def effective_prompts(root: Path, overlay: dict) -> dict[str, str]:
    prompts = factory_prompts(root)
    custom = overlay.get("prompts") or {}
    for slot in SLOTS:
        value = custom.get(slot)
        if isinstance(value, str) and value.strip():
            prompts[slot] = value
    return prompts


def _feed_kind(value) -> str:
    if not isinstance(value, str) or not value.strip():
        return "rss"
    return value.strip()


def _feed_extras(row: dict) -> dict:
    def text(key: str) -> str:
        value = row.get(key, "")
        return value.strip() if isinstance(value, str) else ""

    return {
        "open_page": bool(row.get("open_page")),
        "list_item": text("list_item"),
        "list_summary": text("list_summary"),
        "json_items": text("json_items"),
        "json_title": text("json_title"),
        "json_link": text("json_link"),
        "json_summary": text("json_summary"),
        "json_body": text("json_body"),
        "json_published": text("json_published"),
    }


def _feed_record(row: dict) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "url": row["url"],
        "enabled": bool(row.get("enabled", True)),
        "kind": _feed_kind(row.get("kind")),
        **_feed_extras(row),
    }


def feed_rows(config: Config, overlay: dict) -> list[dict]:
    if overlay.get("feeds") is None:
        return [
            {
                "id": feed.id,
                "name": feed.name,
                "url": feed.url,
                "enabled": feed.enabled,
                "kind": feed.kind,
                "open_page": feed.open_page,
                "list_item": feed.list_item,
                "list_summary": feed.list_summary,
                "json_items": feed.json_items,
                "json_title": feed.json_title,
                "json_link": feed.json_link,
                "json_summary": feed.json_summary,
                "json_body": feed.json_body,
                "json_published": feed.json_published,
            }
            for feed in config.feeds
        ]
    return [_feed_record(feed) for feed in overlay["feeds"]]


def add_feed(feeds: list[dict], *, name: str, url: str, kind: str = "rss") -> list[dict]:
    clean_name = name.strip()
    if not clean_name:
        raise OverlayError("名称不能为空")
    canonical = canonicalize(url)
    if not canonical.startswith("http"):
        raise OverlayError("订阅地址无效")
    for feed in feeds:
        if canonicalize(feed["url"]) == canonical:
            raise OverlayError("这个订阅地址已经存在")
    feed_id = propose_feed_id(canonical, {feed["id"] for feed in feeds})
    return [
        *feeds,
        {
            "id": feed_id,
            "name": clean_name,
            "url": canonical,
            "enabled": True,
            "kind": _feed_kind(kind),
            "open_page": False,
        },
    ]


def update_feed(
    feeds: list[dict], *, feed_id: str, name: str, url: str, enabled: bool, kind: str = "rss"
) -> list[dict]:
    clean_name = name.strip()
    if not clean_name:
        raise OverlayError("名称不能为空")
    canonical = canonicalize(url)
    found = False
    updated = []
    for feed in feeds:
        if feed["id"] != feed_id:
            if canonicalize(feed["url"]) == canonical:
                raise OverlayError("这个订阅地址已经存在")
            updated.append(feed)
            continue
        found = True
        updated.append(
            {
                "id": feed_id,
                "name": clean_name,
                "url": canonical,
                "enabled": bool(enabled),
                "kind": _feed_kind(kind),
                **_feed_extras(feed),
            }
        )
    if not found:
        raise OverlayError("找不到这个源")
    return updated


def delete_feed(feeds: list[dict], feed_id: str) -> list[dict]:
    updated = [feed for feed in feeds if feed["id"] != feed_id]
    if len(updated) == len(feeds):
        raise OverlayError("找不到这个源")
    return updated


_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _factory_task() -> dict:
    return {
        "id": "daily",
        "name": "每日轮询",
        "kind": "poll",
        "enabled": True,
        "schedule": {"freq": "daily", "time": "08:00"},
        "scope": {"mode": "all_enabled", "feed_ids": []},
    }


def task_rows(config: Config, overlay: dict) -> list[dict]:
    """Return saved plans, or the factory daily poll when none have been stored.

    config is accepted so a later caller can read the timezone. The plan itself
    does not store one. Reading does not write the overlay file.
    """
    saved = overlay.get("tasks")
    if saved is None:
        return [_factory_task()]
    if not isinstance(saved, list):
        raise OverlayError("overlay tasks are invalid")
    return [_normalize_task(row) for row in saved]


def _normalize_task(row: dict) -> dict:
    kind = row.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        kind = "poll"
    enabled = True if "enabled" not in row else bool(row["enabled"])
    schedule = row.get("schedule")
    scope = row.get("scope")
    if isinstance(schedule, dict):
        schedule = dict(schedule)
    if isinstance(scope, dict):
        scope = dict(scope)
        feed_ids = scope.get("feed_ids")
        if isinstance(feed_ids, list):
            scope["feed_ids"] = list(feed_ids)
    return {
        "id": row["id"],
        "name": row.get("name", ""),
        "kind": kind.strip() if isinstance(kind, str) else kind,
        "enabled": enabled,
        "schedule": schedule,
        "scope": scope,
    }


def _clean_task_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise OverlayError("名称不能为空")
    return name.strip()


def _require_kind(kind: str) -> str:
    if kind is None or kind == "":
        kind = "poll"
    if not isinstance(kind, str):
        raise OverlayError(f"还没有这个任务类型：{kind}")
    try:
        get_job(kind)
    except UnknownJob as exc:
        raise OverlayError(str(exc)) from exc
    return kind


def _clean_schedule(schedule) -> dict:
    if not isinstance(schedule, dict):
        raise OverlayError("日程无效")
    freq = schedule.get("freq")
    if freq in {"daily", "weekdays"}:
        clock = schedule.get("time")
        if not isinstance(clock, str) or _CLOCK.fullmatch(clock) is None:
            raise OverlayError("日程无效")
        return {"freq": freq, "time": clock}
    if freq == "hourly":
        minute = schedule.get("minute", None)
        if type(minute) is not int or minute < 0 or minute > 59:
            raise OverlayError("日程无效")
        return {"freq": "hourly", "minute": minute}
    raise OverlayError("日程无效")


def _clean_scope(scope) -> dict:
    if not isinstance(scope, dict):
        raise OverlayError("源范围无效")
    mode = scope.get("mode")
    if mode not in {"all_enabled", "selected"}:
        raise OverlayError("源范围无效")
    feed_ids = scope.get("feed_ids")
    if not isinstance(feed_ids, list) or any(not isinstance(item, str) for item in feed_ids):
        raise OverlayError("源范围无效")
    return {"mode": mode, "feed_ids": list(feed_ids)}


def _task_record(
    task_id: str, name: str, kind: str, enabled: bool, schedule: dict, scope: dict
) -> dict:
    return {
        "id": task_id,
        "name": name,
        "kind": kind,
        "enabled": bool(enabled),
        "schedule": schedule,
        "scope": scope,
    }


def add_task(
    tasks: list[dict],
    *,
    name: str,
    schedule: dict,
    scope: dict,
    kind: str = "poll",
) -> list[dict]:
    clean_name = _clean_task_name(name)
    clean_kind = _require_kind(kind)
    clean_schedule = _clean_schedule(schedule)
    clean_scope = _clean_scope(scope)
    task_id = _model_slug(clean_name, {row["id"] for row in tasks}, "task")
    return [
        *tasks,
        _task_record(task_id, clean_name, clean_kind, True, clean_schedule, clean_scope),
    ]


def update_task(
    tasks: list[dict],
    *,
    task_id: str,
    name: str,
    schedule: dict,
    scope: dict,
    kind: str = "poll",
    enabled: bool = True,
) -> list[dict]:
    clean_name = _clean_task_name(name)
    clean_kind = _require_kind(kind)
    clean_schedule = _clean_schedule(schedule)
    clean_scope = _clean_scope(scope)
    found = False
    updated = []
    for row in tasks:
        if row["id"] != task_id:
            updated.append(row)
            continue
        found = True
        updated.append(
            _task_record(task_id, clean_name, clean_kind, enabled, clean_schedule, clean_scope)
        )
    if not found:
        raise OverlayError("找不到这个任务")
    return updated


def disable_task(tasks: list[dict], task_id: str) -> list[dict]:
    found = False
    updated = []
    for row in tasks:
        if row["id"] != task_id:
            updated.append(row)
            continue
        found = True
        updated.append({**row, "enabled": False})
    if not found:
        raise OverlayError("找不到这个任务")
    return updated


def delete_task(tasks: list[dict], task_id: str) -> list[dict]:
    updated = [row for row in tasks if row["id"] != task_id]
    if len(updated) == len(tasks):
        raise OverlayError("找不到这个任务")
    return updated


def disable_feed(feeds: list[dict], feed_id: str) -> list[dict]:
    found = False
    updated = []
    for feed in feeds:
        if feed["id"] != feed_id:
            updated.append(feed)
            continue
        found = True
        updated.append({**feed, "enabled": False})
    if not found:
        raise OverlayError("找不到这个源")
    return updated


def apply_overlay(config: Config, overlay: dict) -> Config:
    current = config
    if overlay.get("feeds") is not None:
        current = replace(
            current,
            feeds=tuple(
                FeedConfig(
                    id=feed["id"],
                    name=feed["name"],
                    url=feed["url"],
                    enabled=bool(feed["enabled"]),
                    kind=_feed_kind(feed.get("kind")),
                    **_feed_extras(feed),
                )
                for feed in overlay["feeds"]
            ),
        )
    return current


def public_limits(config: Config, overlay: dict) -> dict:
    settings = overlay.get("settings") or {}
    return {
        "timeout_seconds": settings.get("timeout_seconds", config.model_timeout_seconds),
        "max_tokens": settings.get("max_tokens", config.max_tokens),
        "temperature": settings.get("temperature", config.temperature),
        "retry_limit": settings.get("retry_limit", config.retry_limit),
    }


def limits_from_payload(payload: dict, fallback: dict) -> dict:
    keys = ("timeout_seconds", "max_tokens", "temperature", "retry_limit")
    if all(payload.get(key) in (None, "") for key in keys):
        return clean_limits(fallback)
    merged = dict(fallback)
    for key in keys:
        if payload.get(key) not in (None, ""):
            merged[key] = payload[key]
    return clean_limits(merged)


def clean_limits(payload: dict) -> dict:
    try:
        timeout_seconds = int(payload["timeout_seconds"])
        max_tokens = int(payload["max_tokens"])
        retry_limit = int(payload["retry_limit"])
        temperature = float(payload["temperature"])
    except (KeyError, TypeError, ValueError) as exc:
        raise OverlayError("模型参数里有无效数字") from exc
    if timeout_seconds <= 0 or max_tokens <= 0 or retry_limit < 0:
        raise OverlayError("模型参数里有无效数字")
    return {
        "timeout_seconds": timeout_seconds,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "retry_limit": retry_limit,
    }


def _model_slug(model: str, existing: set[str], fallback: str = "model") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_") or fallback
    slug = slug[:40].strip("_") or fallback
    if slug not in existing:
        return slug
    number = 2
    while f"{slug[:36].strip('_')}_{number}" in existing:
        number += 1
    return f"{slug[:36].strip('_')}_{number}"


def clean_base_url(url: str) -> str:
    text = str(url or "").strip()
    if not text.startswith(("http://", "https://")):
        raise OverlayError("接口根路径需要以 http:// 或 https:// 开头")
    return canonicalize(text).rstrip("/")


def model_list(value) -> list[str]:
    if isinstance(value, str):
        items = value.splitlines()
    elif isinstance(value, list):
        items = value
    else:
        items = []
    models: list[str] = []
    for item in items:
        text = str(item or "").strip()
        if text and text not in models:
            models.append(text)
    if not models:
        raise OverlayError("至少填写一个模型")
    return models


def _subscription(
    name: str,
    base_url: str,
    models,
    existing: set[str],
    enabled: bool = True,
    fixed_id: str = "",
) -> dict:
    base = clean_base_url(base_url)
    clean_name = name.strip() or (urlsplit(base).hostname or "接口")
    sub_id = fixed_id or _model_slug(clean_name, existing)
    return {
        "id": sub_id,
        "name": clean_name,
        "base_url": base,
        "models": model_list(models),
        "enabled": bool(enabled),
    }


def _normalize_subscription(row: dict, fallback: dict) -> dict:
    if isinstance(row.get("models"), list):
        models = model_list(row["models"])
    else:
        models = model_list([row.get("model", "")])
    limits = limits_from_payload(row, fallback)
    return {
        "id": row["id"],
        "name": str(row.get("name") or models[0]),
        "base_url": str(row.get("base_url") or ""),
        "models": models,
        "enabled": bool(row.get("enabled", True)),
        **limits,
    }


def endpoint_rows(config: Config, overlay: dict) -> list[dict]:
    fallback = public_limits(config, overlay)
    saved = overlay.get("endpoints")
    if isinstance(saved, list):
        return [_normalize_subscription(item, fallback) for item in saved]
    settings = overlay.get("settings") or {}
    stored_models = settings.get("models")
    if isinstance(stored_models, list):
        models = stored_models
    else:
        models = list(config.models)
    base = str(settings.get("base_url") or config.default_base_url)
    host = urlsplit(base).hostname or "接口"
    factory = _subscription(host, base, models, set(), True, "default")
    return [_normalize_subscription(factory, fallback)]


def add_endpoint(rows: list[dict], *, name: str, base_url: str, models, limits: dict) -> list[dict]:
    existing = {row["id"] for row in rows}
    row = _subscription(name, base_url, models, existing, True)
    row.update(limits)
    return [*rows, row]


def update_endpoint(
    rows: list[dict],
    *,
    endpoint_id: str,
    name: str,
    base_url: str,
    models,
    enabled: bool,
    limits: dict,
) -> list[dict]:
    base = clean_base_url(base_url)
    clean_models = model_list(models)
    clean_name = name.strip() or (urlsplit(base).hostname or "接口")
    found = False
    updated = []
    for row in rows:
        if row["id"] != endpoint_id:
            updated.append(row)
            continue
        found = True
        updated.append(
            {
                "id": endpoint_id,
                "name": clean_name,
                "base_url": base,
                "models": clean_models,
                "enabled": bool(enabled),
                **limits,
            }
        )
    if not found:
        raise OverlayError("找不到这个订阅")
    return updated


def set_endpoint_enabled(rows: list[dict], endpoint_id: str, enabled: bool) -> list[dict]:
    found = False
    updated = []
    for row in rows:
        if row["id"] != endpoint_id:
            updated.append(row)
            continue
        found = True
        updated.append({**row, "enabled": enabled})
    if not found:
        raise OverlayError("找不到这个订阅")
    return updated


def delete_endpoint(rows: list[dict], endpoint_id: str) -> list[dict]:
    updated = [row for row in rows if row["id"] != endpoint_id]
    if len(updated) == len(rows):
        raise OverlayError("找不到这个订阅")
    return updated


def move_endpoint(rows: list[dict], endpoint_id: str, direction: str) -> list[dict]:
    index = next((pos for pos, row in enumerate(rows) if row["id"] == endpoint_id), -1)
    if index < 0:
        raise OverlayError("找不到这个订阅")
    swap = index - 1 if direction == "up" else index + 1
    if swap < 0 or swap >= len(rows):
        return rows
    updated = list(rows)
    updated[index], updated[swap] = updated[swap], updated[index]
    return updated


def public_endpoints(rows: list[dict], own_keys: dict[str, str]) -> list[dict]:
    shown = []
    for row in rows:
        shown.append(
            {
                "id": row["id"],
                "name": row["name"],
                "base_url": row["base_url"],
                "models": list(row["models"]),
                "enabled": bool(row["enabled"]),
                "key_configured": bool(own_keys.get(row["id"])),
                "timeout_seconds": row.get("timeout_seconds"),
                "max_tokens": row.get("max_tokens"),
                "temperature": row.get("temperature"),
                "retry_limit": row.get("retry_limit"),
            }
        )
    return shown


def endpoint_targets(config: Config, overlay: dict, own_keys: dict[str, str]) -> list[dict]:
    targets = []
    for row in endpoint_rows(config, overlay):
        if not row["enabled"]:
            continue
        key = own_keys.get(row["id"], "")
        if not key:
            continue
        for model in row["models"]:
            targets.append(
                {
                    "id": row["id"],
                    "model": model,
                    "base_url": row["base_url"],
                    "api_key": key,
                    "enabled": True,
                    "timeout_seconds": row["timeout_seconds"],
                    "max_tokens": row["max_tokens"],
                    "temperature": row["temperature"],
                    "retry_limit": row["retry_limit"],
                }
            )
    return targets
