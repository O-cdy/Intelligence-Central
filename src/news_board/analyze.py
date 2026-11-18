"""Build a model request and validate its text. This module does not send HTTP."""

from __future__ import annotations

import json

from .tags import SEED_TAGS

_SEED_TAG_IDS = {tag["id"] for tag in SEED_TAGS}


class AnalyzeError(Exception):
    """The model text is missing, unreadable, or fails the JSON contract."""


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


def _tags(value, allowed: set[str]) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise AnalyzeError("tags must be a list of ids")
    if len(set(value)) != len(value):
        raise AnalyzeError("tags must be unique")
    unknown = [item for item in value if item not in allowed]
    if unknown:
        raise AnalyzeError(f"unknown tag: {unknown[0]}")
    return list(value)


def parse_stage_text(text: str, stage: str, *, allowed_tags: set[str] | None = None) -> dict:
    """Read a score response. Translation uses parse_translation_text."""
    if stage != "score":
        raise AnalyzeError("unknown stage")
    data = _object_from_text(text or "")
    data.pop("country_code", None)
    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
        raise AnalyzeError("score is invalid")
    reason = data.get("reason", "")
    if not isinstance(reason, str):
        raise AnalyzeError("reason must be a string")
    allowed = set(_SEED_TAG_IDS if allowed_tags is None else allowed_tags)
    return {
        "score": score,
        "reason": reason,
        "tags": _tags(data.get("tags", []), allowed),
    }


def translation_instruction(translate: str, brief: str) -> str:
    """One shared request for the title and the brief. Score stays on the task."""
    lines = [
        "翻译标题：",
        translate.strip(),
        "",
        "要点速览：",
        brief.strip(),
        "",
        "只输出一个 JSON 对象，字段只有 title_zh、title_en、summary_zh、summary_en。",
        "title_zh 和 summary_zh 是中文。title_en 和 summary_en 是英文。",
        "原文已经是中文时，中文字段沿用原意，英文字段译成英文。",
        "原文已经是英文时，英文字段沿用原意，中文字段译成中文。",
        "原文是其他语言时，中文和英文都要翻译，不要把原文照抄进这两个字段。",
        "不要判断国家，不要打分，也不要输出 score、reason、tags、country_code。",
        "",
        "标题：",
        "{title}",
        "",
        "正文：",
        "{content}",
    ]
    return "\n".join(lines)


def parse_translation_text(text: str) -> dict:
    data = _object_from_text(text or "")
    for key in ("title_zh", "title_en", "summary_zh", "summary_en"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise AnalyzeError(f"{key} must be a non-empty string")
    return {
        "title_zh": data["title_zh"].strip(),
        "title_en": data["title_en"].strip(),
        "summary_zh": data["summary_zh"].strip(),
        "summary_en": data["summary_en"].strip(),
    }


def stage_instruction(slot: str, stage: str, tags: list[dict] | None = None) -> str:
    if stage != "score":
        raise AnalyzeError("unknown stage")
    catalog = list(SEED_TAGS if tags is None else tags)
    lines = [
        slot.strip(),
        "",
        "只输出一个 JSON 对象，字段只有 score、reason、tags。",
        "不要判断国家，也不要输出 country_code。",
        "tags 只能从下面选择编号，可以一个都不选，也可以多选：",
    ]
    for tag in catalog:
        lines.append(f"- {tag['id']}：{tag['name']}。{tag['definition']}")
    lines.extend(["", "标题：", "{title}", "", "正文：", "{content}"])
    return "\n".join(lines)
