"""Read config.yaml. Does not fetch pages or open the database."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

TOP_KEYS = {
    "timezone",
    "paths",
    "poll",
    "http",
    "extract",
    "newapi",
    "board",
    "log",
    "outlet",
    "feeds",
}
OUTLET_KEYS = {"enabled", "url", "min_score"}
PATH_KEYS = {"database", "board", "logs", "lock"}
POLL_KEYS = {
    "max_items_per_feed",
    "model_items_per_feed",
    "feed_concurrency",
    "model_concurrency",
    "max_model_calls_per_run",
    "prefilter",
    "mend_wording",
    "brief_min_score",
}
HTTP_KEYS = {"timeout_seconds", "user_agent", "proxy", "max_response_bytes"}
EXTRACT_KEYS = {"min_chars", "max_chars"}
NEWAPI_KEYS = {
    "base_url_env",
    "api_key_env",
    "default_base_url",
    "models",
    "timeout_seconds",
    "max_tokens",
    "temperature",
    "retry_limit",
}
BOARD_KEYS = {"title", "recent_days", "export_days", "page_size", "attribute_filters", "flag"}
FLAG_KEYS = {"enabled", "label"}
LOG_KEYS = {"retention_days"}
FEED_KEYS = {
    "id",
    "name",
    "url",
    "enabled",
    "kind",
    "open_page",
    "list_item",
    "list_summary",
    "json_items",
    "json_title",
    "json_link",
    "json_summary",
    "json_body",
    "json_published",
}


class ConfigError(Exception):
    """The config file is missing, unknown, or internally inconsistent."""


@dataclass(frozen=True)
class FeedConfig:
    id: str
    name: str
    url: str
    enabled: bool
    kind: str
    open_page: bool = False
    list_item: str = ""
    list_summary: str = ""
    json_items: str = ""
    json_title: str = ""
    json_link: str = ""
    json_summary: str = ""
    json_body: str = ""
    json_published: str = ""


@dataclass(frozen=True)
class Config:
    timezone: str
    database: Path
    board: Path
    logs: Path
    lock: Path
    max_items_per_feed: int
    model_items_per_feed: int
    feed_concurrency: int
    model_concurrency: int
    max_model_calls_per_run: int
    prefilter: bool
    mend_wording: bool
    brief_min_score: int
    timeout_seconds: int
    user_agent: str
    proxy: str
    max_response_bytes: int
    min_chars: int
    max_chars: int
    base_url_env: str
    api_key_env: str
    default_base_url: str
    models: tuple[str, ...]
    model_timeout_seconds: int
    max_tokens: int
    temperature: float
    retry_limit: int
    title: str
    recent_days: int
    export_days: int
    page_size: int
    attribute_filters: tuple[str, ...]
    flag_enabled: bool
    flag_label: str
    retention_days: int
    outlet_enabled: bool
    outlet_url: str
    outlet_min_score: int
    feeds: tuple[FeedConfig, ...]
    prompt_path: Path


def _mapping(value, label: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{label} must be a mapping")
    return value


def _unknown(data: dict, allowed: set[str], label: str) -> None:
    extra = sorted(set(data) - allowed)
    if extra:
        raise ConfigError(f"unknown {label} field: {extra[0]}")


def _require(data: dict, key: str, label: str):
    if key not in data:
        raise ConfigError(f"missing {label} field: {key}")
    return data[key]


def _text(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{label} must be a non-empty string")
    return value


def _int(value, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{label} must be an integer")
    return value


def _positive(value, label: str) -> int:
    number = _int(value, label)
    if number < 1:
        raise ConfigError(f"{label} must be at least 1")
    return number


def _catalog_rows(config_path: Path, existing: list) -> list:
    """Extra RSS rows beside config.yaml. Missing file means no extras."""
    catalog = config_path.parent / "data" / "source-feeds.yaml"
    if not catalog.is_file():
        return []
    loaded = yaml.safe_load(catalog.read_text(encoding="utf-8"))
    if loaded is None:
        return []
    if not isinstance(loaded, list):
        raise ConfigError("data/source-feeds.yaml must be a list")
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    for item in existing:
        if not isinstance(item, dict):
            continue
        feed_id = item.get("id")
        url = item.get("url")
        if isinstance(feed_id, str):
            seen_ids.add(feed_id)
        if isinstance(url, str):
            seen_urls.add(url.strip())
    extra: list = []
    for item in loaded:
        if not isinstance(item, dict):
            raise ConfigError("data/source-feeds.yaml entries must be mappings")
        feed_id = item.get("id")
        url = item.get("url")
        if isinstance(url, str) and url.strip() in seen_urls:
            continue
        if isinstance(feed_id, str) and feed_id in seen_ids:
            continue
        if isinstance(feed_id, str):
            seen_ids.add(feed_id)
        if isinstance(url, str):
            seen_urls.add(url.strip())
        extra.append(item)
    return extra


def load_config(path: Path) -> Config:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    data = _mapping(raw, "config")
    _unknown(data, TOP_KEYS, "config")
    root = path.parent

    paths = _mapping(_require(data, "paths", "config"), "paths")
    _unknown(paths, PATH_KEYS, "paths")
    poll = _mapping(_require(data, "poll", "config"), "poll")
    _unknown(poll, POLL_KEYS, "poll")
    http = _mapping(_require(data, "http", "config"), "http")
    _unknown(http, HTTP_KEYS, "http")
    extract = _mapping(_require(data, "extract", "config"), "extract")
    _unknown(extract, EXTRACT_KEYS, "extract")
    newapi = _mapping(_require(data, "newapi", "config"), "newapi")
    _unknown(newapi, NEWAPI_KEYS, "newapi")
    board = _mapping(_require(data, "board", "config"), "board")
    _unknown(board, BOARD_KEYS, "board")
    log = _mapping(_require(data, "log", "config"), "log")
    _unknown(log, LOG_KEYS, "log")
    outlet_raw = data.get("outlet")
    if outlet_raw is None:
        outlet_enabled, outlet_url, outlet_min_score = False, "", 80
    else:
        outlet = _mapping(outlet_raw, "outlet")
        _unknown(outlet, OUTLET_KEYS, "outlet")
        outlet_enabled = outlet.get("enabled", False)
        if not isinstance(outlet_enabled, bool):
            raise ConfigError("outlet.enabled must be a boolean")
        outlet_url = outlet.get("url", "")
        if not isinstance(outlet_url, str):
            raise ConfigError("outlet.url must be a string")
        outlet_url = outlet_url.strip()
        outlet_min_score = _int(outlet.get("min_score", 80), "outlet.min_score")
        if outlet_min_score < 1 or outlet_min_score > 100:
            raise ConfigError("outlet.min_score must be from 1 to 100")
    feeds_raw = _require(data, "feeds", "config")
    if not isinstance(feeds_raw, list) or not feeds_raw:
        raise ConfigError("feeds must be a non-empty list")
    feeds_raw = [*feeds_raw, *_catalog_rows(path, feeds_raw)]

    models = _require(newapi, "models", "newapi")
    models_ok = (
        isinstance(models, list)
        and bool(models)
        and all(isinstance(item, str) and item for item in models)
    )
    if not models_ok:
        raise ConfigError("newapi.models must be a non-empty list of strings")
    filters = _require(board, "attribute_filters", "board")
    if not isinstance(filters, list) or not all(isinstance(item, str) and item for item in filters):
        raise ConfigError("board.attribute_filters must be a list of strings")
    flag = _mapping(_require(board, "flag", "board"), "board.flag")
    _unknown(flag, FLAG_KEYS, "board.flag")
    flag_enabled = _require(flag, "enabled", "board.flag")
    if not isinstance(flag_enabled, bool):
        raise ConfigError("board.flag.enabled must be a boolean")
    flag_label = flag.get("label", "")
    if not isinstance(flag_label, str):
        raise ConfigError("board.flag.label must be a string")
    if flag_enabled and not flag_label.strip():
        raise ConfigError("board.flag.label is required when the flag is enabled")

    seen: set[str] = set()
    feeds: list[FeedConfig] = []
    for index, item in enumerate(feeds_raw):
        feed = _mapping(item, f"feeds[{index}]")
        _unknown(feed, FEED_KEYS, "feed")
        feed_id = _text(_require(feed, "id", "feed"), "feed.id")
        if feed_id in seen:
            raise ConfigError(f"duplicate feed id: {feed_id}")
        seen.add(feed_id)
        enabled = _require(feed, "enabled", "feed")
        if not isinstance(enabled, bool):
            raise ConfigError("feed.enabled must be a boolean")
        kind = feed.get("kind", "rss")
        if not isinstance(kind, str) or not kind.strip():
            raise ConfigError("feed.kind must be a string")
        open_page = feed.get("open_page", False)
        if not isinstance(open_page, bool):
            raise ConfigError("feed.open_page must be a boolean")

        def optional(key: str) -> str:
            value = feed.get(key, "")
            if not isinstance(value, str):
                raise ConfigError(f"feed.{key} must be a string")
            return value.strip()

        feeds.append(
            FeedConfig(
                id=feed_id,
                name=_text(_require(feed, "name", "feed"), "feed.name"),
                url=_text(_require(feed, "url", "feed"), "feed.url"),
                enabled=enabled,
                kind=kind.strip(),
                open_page=open_page,
                list_item=optional("list_item"),
                list_summary=optional("list_summary"),
                json_items=optional("json_items"),
                json_title=optional("json_title"),
                json_link=optional("json_link"),
                json_summary=optional("json_summary"),
                json_body=optional("json_body"),
                json_published=optional("json_published"),
            )
        )

    def rel(key: str) -> Path:
        value = _text(_require(paths, key, "paths"), f"paths.{key}")
        target = Path(value)
        return target if target.is_absolute() else root / target

    proxy = http.get("proxy", "")
    if not isinstance(proxy, str):
        raise ConfigError("http.proxy must be a string")
    max_model_calls_per_run = _int(
        poll.get("max_model_calls_per_run", 0), "poll.max_model_calls_per_run"
    )
    if max_model_calls_per_run < 0:
        raise ConfigError("poll.max_model_calls_per_run must be 0 or greater")
    prefilter = poll.get("prefilter", True)
    if not isinstance(prefilter, bool):
        raise ConfigError("poll.prefilter must be a boolean")
    mend_wording = poll.get("mend_wording", False)
    if not isinstance(mend_wording, bool):
        raise ConfigError("poll.mend_wording must be a boolean")
    brief_min_score = _int(poll.get("brief_min_score", 0), "poll.brief_min_score")
    if brief_min_score < 0 or brief_min_score > 100:
        raise ConfigError("poll.brief_min_score must be from 0 to 100")

    return Config(
        timezone=_text(_require(data, "timezone", "config"), "timezone"),
        database=rel("database"),
        board=rel("board"),
        logs=rel("logs"),
        lock=rel("lock"),
        max_items_per_feed=_int(
            _require(poll, "max_items_per_feed", "poll"), "poll.max_items_per_feed"
        ),
        model_items_per_feed=_int(
            _require(poll, "model_items_per_feed", "poll"), "poll.model_items_per_feed"
        ),
        feed_concurrency=_positive(
            _require(poll, "feed_concurrency", "poll"), "poll.feed_concurrency"
        ),
        model_concurrency=_positive(
            _require(poll, "model_concurrency", "poll"), "poll.model_concurrency"
        ),
        max_model_calls_per_run=max_model_calls_per_run,
        prefilter=prefilter,
        mend_wording=mend_wording,
        brief_min_score=brief_min_score,
        timeout_seconds=_int(_require(http, "timeout_seconds", "http"), "http.timeout_seconds"),
        user_agent=_text(_require(http, "user_agent", "http"), "http.user_agent"),
        proxy=proxy,
        max_response_bytes=_int(
            http.get("max_response_bytes", 10_000_000), "http.max_response_bytes"
        ),
        min_chars=_int(_require(extract, "min_chars", "extract"), "extract.min_chars"),
        max_chars=_int(_require(extract, "max_chars", "extract"), "extract.max_chars"),
        base_url_env=_text(_require(newapi, "base_url_env", "newapi"), "newapi.base_url_env"),
        api_key_env=_text(_require(newapi, "api_key_env", "newapi"), "newapi.api_key_env"),
        default_base_url=_text(
            _require(newapi, "default_base_url", "newapi"), "newapi.default_base_url"
        ),
        models=tuple(models),
        model_timeout_seconds=_int(
            _require(newapi, "timeout_seconds", "newapi"), "newapi.timeout_seconds"
        ),
        max_tokens=_int(_require(newapi, "max_tokens", "newapi"), "newapi.max_tokens"),
        temperature=float(_require(newapi, "temperature", "newapi")),
        retry_limit=_int(_require(newapi, "retry_limit", "newapi"), "newapi.retry_limit"),
        title=_text(_require(board, "title", "board"), "board.title"),
        recent_days=_int(_require(board, "recent_days", "board"), "board.recent_days"),
        export_days=_int(board.get("export_days", 30), "board.export_days"),
        page_size=_int(_require(board, "page_size", "board"), "board.page_size"),
        attribute_filters=tuple(filters),
        flag_enabled=flag_enabled,
        flag_label=flag_label.strip(),
        retention_days=_int(_require(log, "retention_days", "log"), "log.retention_days"),
        outlet_enabled=outlet_enabled,
        outlet_url=outlet_url,
        outlet_min_score=outlet_min_score,
        feeds=tuple(feeds),
        prompt_path=root / "prompts" / "translate.md",
    )
