"""Source types the poll can ingest. Register a new type here when one is added."""

from __future__ import annotations

from .browser_list import BrowserListSource, PushSource
from .html_list import HtmlListSource
from .json_list import JsonListSource
from .rss import RssSource


class UnknownSource(Exception):
    """The feed names a type this process does not know how to read."""


_TYPES: dict[str, object] = {}


def register(source) -> None:
    _TYPES[source.kind] = source


def get_source(kind: str):
    source = _TYPES.get(kind)
    if source is None:
        raise UnknownSource(f"还没有这个源类型：{kind}")
    return source


def source_types() -> list[dict]:
    return [{"kind": source.kind, "label": source.label} for source in _TYPES.values()]


register(RssSource())
register(HtmlListSource())
register(JsonListSource())
register(PushSource())
register(BrowserListSource())
