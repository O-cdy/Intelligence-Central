"""Offline checks for the score pack. Does not call a model or open a database."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from news_board.analyze import AnalyzeError, parse_stage_text, stage_instruction
from news_board.material_gate import decisions, parse_verdicts
from news_board.prompt_pack import PromptPackError, load

GOLD = Path(__file__).resolve().parent / "gold"
PROMPTS = ROOT / "prompts"
GOALS = ("ai", "disaster", "pv")


def _check_pack() -> list[str]:
    failures = []
    for goal_id in GOALS:
        appendix = (PROMPTS / "score" / f"appendix-{goal_id}.md").read_text(encoding="utf-8")
        try:
            text = stage_instruction(appendix, "score", [])
        except (PromptPackError, AnalyzeError) as exc:
            failures.append(f"pack {goal_id}: {exc}")
            continue
        if appendix.strip() not in text:
            failures.append(f"pack {goal_id}: appendix missing")
        if "待分析的材料" not in text:
            failures.append(f"pack {goal_id}: rules missing")
    try:
        load("events/group-pair.md", {}, root=PROMPTS)
        failures.append("events prompt was loaded")
    except PromptPackError:
        pass
    source = (ROOT / "src" / "news_board" / "text_policy.py").read_text(encoding="utf-8")
    for name in ("title_on_task", "_AI_TITLE", "_STORAGE_TITLE"):
        if name in source:
            failures.append(f"phrase table still present: {name}")
    return failures


def _check_material(path: Path, goal_id: str, case: dict) -> str | None:
    expect = case["expect"]
    if "prefilter_reply" not in case:
        return f"{path.name}: prefilter_reply missing"
    reply = case["prefilter_reply"]
    verdicts = None if not isinstance(reply, str) else parse_verdicts(reply, [goal_id])
    status, error = decisions([goal_id], verdicts)[goal_id]
    if status != expect["status"]:
        return f"{path.name}: status"
    if error != ("title" if status == "held" else "material"):
        return f"{path.name}: error"
    return None


def _check_case(path: Path, goal_id: str) -> str | None:
    case = json.loads(path.read_text(encoding="utf-8"))
    expect = case["expect"]
    for key in ("status", "relevance", "item_kind", "evidence_ok", "topics"):
        if key not in expect:
            return f"{path.name}: expect.{key} missing"
    if expect["status"] != "ok":
        return _check_material(path, goal_id, case)
    response = case.get("response")
    if not isinstance(response, dict):
        return f"{path.name}: ok case has no response"
    try:
        parsed = parse_stage_text(
            json.dumps(response, ensure_ascii=False),
            "score",
            allowed_tags=set(expect["topics"]),
        )
    except AnalyzeError as exc:
        return f"{path.name}: {exc}"
    struct = parsed["score_struct"]
    if struct["relevance"] != expect["relevance"]:
        return f"{path.name}: relevance"
    if struct["item_kind"] != expect["item_kind"]:
        return f"{path.name}: item_kind"
    if struct["evidence_ok"] != expect["evidence_ok"]:
        return f"{path.name}: evidence_ok"
    if parsed["topics"] != expect["topics"]:
        return f"{path.name}: topics"
    if "prompt_hash" not in case or "score" not in response:
        return f"{path.name}: receipt fields missing"
    return None


def main() -> int:
    failures = _check_pack()
    names = []
    for goal_id in GOALS:
        folder = GOLD / goal_id
        paths = sorted(folder.glob("*.json"))
        if len(paths) < 8:
            failures.append(f"{goal_id}: expected 8 cases, found {len(paths)}")
        for path in paths:
            names.append(f"{goal_id}/{path.stem}")
            failed = _check_case(path, goal_id)
            if failed:
                failures.append(failed)
    if failures:
        print("failed")
        for item in failures:
            print(item)
        return 1
    print("passed")
    for name in names:
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
