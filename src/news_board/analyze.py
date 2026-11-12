"""Build a model request and validate its text. This module does not send HTTP."""

from __future__ import annotations

import json

from .geo import known_country
from .tags import SEED_TAGS

_REQUIRED = ("country_code", "title_zh", "summary_zh", "score", "tags")
_ALLOWED = set(_REQUIRED) | {"reason", "attributes"}
_SEED_TAG_IDS = {tag["id"] for tag in SEED_TAGS}


class AnalyzeError(Exception):
    """The model text is missing, unreadable, or fails the JSON contract."""


def compose_prompt(slots: dict[str, str], tags: list[dict] | None = None) -> str:
    catalog = list(SEED_TAGS if tags is None else tags)
    parts = ["你是新闻分析助手。只输出一个 JSON 对象，不要解释。", ""]
    labels = {"translate": "翻译标题", "brief": "要点速览", "score": "评分"}
    for slot, label in labels.items():
        parts.append(f"{label}：")
        parts.append(slots.get(slot, "").strip())
        parts.append("")
    parts.append("标签只能从下面选择编号，可以一个都不选，也可以多选：")
    if catalog:
        for tag in catalog:
            parts.append(f"- {tag['id']}：{tag['name']}。{tag['definition']}")
    else:
        parts.append("- （当前没有在用标签，tags 必须是空数组）")
    parts.append("")
    parts.append("字段只能是 country_code、title_zh、summary_zh、score、reason、tags。")
    parts.append("title_zh 来自翻译，summary_zh 来自要点速览。")
    parts.append("country_code 用事件发生地的两位大写代码；欧盟用 EU；不能确定时，用 UN。")
    parts.append("")
    parts.append("标题：")
    parts.append("{title}")
    parts.append("")
    parts.append("正文：")
    parts.append("{content}")
    return "\n".join(parts)


def build_messages(prompt: str, title: str, content: str, max_chars: int) -> list[dict]:
    body = (content or "")[:max_chars]
    system = prompt.replace("{title}", title).replace("{content}", body)
    user = f"标题：{title}\n\n正文：{body}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def build_payload(model: str, messages: list[dict], temperature: float, max_tokens: int) -> dict:
    return {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": messages,
    }


def content_from_response(body: bytes) -> str:
    try:
        payload = json.loads(body.decode("utf-8"))
        return payload["choices"][0]["message"]["content"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise AnalyzeError("model response has no message content") from exc


def _object_from_text(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise AnalyzeError("model text has no JSON object")
    depth = 0
    in_string = False
    escaped = False
    for index, char in enumerate(text[start:], start):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    value = json.loads(text[start : index + 1])
                except json.JSONDecodeError as exc:
                    raise AnalyzeError("model JSON is invalid") from exc
                if not isinstance(value, dict):
                    raise AnalyzeError("model JSON must be an object")
                return value
    raise AnalyzeError("model JSON is incomplete")


def _attributes(value) -> dict:
    if not isinstance(value, dict):
        raise AnalyzeError("attributes must be an object")
    cleaned = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key:
            raise AnalyzeError("attribute keys must be strings")
        if isinstance(item, bool) or isinstance(item, (int, float, str)):
            if isinstance(item, float) and item != item:
                raise AnalyzeError("attribute values must be plain values")
            cleaned[key] = item
            continue
        raise AnalyzeError("attribute values must be strings, numbers, or booleans")
    return cleaned


def _tags(value, allowed: set[str]) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise AnalyzeError("tags must be a list of ids")
    if len(set(value)) != len(value):
        raise AnalyzeError("tags must be unique")
    unknown = [item for item in value if item not in allowed]
    if unknown:
        raise AnalyzeError(f"unknown tag: {unknown[0]}")
    return list(value)


def parse_model_text(text: str, *, allowed_tags: set[str] | None = None) -> dict:
    data = _object_from_text(text or "")
    unknown = sorted(set(data) - _ALLOWED)
    if unknown:
        raise AnalyzeError(f"unknown field: {unknown[0]}")
    missing = [key for key in _REQUIRED if key not in data]
    if missing:
        raise AnalyzeError(f"missing field: {missing[0]}")
    code = data["country_code"]
    valid_code = isinstance(code, str) and (code == "UN" or known_country(code))
    if not valid_code:
        raise AnalyzeError("country_code is invalid")
    for key in ("title_zh", "summary_zh"):
        if not isinstance(data[key], str) or not data[key].strip():
            raise AnalyzeError(f"{key} must be a non-empty string")
    score = data["score"]
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
        raise AnalyzeError("score is invalid")
    reason = data.get("reason", "")
    if not isinstance(reason, str):
        raise AnalyzeError("reason must be a string")
    allowed = set(_SEED_TAG_IDS if allowed_tags is None else allowed_tags)
    attributes = _attributes(data["attributes"]) if "attributes" in data else {}
    return {
        "status": "ok",
        "country_code": code,
        "title_zh": data["title_zh"].strip(),
        "summary_zh": data["summary_zh"].strip(),
        "score": score,
        "reason": reason,
        "tags": _tags(data["tags"], allowed),
        "attributes": attributes,
    }


def parse_stage_text(text: str, stage: str, *, allowed_tags: set[str] | None = None) -> dict:
    """Read one stage of a split model call. The full contract stays in parse_model_text."""
    data = _object_from_text(text or "")
    if stage == "translate":
        title = data.get("title_zh")
        if not isinstance(title, str) or not title.strip():
            raise AnalyzeError("title_zh must be a non-empty string")
        return {"title_zh": title.strip()}
    if stage == "brief":
        summary = data.get("summary_zh")
        if not isinstance(summary, str) or not summary.strip():
            raise AnalyzeError("summary_zh must be a non-empty string")
        return {"summary_zh": summary.strip()}
    if stage != "score":
        raise AnalyzeError("unknown stage")
    code = data.get("country_code")
    valid_code = isinstance(code, str) and (code == "UN" or known_country(code))
    if not valid_code:
        raise AnalyzeError("country_code is invalid")
    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
        raise AnalyzeError("score is invalid")
    reason = data.get("reason", "")
    if not isinstance(reason, str):
        raise AnalyzeError("reason must be a string")
    allowed = set(_SEED_TAG_IDS if allowed_tags is None else allowed_tags)
    return {
        "country_code": code,
        "score": score,
        "reason": reason,
        "tags": _tags(data.get("tags", []), allowed),
    }


def stage_instruction(slot: str, stage: str, tags: list[dict] | None = None) -> str:
    catalog = list(SEED_TAGS if tags is None else tags)
    lines = [slot.strip(), ""]
    if stage == "translate":
        lines.append("只输出一个 JSON 对象，字段只有 title_zh。")
    elif stage == "brief":
        lines.append("只输出一个 JSON 对象，字段只有 summary_zh。")
    else:
        lines.append("只输出一个 JSON 对象，字段只有 country_code、score、reason、tags。")
        lines.append("country_code 用事件发生地的两位大写代码；欧盟用 EU；不能确定时用 UN。")
        lines.append("tags 只能从下面选择编号，可以一个都不选，也可以多选：")
        for tag in catalog:
            lines.append(f"- {tag['id']}：{tag['name']}。{tag['definition']}")
    lines.extend(["", "标题：", "{title}", "", "正文：", "{content}"])
    return "\n".join(lines)
