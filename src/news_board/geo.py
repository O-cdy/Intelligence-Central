"""Country display lookup and title matching. Reads the shipped gazetteer, not the database."""

from __future__ import annotations

import json
import re
from pathlib import Path

_UNRESOLVED = {"continent": "未解析", "country_name": "未解析", "lat": None, "lon": None}


def _load() -> dict[str, tuple[str, str, float, float]]:
    path = Path(__file__).resolve().parents[2] / "data" / "countries.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    table: dict[str, tuple[str, str, float, float]] = {}
    for row in rows:
        table[str(row["code"])] = (
            str(row["continent"]),
            str(row["name"]),
            float(row["lat"]),
            float(row["lon"]),
        )
    return table


_COUNTRIES = _load()
_PUBLISHER = re.compile(r"\s+[-–—]\s+[^-–—]+$")


def _compile_alias(alias: str) -> re.Pattern[str]:
    body = re.escape(alias)
    if re.search(r"[A-Za-z]", alias):
        return re.compile(rf"(?<![A-Za-z]){body}(?![A-Za-z])", re.IGNORECASE)
    return re.compile(body)


def _matchers() -> list[tuple[str, re.Pattern[str]]]:
    pairs: list[tuple[str, str]] = []
    for code, (_continent, name, _lat, _lon) in _COUNTRIES.items():
        if name.strip():
            pairs.append((name.strip(), code))
    path = Path(__file__).resolve().parents[2] / "data" / "country-aliases.json"
    known = set(_COUNTRIES) | {"EU"}
    for row in json.loads(path.read_text(encoding="utf-8")):
        alias = str(row.get("alias", "")).strip()
        code = str(row.get("code", "")).strip().upper()
        if alias and code in known:
            pairs.append((alias, code))
    pairs.append(("欧盟", "EU"))
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str]] = []
    for alias, code in pairs:
        key = (alias.casefold(), code)
        if key in seen:
            continue
        seen.add(key)
        unique.append((alias, code))
    unique.sort(key=lambda item: len(item[0]), reverse=True)
    return [(code, _compile_alias(alias)) for alias, code in unique]


_MATCHERS = _matchers()


def known_country(code: str) -> bool:
    return code == "EU" or code in _COUNTRIES


def lookup(country_code: str | None) -> dict:
    code = (country_code or "").strip().upper()
    if code == "EU":
        return {"continent": "欧洲", "country_name": "欧盟", "lat": 50.5, "lon": 4.5}
    row = _COUNTRIES.get(code)
    if not row:
        return dict(_UNRESOLVED)
    continent, name, lat, lon = row
    return {"continent": continent, "country_name": name, "lat": lat, "lon": lon}


def match_country(title: str | None) -> str:
    """Return the one country named in an RSS title, or UN when that is not unique."""
    text = _PUBLISHER.sub("", title or "").strip()
    if not text:
        return "UN"
    occupied: list[tuple[int, int]] = []
    codes: set[str] = set()
    for code, pattern in _MATCHERS:
        for found in pattern.finditer(text):
            span = found.span()
            if any(span[0] < end and start < span[1] for start, end in occupied):
                continue
            occupied.append(span)
            codes.add(code)
            break
        if len(codes) > 1:
            return "UN"
    if len(codes) == 1:
        return next(iter(codes))
    return "UN"
