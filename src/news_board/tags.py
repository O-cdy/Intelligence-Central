"""Seed event tags. Not an industry judgment, and not loaded from the network."""

from __future__ import annotations

VOCAB_VERSION = 1

SEED_TAGS: tuple[dict[str, str], ...] = (
    {
        "id": "extreme_weather",
        "name": "极端天气",
        "definition": (
            "台风、暴雨、洪水、热浪、寒潮、干旱、野火等天气事件，以及它们的预警。"
            "不含没有具体影响的日常天气预报。"
        ),
        "status": "active",
    },
    {
        "id": "war",
        "name": "战争",
        "definition": (
            "已经发生的武装冲突、战争或交火。"
            "只有紧张、制裁或外交表态、没有交火时不用这个标签。"
        ),
        "status": "active",
    },
    {
        "id": "geopolitics",
        "name": "地缘政治",
        "definition": (
            "国家之间的制裁、同盟、领土争议、选举或外交对抗。"
            "已经交火时可以和战争一起选用。"
        ),
        "status": "active",
    },
    {
        "id": "outage",
        "name": "停电",
        "definition": "已经造成大面积停电或明确的供电中断。只有风险、尚未断电时不用。",
        "status": "active",
    },
)
