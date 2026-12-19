"""Build a model request and validate its text. This module does not send HTTP."""

from __future__ import annotations

import hashlib
import json

from pathlib import Path

from . import prompt_pack
from .topics import EVENT_TOPICS

_PACK_ROOT = Path(__file__).resolve().parents[2] / "prompts"
_STRUCT_FIELDS = {
    "relevance": {"related", "unrelated", "unknown"},
    "item_kind": {"news", "release", "research", "marketing", "roundup", "other"},
    "evidence_ok": {"yes", "no", "unknown"},
}

_EVENT_TOPIC_IDS = {topic["id"] for topic in EVENT_TOPICS}


class AnalyzeError(Exception):
    """The model text is missing, unreadable, or fails the JSON contract."""




def prompt_hash(messages: list[dict]) -> str:
    """SHA-256 of sent message contents, joined with newlines, lowercase hex."""
    text = "\n".join(str(item.get("content") or "") for item in messages)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def model_spec_hash(
    *,
    model: str,
    subscription_id: str = "",
    timeout_seconds: int,
    max_tokens: int,
    temperature,
) -> str:
    """SHA-256 of the compact model-spec JSON fixed in design.md."""
    temp = 0 if temperature == 0 or temperature == 0.0 else temperature
    if isinstance(temp, float) and temp.is_integer():
        temp_text = str(int(temp))
    elif isinstance(temp, int):
        temp_text = str(temp)
    else:
        temp_text = repr(temp) if isinstance(temp, float) else str(temp)
        # json number without spaces; use compact default for non-integers
        temp_text = json.dumps(temp, ensure_ascii=False)
    payload = (
        '{"model":'
        + json.dumps(model or "", ensure_ascii=False)
        + ',"subscription_id":'
        + json.dumps(subscription_id or "", ensure_ascii=False)
        + ',"timeout_seconds":'
        + str(int(timeout_seconds))
        + ',"max_tokens":'
        + str(int(max_tokens))
        + ',"temperature":'
        + temp_text
        + '}'
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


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


def _topics(value, allowed: set[str]) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise AnalyzeError("topics must be a list of ids")
    if len(set(value)) != len(value):
        raise AnalyzeError("topics must be unique")
    unknown = [item for item in value if item not in allowed]
    if unknown:
        raise AnalyzeError(f"unknown topic: {unknown[0]}")
    return list(value)


def parse_stage_text(text: str, stage: str, *, allowed_tags: set[str] | None = None) -> dict:
    """Read a score response. Translation uses parse_translation_text."""
    if stage != "score":
        raise AnalyzeError("unknown stage")
    data = _object_from_text(text or "")
    data.pop("country_code", None)
    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 100:
        raise AnalyzeError("score is invalid")
    reason = data.get("reason", "")
    if not isinstance(reason, str):
        raise AnalyzeError("reason must be a string")
    allowed = set(_EVENT_TOPIC_IDS if allowed_tags is None else allowed_tags)
    if "topics" not in data:
        if "tags" in data:
            raise AnalyzeError("topics is missing")
        raise AnalyzeError("topics is missing")
    topic_ids = _topics(data.get("topics"), allowed)
    if data.get("schema") != 1:
        raise AnalyzeError("schema is invalid")
    struct = {"schema": 1}
    for key, allowed_values in _STRUCT_FIELDS.items():
        value = data.get(key)
        if not isinstance(value, str) or value not in allowed_values:
            raise AnalyzeError(f"{key} is invalid")
        struct[key] = value
    if "basis" not in data:
        raise AnalyzeError("basis is missing")
    raw_basis = data.get("basis")
    if not isinstance(raw_basis, str) or raw_basis.strip() not in {"", "happened", "threat", "none"}:
        raise AnalyzeError("basis is invalid")
    basis = raw_basis.strip()
    struct["basis"] = basis
    return {
        "score": score,
        "reason": reason,
        "topics": topic_ids,
        "basis": basis,
        "score_struct": struct,
    }


def translation_instruction(translate: str, brief: str, grade: str = "body") -> str:
    """One shared request for the title and the text on hand. Score stays on the task."""
    if grade == "lede":
        note = "\n".join(
            [
                "导语：",
                "summary_zh 和 summary_en 是来源导语的译文，长度和原文接近。",
                "不要扩写成要点，不要补充原文没有的影响和程度。",
            ]
        )
        name = "write/translate.md"
    elif grade == "title":
        note = "只翻译标题。\nsummary_zh 和 summary_en 必须是空字符串。"
        name = "write/translate.md"
    else:
        note = ""
        name = "write/brief.md"
    return prompt_pack.load(
        name,
        {"translate": translate.strip(), "brief": brief.strip(), "grade_note": note},
        root=_PACK_ROOT,
    )


def parse_translation_text(text: str, *, require_summary: bool = True) -> dict:
    data = _object_from_text(text or "")
    parsed = {}
    for key in ("title_zh", "title_en"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise AnalyzeError(f"{key} must be a non-empty string")
        parsed[key] = value.strip()
    for key in ("summary_zh", "summary_en"):
        value = data.get(key, "")
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise AnalyzeError(f"{key} must be a string")
        if require_summary and not value.strip():
            raise AnalyzeError(f"{key} must be a non-empty string")
        parsed[key] = value.strip()
    return parsed


def parse_mend_text(text: str) -> dict:
    """Read a wording-only repair. Missing text keeps the previous translation."""
    data = _object_from_text(text or "")
    parsed = {}
    for key in ("title_zh", "summary_zh"):
        value = data.get(key)
        if not isinstance(value, str):
            raise AnalyzeError(f"{key} must be a string")
        parsed[key] = value.strip()
    if not parsed["title_zh"]:
        raise AnalyzeError("title_zh must be a non-empty string")
    return parsed


def require_single_leaf(topic_ids: list[str], allowed: set[str], *, parent: str) -> list[str]:
    """Keep exactly one id that is not the parent. Other projects do not call this."""
    specific = [topic_id for topic_id in topic_ids if topic_id != parent]
    leaves = {topic_id for topic_id in allowed if topic_id != parent}
    if len(specific) != 1 or specific[0] not in leaves:
        raise AnalyzeError("topics must be exactly one leaf")
    return specific


def stage_instruction(
    slot: str,
    stage: str,
    topics: list[dict] | None = None,
    *,
    topic_choice: str = "",
) -> str:
    if stage != "score":
        raise AnalyzeError("unknown stage")
    catalog = list(EVENT_TOPICS if topics is None else topics)
    if topic_choice == "one":
        topic_line = "topics 只能从下面选择编号。最具体的编号恰好一个，上级由程序补上，不要输出类别名称："
    else:
        topic_line = "topics 只能从下面选择编号，可以一个都不选，也可以多选："
    topic_lines = [f"- {tag['id']}：{tag['name']}。{tag['definition']}" for tag in catalog]
    return prompt_pack.load(
        "score/selection.md",
        {
            "appendix": slot.strip(),
            "topic_line": topic_line,
            "topics": "\n".join(topic_lines),
        },
        root=_PACK_ROOT,
    )
