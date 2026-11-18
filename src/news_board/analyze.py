"""Build a model request and validate its text. This module does not send HTTP."""

from __future__ import annotations

import json

from .tags import SEED_TAGS

_REQUIRED = ("title_zh", "title_en", "summary_zh", "summary_en", "score", "tags")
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
    parts.append("字段只能是 title_zh、title_en、summary_zh、summary_en、score、reason、tags。")
    parts.append("title_zh 和 summary_zh 是中文。title_en 和 summary_en 是英文。")
    parts.append("原文已经是中文时，中文字段沿用原意，英文字段译成英文。")
    parts.append("原文已经是英文时，英文字段沿用原意，中文字段译成中文。")
    parts.append("原文是其他语言时，中文和英文都要翻译，不要把原文照抄进这两个字段。")
    parts.append("不要判断国家，也不要输出 country_code。")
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
    data.pop("country_code", None)
    unknown = sorted(set(data) - _ALLOWED)
    if unknown:
        raise AnalyzeError(f"unknown field: {unknown[0]}")
    missing = [key for key in _REQUIRED if key not in data]
    if missing:
        raise AnalyzeError(f"missing field: {missing[0]}")
    for key in ("title_zh", "title_en", "summary_zh", "summary_en"):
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
        "title_zh": data["title_zh"].strip(),
        "title_en": data["title_en"].strip(),
        "summary_zh": data["summary_zh"].strip(),
        "summary_en": data["summary_en"].strip(),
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
        title_en = data.get("title_en")
        if not isinstance(title, str) or not title.strip():
            raise AnalyzeError("title_zh must be a non-empty string")
        if not isinstance(title_en, str) or not title_en.strip():
            raise AnalyzeError("title_en must be a non-empty string")
        return {"title_zh": title.strip(), "title_en": title_en.strip()}
    if stage == "brief":
        summary = data.get("summary_zh")
        summary_en = data.get("summary_en")
        if not isinstance(summary, str) or not summary.strip():
            raise AnalyzeError("summary_zh must be a non-empty string")
        if not isinstance(summary_en, str) or not summary_en.strip():
            raise AnalyzeError("summary_en must be a non-empty string")
        return {"summary_zh": summary.strip(), "summary_en": summary_en.strip()}
    if stage != "score":
        raise AnalyzeError("unknown stage")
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
    catalog = list(SEED_TAGS if tags is None else tags)
    lines = [slot.strip(), ""]
    if stage == "translate":
        lines.append("同时给出中文标题 title_zh 和英文标题 title_en。")
        lines.append("原文已经是中文时，title_zh 用中文表述，title_en 译成英文。")
        lines.append("原文已经是英文时，title_en 用英文表述，title_zh 译成中文。")
        lines.append("原文是其他语言时，两个字段都是翻译，不要照抄原文。")
        lines.append("只输出一个 JSON 对象，字段只有 title_zh、title_en。")
    elif stage == "brief":
        lines.append("同时给出中文要点 summary_zh 和英文要点 summary_en。")
        lines.append("原文已经是中文时，summary_zh 用中文表述，summary_en 译成英文。")
        lines.append("原文已经是英文时，summary_en 用英文表述，summary_zh 译成中文。")
        lines.append("原文是其他语言时，两段都是翻译，不要照抄原文。")
        lines.append("只输出一个 JSON 对象，字段只有 summary_zh、summary_en。")
    else:
        lines.append("只输出一个 JSON 对象，字段只有 score、reason、tags。")
        lines.append("不要判断国家，也不要输出 country_code。")
        lines.append("tags 只能从下面选择编号，可以一个都不选，也可以多选：")
        for tag in catalog:
            lines.append(f"- {tag['id']}：{tag['name']}。{tag['definition']}")
    lines.extend(["", "标题：", "{title}", "", "正文：", "{content}"])
    return "\n".join(lines)
