from pathlib import Path

from news_board.platform_link import list_platform_providers


def test_platform_provider_list_keeps_only_enabled_chat(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        "news_board.platform_link.platform_status",
        lambda news_root: {"ok": True, "online": True, "detail": ""},
    )
    monkeypatch.setattr(
        "news_board.platform_link.platform_endpoint",
        lambda news_root: ("http://127.0.0.1:8790", "token"),
    )
    monkeypatch.setattr(
        "news_board.platform_link._request",
        lambda url, token, method="GET", payload=None, timeout=2: (
            200,
            {
                "items": [
                    {
                        "id": "qwen",
                        "name": "Qwen",
                        "models": ["qwen-coder-30b"],
                        "default_model": "qwen-coder-30b",
                        "has_key": True,
                        "key_tail": "tail",
                        "capability": "chat",
                        "enabled": True,
                    },
                    {
                        "id": "whisper",
                        "name": "Whisper",
                        "models": ["whisper-large-v3"],
                        "default_model": "whisper-large-v3",
                        "has_key": True,
                        "key_tail": "tail",
                        "capability": "audio",
                        "enabled": True,
                    },
                    {
                        "id": "old",
                        "name": "old",
                        "models": ["Qwen/Qwen2.5-7B-Instruct"],
                        "default_model": "Qwen/Qwen2.5-7B-Instruct",
                        "has_key": True,
                        "key_tail": "tail",
                        "capability": "chat",
                        "enabled": False,
                    },
                ]
            },
        ),
    )
    listed = list_platform_providers(tmp_path)
    assert [item["id"] for item in listed["items"]] == ["qwen"]
    assert listed["items"][0]["capability"] == "chat"
