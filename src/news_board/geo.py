"""Country-code display lookup. Reads the shipped gazetteer, not the database."""

from __future__ import annotations

import json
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
