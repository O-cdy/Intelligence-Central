"""Local admin overrides. Does not fetch pages or open the news database."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from .config import Config, FeedConfig
from .feeds import canonicalize, propose_feed_id

SLOTS = ("translate", "brief", "score")


class OverlayError(Exception):
    """The admin edit cannot be saved."""


def overlay_path(root: Path) -> Path:
    return root / "var" / "overlay.json"


def key_path(root: Path) -> Path:
    return root / "var" / "api-key"


def load_overlay(root: Path) -> dict:
    path = overlay_path(root)
    if not path.is_file():
        return {"feeds": None, "settings": {}, "prompts": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise OverlayError("overlay file is invalid")
    feeds = data.get("feeds")
    settings = data.get("settings") or {}
    prompts = data.get("prompts") or {}
    if feeds is not None and not isinstance(feeds, list):
        raise OverlayError("overlay feeds are invalid")
    if not isinstance(settings, dict) or not isinstance(prompts, dict):
        raise OverlayError("overlay file is invalid")
    return {"feeds": feeds, "settings": settings, "prompts": prompts}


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


def feed_rows(config: Config, overlay: dict) -> list[dict]:
    if overlay.get("feeds") is None:
        return [
            {"id": feed.id, "name": feed.name, "url": feed.url, "enabled": feed.enabled}
            for feed in config.feeds
        ]
    return [dict(feed) for feed in overlay["feeds"]]


def add_feed(feeds: list[dict], *, name: str, url: str) -> list[dict]:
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
    return [*feeds, {"id": feed_id, "name": clean_name, "url": canonical, "enabled": True}]


def update_feed(
    feeds: list[dict], *, feed_id: str, name: str, url: str, enabled: bool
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
            {"id": feed_id, "name": clean_name, "url": canonical, "enabled": bool(enabled)}
        )
    if not found:
        raise OverlayError("找不到这个源")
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
                )
                for feed in overlay["feeds"]
            ),
        )
    settings = overlay.get("settings") or {}
    if settings.get("base_url"):
        current = replace(current, default_base_url=str(settings["base_url"]).strip())
    if settings.get("models"):
        current = replace(current, models=tuple(settings["models"]))
    for key, field in (
        ("timeout_seconds", "model_timeout_seconds"),
        ("max_tokens", "max_tokens"),
        ("temperature", "temperature"),
        ("retry_limit", "retry_limit"),
    ):
        if key in settings:
            current = replace(current, **{field: settings[key]})
    return current


def public_settings(config: Config, overlay: dict, key_configured: bool) -> dict:
    settings = overlay.get("settings") or {}
    models = settings.get("models") or list(config.models)
    return {
        "base_url": settings.get("base_url") or config.default_base_url,
        "models": list(models),
        "timeout_seconds": settings.get("timeout_seconds", config.model_timeout_seconds),
        "max_tokens": settings.get("max_tokens", config.max_tokens),
        "temperature": settings.get("temperature", config.temperature),
        "retry_limit": settings.get("retry_limit", config.retry_limit),
        "key_configured": key_configured,
    }


def clean_settings(payload: dict) -> dict:
    models = payload.get("models")
    if isinstance(models, str):
        models = [line.strip() for line in models.splitlines() if line.strip()]
    names_ok = isinstance(models, list) and bool(models)
    names_ok = names_ok and all(isinstance(item, str) and item.strip() for item in models)
    if not names_ok:
        raise OverlayError("模型名单不能为空")
    try:
        timeout_seconds = int(payload["timeout_seconds"])
        max_tokens = int(payload["max_tokens"])
        retry_limit = int(payload["retry_limit"])
        temperature = float(payload["temperature"])
    except (KeyError, TypeError, ValueError) as exc:
        raise OverlayError("接口设置里有无效数字") from exc
    base_url = str(payload.get("base_url") or "").strip()
    if timeout_seconds <= 0 or max_tokens <= 0 or retry_limit < 0:
        raise OverlayError("接口设置里有无效数字")
    return {
        "base_url": base_url,
        "models": [item.strip() for item in models],
        "timeout_seconds": timeout_seconds,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "retry_limit": retry_limit,
    }
