import tomllib
from pathlib import Path

import news_board

ROOT = Path(__file__).resolve().parents[1]


def test_package_version_matches_project() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert news_board.__version__ == data["project"]["version"]


def test_scrapegraphai_is_not_a_dependency() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    names: list[str] = []
    names.extend(project.get("dependencies") or [])
    for group in (project.get("optional-dependencies") or {}).values():
        names.extend(group)
    blob = " ".join(names).lower()
    assert "scrapegraph" not in blob
