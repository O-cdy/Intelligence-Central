"""Load a prompt file and expand its partials. This module does not call a model."""

from __future__ import annotations

import re
from pathlib import Path

_PARTIAL = re.compile(r"\{\{>\s*([^}]+?)\s*\}\}")
_VARIABLE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
_HEADER_COMMENT = re.compile(r"\A\s*<!--.*?-->\s*", re.DOTALL)


class PromptPackError(Exception):
    """A prompt file, partial, or variable is missing or points outside the pack."""


def without_header_comment(text: str) -> str:
    """Drop one HTML comment at the start. Later comments stay in the text."""
    return _HEADER_COMMENT.sub("", text or "", count=1)


def load(name: str, variables: dict | None = None, *, root: Path) -> str:
    """Expand one file under the prompt root.

    ``{{> relative}}`` reads another file from the root. ``{{name}}`` is
    replaced from variables. A missing file or variable raises. Files under
    ``events/`` are reserved and are not loaded.
    """
    provided = dict(variables or {})
    return _expand(Path(root), Path(str(name).replace("\\", "/")), provided, [])


def _expand(root: Path, relative: Path, variables: dict, stack: list[str]) -> str:
    base = root.resolve()
    path = (base / relative).resolve()
    if path != base and base not in path.parents:
        raise PromptPackError(f"prompt escapes the pack: {relative.as_posix()}")
    try:
        inside = path.relative_to(base)
    except ValueError as exc:
        raise PromptPackError(f"prompt escapes the pack: {relative.as_posix()}") from exc
    if inside.parts and inside.parts[0] == "events":
        raise PromptPackError("events prompts are not loaded")
    key = str(path)
    if key in stack:
        raise PromptPackError(f"prompt cycle: {inside.as_posix()}")
    if not path.is_file():
        raise PromptPackError(f"prompt is missing: {inside.as_posix()}")
    text = without_header_comment(path.read_text(encoding="utf-8"))
    stack.append(key)

    def partial(match: re.Match) -> str:
        target = match.group(1).strip().replace("\\", "/")
        return _expand(base, Path(target), variables, stack)

    text = _PARTIAL.sub(partial, text)
    missing: list[str] = []

    def variable(match: re.Match) -> str:
        key_name = match.group(1)
        if key_name not in variables:
            missing.append(key_name)
            return match.group(0)
        return str(variables[key_name])

    text = _VARIABLE.sub(variable, text)
    stack.pop()
    if missing:
        raise PromptPackError(f"prompt variable is missing: {missing[0]}")
    return text
