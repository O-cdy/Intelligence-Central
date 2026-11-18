import json

import pytest

from news_board.analyze import (
    AnalyzeError,
    build_messages,
    content_from_response,
    parse_model_text,
)

GOOD = {
    "country_code": "US",
    "title_zh": "风暴造成停电",
    "title_en": "Storm causes outages",
    "summary_zh": "多地停电。",
    "summary_en": "Outages spread.",
    "score": 4,
    "reason": "大面积停电",
    "tags": ["outage"],
}


def test_valid_json_is_accepted_without_attributes():
    parsed = parse_model_text("说明\n" + json.dumps(GOOD) + "\n结束")
    assert "country_code" not in parsed
    assert parsed["attributes"] == {}
    assert parsed["tags"] == ["outage"]
    assert "storage_positive" not in parsed


def test_flat_attributes_are_kept_and_nested_or_unknown_fields_fail():
    with_extra = {**GOOD, "attributes": {"news_type": "灾害", "people": 12, "confirmed": False}}
    parsed = parse_model_text(json.dumps(with_extra))
    assert parsed["attributes"]["news_type"] == "灾害"
    nested = {**GOOD, "attributes": {"place": {"city": "上海"}}}
    with pytest.raises(AnalyzeError):
        parse_model_text(json.dumps(nested))
    with pytest.raises(AnalyzeError, match="unknown field"):
        parse_model_text(json.dumps({**GOOD, "city": "上海"}))


@pytest.mark.parametrize(
    "override",
    [
        {"score": 6},
        {"title_zh": ""},
        {"title_en": ""},
        {"tags": ["storage"]},
        {"storage_positive": True},
    ],
)
def test_out_of_range_values_are_rejected(override):
    payload = {**GOOD, **override}
    with pytest.raises(AnalyzeError):
        parse_model_text(json.dumps(payload))


def test_empty_tag_list_is_accepted():
    payload = {**GOOD, "tags": []}
    parsed = parse_model_text(json.dumps(payload))
    assert parsed["tags"] == []


def test_leftover_country_code_is_ignored():
    parsed = parse_model_text(json.dumps({**GOOD, "country_code": "FR"}))
    assert "country_code" not in parsed
    assert parsed["title_zh"] == "风暴造成停电"
    assert parsed["score"] == 4


def test_missing_field_is_rejected():
    payload = dict(GOOD)
    del payload["summary_zh"]
    with pytest.raises(AnalyzeError, match="missing field"):
        parse_model_text(json.dumps(payload))
    english = dict(GOOD)
    del english["title_en"]
    with pytest.raises(AnalyzeError, match="missing field"):
        parse_model_text(json.dumps(english))


def test_messages_fill_the_prompt_and_do_not_send_http():
    messages = build_messages("标题：{title}\n正文：{content}", "Storm", "A" * 20, 10)
    assert messages[0]["content"].endswith("A" * 10)
    assert "Storm" in messages[1]["content"]


def test_response_content_is_read_from_the_chat_envelope():
    content = json.dumps(GOOD, ensure_ascii=False)
    body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    parsed = parse_model_text(content_from_response(body))
    assert parsed["title_zh"] == "风暴造成停电"
