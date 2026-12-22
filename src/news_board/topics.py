"""Topic terms and the short list that decides whether a new item is stored."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

VOCAB_VERSION = 1

EVENT_TOPICS: tuple[dict[str, str], ...] = (
    {
        "id": "extreme_weather",
        "name": "极端天气",
        "name_en": "Extreme weather",
        "definition": (
            "台风、暴雨、洪水、热浪、寒潮、干旱、野火等天气事件，以及它们的预警。"
            "不含没有具体影响的日常天气预报。"
        ),
        "status": "active",
    },
    {
        "id": "war",
        "name": "战争",
        "name_en": "War",
        "definition": (
            "已经发生的武装冲突、战争或交火。"
            "只有紧张、制裁或外交表态、没有交火时不用这个主题。"
        ),
        "status": "active",
    },
    {
        "id": "geopolitics",
        "name": "地缘政治",
        "name_en": "Geopolitics",
        "definition": (
            "国家之间的制裁、同盟、领土争议、选举或外交对抗。"
            "已经交火时可以和战争一起选用。"
        ),
        "status": "active",
    },
    {
        "id": "outage",
        "name": "停电",
        "name_en": "Outage",
        "definition": "已经造成大面积停电或明确的供电中断。只有风险、尚未断电时不用。",
        "status": "active",
    },
    {
        "id": "supply_risk",
        "name": "供电风险",
        "name_en": "Supply risk",
        "definition": "有明确的停电或供电中断风险，但尚未断电。已经断电时用停电，不用这个主题。",
        "status": "active",
    },
)

_PUBLISHER = re.compile(r"\s+[-–—]\s+[^-–—]+$")


def _terms_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "topic-terms.json"


def load_ai_topics() -> dict:
    path = Path(__file__).resolve().parents[2] / "data" / "ai-topics.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    topics = payload.get("topics") if isinstance(payload, dict) else None
    retire = payload.get("retire") if isinstance(payload, dict) else None
    return {
        "retire": [str(item).strip() for item in (retire or []) if str(item).strip()],
        "topics": topics if isinstance(topics, list) else [],
    }


def load_pv_topics() -> dict:
    path = Path(__file__).resolve().parents[2] / "data" / "pv-topics.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    topics = payload.get("topics") if isinstance(payload, dict) else None
    retire = payload.get("retire") if isinstance(payload, dict) else None
    return {
        "retire": [str(item).strip() for item in (retire or []) if str(item).strip()],
        "topics": topics if isinstance(topics, list) else [],
    }


def _walk_name_en(nodes: list, out: dict[str, str]) -> None:
    for node in nodes or []:
        if not isinstance(node, dict):
            continue
        topic_id = str(node.get("id") or "").strip()
        name_en = str(node.get("name_en") or "").strip()
        if topic_id and name_en:
            out[topic_id] = name_en
        children = node.get("children") or []
        if isinstance(children, list):
            _walk_name_en(children, out)


@lru_cache(maxsize=1)
def topic_name_en_map() -> dict[str, str]:
    names: dict[str, str] = {}
    for topic in EVENT_TOPICS:
        topic_id = str(topic.get("id") or "").strip()
        name_en = str(topic.get("name_en") or "").strip()
        if topic_id and name_en:
            names[topic_id] = name_en
    _walk_name_en(load_ai_topics()["topics"], names)
    _walk_name_en(load_pv_topics()["topics"], names)
    return names


def topic_name_en(topic_id: str) -> str:
    return topic_name_en_map().get(str(topic_id or "").strip(), "")


def load_pv_goal() -> dict:
    path = Path(__file__).resolve().parents[2] / "data" / "pv-goal.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("pv-goal.json must be an object")
    return payload


def load_seed() -> dict:
    payload = json.loads(_terms_path().read_text(encoding="utf-8"))
    raw = payload.get("exclusions") or []
    exclusions = [str(item).strip() for item in raw if str(item).strip()]
    topics = payload.get("topics") or {}
    cleaned: dict[str, list[str]] = {}
    for key, values in topics.items():
        words = []
        for item in values or []:
            word = str(item).strip()
            if word and word not in words:
                words.append(word)
        cleaned[str(key)] = words
    return {"exclusions": exclusions, "topics": cleaned}


def _pattern(term: str) -> re.Pattern[str]:
    body = re.escape(term)
    if re.search(r"[A-Za-z]", term):
        return re.compile(rf"(?<![A-Za-z]){body}(?![A-Za-z])", re.IGNORECASE)
    return re.compile(body)


def text_hits(text: str | None, terms: list[str]) -> bool:
    """True when any term hits. Used by the ingest gate, which may see more than the title."""
    blob = text or ""
    return any(_pattern(term).search(blob) for term in terms if str(term).strip())


def match_title(title: str | None, catalog: list[dict]) -> list[str]:
    """Return topic ids whose terms hit. An exclusion clears the whole title."""
    text = _PUBLISHER.sub("", title or "").strip()
    if not text:
        return []
    seed = load_seed()
    if any(_pattern(term).search(text) for term in seed["exclusions"]):
        return []
    matched: list[str] = []
    for topic in catalog:
        topic_id = str(topic.get("id") or "")
        terms = [str(item).strip() for item in topic.get("terms") or [] if str(item).strip()]
        terms.sort(key=len, reverse=True)
        if topic_id and any(_pattern(term).search(text) for term in terms):
            matched.append(topic_id)
    return matched
