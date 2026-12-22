"""Parse the product CHANGELOG.md into the board log payload."""

from __future__ import annotations

import re
from pathlib import Path

_CHANGE_KINDS = {"更新", "优化", "公告", "下线"}
_HEAD = re.compile(
    r"^##\s+(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}))?\s*(?:[·•|-]\s*(.+))?$"
)
_SECTION = re.compile(r"^###\s+(.+)$")


def changelog_path(root: Path | None = None) -> Path:
    base = root or Path(__file__).resolve().parents[2]
    return base / "CHANGELOG.md"


def parse_changelog(text: str) -> list[dict]:
    releases: list[dict] = []
    current: dict | None = None
    section: dict | None = None
    body_lines: list[str] = []

    def flush_body() -> None:
        nonlocal body_lines
        if current is None:
            body_lines = []
            return
        paragraphs = [line.strip() for line in body_lines if line.strip()]
        if section is not None:
            section["paragraphs"].extend(paragraphs)
        elif paragraphs:
            if not current.get("title"):
                current["title"] = paragraphs[0]
                current["body"].extend(paragraphs[1:])
            else:
                current["body"].extend(paragraphs)
        body_lines = []

    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("# ") and not line.startswith("##"):
            continue
        head = _HEAD.match(line)
        if head:
            flush_body()
            if current is not None:
                releases.append(current)
            kind = (head.group(3) or "更新").strip()
            if kind not in _CHANGE_KINDS:
                kind = "更新"
            current = {
                "date": head.group(1),
                "time": head.group(2) or "00:00",
                "kind": kind,
                "title": "",
                "body": [],
                "sections": [],
            }
            section = None
            continue
        if current is None:
            continue
        sec = _SECTION.match(line)
        if sec:
            flush_body()
            section = {"title": sec.group(1).strip(), "paragraphs": []}
            current["sections"].append(section)
            continue
        body_lines.append(line)
    flush_body()
    if current is not None:
        releases.append(current)
    cleaned = []
    for item in releases:
        if not item.get("title"):
            continue
        if not item["sections"]:
            item.pop("sections", None)
        cleaned.append(item)
    if not cleaned:
        raise ValueError("changelog is invalid")
    return cleaned


def load_changelog(root: Path | None = None) -> list[dict]:
    path = changelog_path(root)
    if not path.is_file():
        raise ValueError("changelog is missing")
    return parse_changelog(path.read_text(encoding="utf-8"))
