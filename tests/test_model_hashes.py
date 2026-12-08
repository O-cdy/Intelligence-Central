import hashlib
import json

from news_board.analyze import build_messages, model_spec_hash, prompt_hash


def test_prompt_hash_is_sha256_of_joined_message_contents():
    messages = build_messages("提示：{title}\n{content}", "风暴", "正文一段", 20)
    expected = hashlib.sha256(
        "\n".join(item["content"] for item in messages).encode("utf-8")
    ).hexdigest()
    assert prompt_hash(messages) == expected
    assert prompt_hash(messages) == prompt_hash(list(messages))


def test_model_spec_hash_uses_compact_json_and_normalizes_zero():
    payload = (
        '{"model":"demo","subscription_id":"sub-1","timeout_seconds":60,'
        '"max_tokens":800,"temperature":0}'
    )
    expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    assert (
        model_spec_hash(
            model="demo",
            subscription_id="sub-1",
            timeout_seconds=60,
            max_tokens=800,
            temperature=0,
        )
        == expected
    )
    assert model_spec_hash(
        model="demo",
        subscription_id="sub-1",
        timeout_seconds=60,
        max_tokens=800,
        temperature=0.0,
    ) == expected
    other = model_spec_hash(
        model="demo",
        subscription_id="sub-1",
        timeout_seconds=60,
        max_tokens=800,
        temperature=0.2,
    )
    assert other != expected
    compact = '{"model":"demo","subscription_id":"sub-1","timeout_seconds":60,'
    compact += '"max_tokens":800,"temperature":0.2}'
    assert other == hashlib.sha256(compact.encode("utf-8")).hexdigest()
    assert json.loads(compact)["temperature"] == 0.2
