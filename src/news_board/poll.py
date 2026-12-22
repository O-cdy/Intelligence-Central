"""Run one poll. This module only orders the others; it does not parse their formats."""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import analyze, extract, geo, http, material_gate, pipeline, prompt_pack, render, store, text_policy
from .config import Config, ConfigError, load_config
from .feeds import (
    GOOGLE_BATCH_URL,
    article_url,
    batch_article,
    google_article,
    google_batch_body,
    google_stamp,
    lede_text,
    publisher_landing,
    qualified_feed_body,
    short_link,
)
from .outlet import deliver
from .overlay import (
    OverlayError,
    apply_overlay,
    endpoint_targets,
    load_overlay,
    read_model_keys,
)
from .platform_link import resolve_targets
from .screen import is_section_page
from .sources import UnknownSource, get_source
from .topics import text_hits

EXIT_OK = 0
EXIT_ERROR = 2


def model_request(target: dict, payload: dict) -> tuple[str, dict, bytes]:
    body = dict(payload)
    if target.get("via") == "platform":
        body["provider_id"] = target.get("provider_id") or target.get("id")
        body["product_id"] = "news"
        body["model"] = target.get("model") or body.get("model")
        url = str(target["base_url"]).rstrip("/") + "/api/v1/ai/chat/completions"
    else:
        url = str(target["base_url"]).rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {target['api_key']}",
        "Content-Type": "application/json",
    }
    return url, headers, json.dumps(body).encode()


class LockHeld(Exception):
    """Another poll still owns the lock file."""


@dataclass
class _Budget:
    cap: int
    used: int = 0
    stopped: int = 0

    def remaining(self) -> int | None:
        if self.cap <= 0:
            return None
        return max(0, self.cap - self.used)

    def can_send(self) -> bool:
        remain = self.remaining()
        return remain is None or remain > 0

    def consume(self, n: int = 1) -> int:
        if n <= 0:
            return 0
        remain = self.remaining()
        if remain is None:
            self.used += n
            return n
        take = min(n, remain)
        self.used += take
        self.stopped += n - take
        return take

    def skip(self, n: int = 1) -> None:
        if n > 0:
            self.stopped += n


@dataclass
class _Ledger:
    budget: _Budget
    accounts: dict
    logs: Path
    retention: int
    undated: int = 0
    progress: object = None


def _classify_feed_error(error, status: int) -> str:
    if error is not None:
        text = str(error).lower()
        if "timed out" in text or "timeout" in text or isinstance(error, TimeoutError):
            return "timeout"
        message = str(error)
        if "exceeds" in message and "bytes" in message:
            return "http"
        if "unsupported" in message.lower() and (
            "scheme" in message.lower() or "redirect" in message.lower() or "url" in message.lower()
        ):
            return "http"
        return "other"
    if status != 200:
        return "http"
    return "ok"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
        kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return kernel32.GetLastError() != 87
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stale_lock(path: Path) -> bool:
    try:
        pid = int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return pid > 0 and not _pid_alive(pid)


def acquire_lock(path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(path, flags)
    except FileExistsError as exc:
        if not _stale_lock(path):
            raise LockHeld(str(path)) from exc
        path.unlink(missing_ok=True)
        try:
            fd = os.open(path, flags)
        except FileExistsError as retry_exc:
            raise LockHeld(str(path)) from retry_exc
    os.write(fd, str(os.getpid()).encode())
    return fd


def release_lock(fd: int, path: Path) -> None:
    os.close(fd)
    path.unlink(missing_ok=True)


def _log(logs: Path, message: str, retention_days: int) -> None:
    logs.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    with (logs / f"poll-{day}.log").open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    for path in logs.glob("poll-*.log"):
        modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        if modified < cutoff:
            path.unlink(missing_ok=True)


def _slog(logs: Path, event: str, retention_days: int, **fields) -> None:
    parts = [event]
    for key, value in fields.items():
        if value is None or value == "":
            continue
        parts.append(f"{key}={value}")
    _log(logs, " ".join(parts), retention_days)


def _client(config: Config):
    def send(method: str, url: str, *, timeout: int, headers: dict, data: bytes | None = None, landed=None):
        return http.exchange(
            method,
            url,
            timeout=timeout,
            headers=headers,
            proxy=config.proxy,
            data=data,
            max_bytes=config.max_response_bytes,
            landed=landed,
        )

    return send


def _stopped(should_stop) -> bool:
    return bool(should_stop and should_stop())


def _report(progress, **fields) -> None:
    if progress is not None:
        progress(fields)


def _stamp(item: dict) -> str:
    return item.get("published_at") or item.get("source_updated_at") or ""


def _newest(items: list[dict], limit: int) -> list[dict]:
    ordered = sorted(items, key=_stamp, reverse=True)
    return ordered[:limit]


def _get(client, cache: dict, url: str, timeout: int, headers: dict) -> tuple[int, bytes]:
    if url not in cache:
        cache[url] = client("GET", url, timeout=timeout, headers=headers)
    return cache[url]


def _body_text(config: Config, row, client, cache: dict, headers: dict, conn, now: str) -> str:
    if row["body_status"] == "ok" and row["body_text"]:
        return row["body_text"][: config.max_chars]
    try:
        status, payload = _get(client, cache, row["source_url"], config.timeout_seconds, headers)
        text = extract.extract_text(payload) if status == 200 else ""
    except http.HttpFailure:
        text = ""
    if len(text) >= config.min_chars:
        store.save_body(conn, row["id"], "ok", text, now)
        return text[: config.max_chars]
    store.save_body(conn, row["id"], "partial", "", now)
    return ""


def _targets_for(ready: list[dict], names: list[str]) -> list[dict]:
    if not names:
        return list(ready)
    ordered = []
    for name in names:
        ordered.extend(item for item in ready if item.get("model") == name)
    return ordered


def _goals_for_feed(goals: list[dict], feed_id: str) -> list[dict]:
    chosen = []
    for goal in goals:
        if not goal["enabled"]:
            continue
        if goal["feed_ids"] and feed_id not in goal["feed_ids"]:
            continue
        chosen.append(goal)
    return chosen


def _pending_model_goals(conn, goals: list[dict], feed_id: str, item_id: int, country: str):
    pending = []
    for goal in _goals_for_feed(goals, feed_id):
        if not store.goal_scores(goal):
            continue
        if store.reading_status(conn, goal["id"], item_id) == "ok":
            continue
        if not store.place_matches(conn, goal, country):
            continue
        pending.append(goal)
    return pending


def _model_is_on(goals: list[dict], feed_id: str) -> bool:
    return any(store.goal_scores(goal) for goal in _goals_for_feed(goals, feed_id))


_HOLD_KINDS = {"browser_list", "push"}


_BASIS_VALUES = {"happened", "threat", "none"}


def _cap_threat_score(goal_id: str, parsed: dict) -> None:
    """Keep a disaster score at 40 when the same call says the basis is a threat.

    The label comes from that score result. This does not read the reason,
    the title, or the body, and it does not add or remove topics.
    """
    raw = parsed.get("basis", "")
    basis = raw.strip() if isinstance(raw, str) else ""
    if basis not in _BASIS_VALUES:
        basis = ""
    parsed["basis"] = basis
    score = parsed.get("score")
    if goal_id != "disaster" or basis != "threat":
        return
    if isinstance(score, bool) or not isinstance(score, int) or score <= 40:
        return
    parsed["score"] = 40


def _mark_unscored(conn, goals, feed_id: str, item_id: int, country: str, now: str, reason: str):
    status = "held" if reason == "title" else "thin"
    for goal in _pending_model_goals(conn, goals, feed_id, item_id, country):
        store.save_goal_reading(
            conn,
            goal["id"],
            item_id,
            {"status": status, "error": reason, "attributes": {}},
            now,
        )


def _no_material(config, row, title: str) -> bool:
    return not _stored_body(config, row) and not lede_text(title, row["summary"] or "")


def _prefilter_verdicts(config, client, ready, title: str, goals: list[dict], ledger):
    """One short call for every interested scoring task. Not a score slot."""
    _bump(ledger, "prefilter")
    if client is None or not ready or not config.prefilter:
        return None
    lines = "\n".join(f"- {goal['id']}：{goal.get('name') or goal['id']}" for goal in goals)
    try:
        instruction = prompt_pack.load(
            "score/prefilter.md",
            {"goals": lines},
            root=config.prompt_path.parent,
        )
    except prompt_pack.PromptPackError:
        return None
    target = ready[0]
    messages = analyze.build_messages(instruction, title, title, config.max_chars)
    payload = analyze.build_payload(
        target["model"],
        messages,
        float(target.get("temperature", config.temperature)),
        int(target.get("max_tokens", config.max_tokens)),
    )
    endpoint, headers, data = model_request(target, payload)
    try:
        status, body = client(
            "POST",
            endpoint,
            timeout=int(target.get("timeout_seconds", config.model_timeout_seconds)),
            headers=headers,
            data=data,
        )
    except http.HttpFailure:
        return None
    if status != 200:
        return None
    try:
        text = analyze.content_from_response(body)
    except analyze.AnalyzeError:
        return None
    return material_gate.parse_verdicts(text, [goal["id"] for goal in goals])


def _hold_score(
    config, conn, goals, feed_id: str, identity: str, now: str, ledger, client=None, ready=None
) -> bool:
    """New articles with no body and no usable lede are not scored.

    Cohort 0 keeps the previous path. Titles with a body or a usable lede stay
    in the score queue. Titles without either get one prefilter call, or become
    thin when that call is off or fails.
    """
    row = conn.execute("SELECT * FROM items WHERE canonical_url = ?", (identity,)).fetchone()
    if row is None or int(row["text_cohort"] or 0) != 1:
        return False
    title = row["title"] or ""
    country = geo.match_country(title)
    interested = [
        goal
        for goal in _goals_for_feed(goals, feed_id)
        if store.goal_scores(goal) and store.place_matches(conn, goal, country)
    ]
    if not _no_material(config, row, title):
        return False
    if not interested:
        return False
    verdicts = None
    if config.prefilter:
        verdicts = _prefilter_verdicts(config, client, ready or [], title, interested, ledger)
    chosen = material_gate.decisions([goal["id"] for goal in interested], verdicts)
    held = False
    for goal in interested:
        status, error = chosen[goal["id"]]
        store.save_goal_reading(
            conn,
            goal["id"],
            int(row["id"]),
            {"status": status, "error": error, "attributes": {}},
            now,
        )
        held = held or status == "held"
    _bump(ledger, "score_held" if held else "score_thin")
    return True


def refresh_title_holds(config, conn, goals, now: str, born=None) -> None:
    """Do not promote older thin rows and do not call the model.

    Phrase promotion was the backfill. New titles are classified during ingest.
    """
    return


def _score_identities(
    conn,
    goals: list[dict],
    feed_id: str,
    items: list[dict],
    limit: int,
    config=None,
    now: str = "",
    ledger=None,
    client=None,
    ready=None,
):
    """Dated window items that still need a score. Tagged titles go first."""
    if limit <= 0 or not _model_is_on(goals, feed_id):
        return []
    tagged = []
    other = []
    for item in items:
        published = item.get("published_at") or item.get("source_updated_at") or ""
        if not published:
            continue
        identity = item.get("canonical_url") or ""
        if not identity:
            continue
        title = item.get("title") or ""
        country = geo.match_country(title)
        interested = [
            goal
            for goal in _goals_for_feed(goals, feed_id)
            if store.goal_scores(goal) and store.place_matches(conn, goal, country)
        ]
        if not interested:
            continue
        found = conn.execute(
            "SELECT id FROM items WHERE canonical_url = ?",
            (identity,),
        ).fetchone()
        if found is not None and not _pending_model_goals(
            conn, goals, feed_id, int(found["id"]), country
        ):
            continue
        if config is not None and _hold_score(
            config, conn, goals, feed_id, identity, now, ledger, client, ready
        ):
            continue
        has_tag = any(store.rule_topics_for_goal(conn, goal, title) for goal in interested)
        bucket = tagged if has_tag else other
        bucket.append((published, identity))
    tagged.sort(reverse=True)
    other.sort(reverse=True)
    return [identity for _published, identity in (tagged + other)[:limit]]


def _feed_article(item: dict, min_chars: int) -> str:
    """Qualified full text from the feed. A short remainder can fill an empty lede."""
    body, summary = qualified_feed_body(
        item.get("content") or "", item.get("summary") or "", min_chars
    )
    item["summary"] = summary
    return body


def _brief_identities(conn, goals, feed_id: str, skip: set[str], limit: int) -> list[str]:
    """Scored rows that can be written from text already stored."""
    if limit <= 0 or not _model_is_on(goals, feed_id):
        return []
    rows = conn.execute(
        """
        SELECT items.canonical_url AS identity,
               COALESCE(items.published_at, items.source_updated_at, '') AS stamp,
               CASE
                   WHEN COALESCE(analyses.brief_grade, '') = 'lede'
                        AND items.body_status = 'ok'
                        AND trim(COALESCE(items.body_text, '')) != ''
                   THEN 0
                   ELSE 1
               END AS rank
        FROM items
        LEFT JOIN analyses ON analyses.item_id = items.id
        WHERE items.feed_id = ?
          AND EXISTS (
              SELECT 1 FROM goal_readings
              WHERE goal_readings.item_id = items.id
                AND goal_readings.status = 'ok'
                AND typeof(goal_readings.score) = 'integer'
          )
          AND (
              (
                  COALESCE(analyses.brief_grade, '') = 'lede'
                  AND items.body_status = 'ok'
                  AND trim(COALESCE(items.body_text, '')) != ''
              )
              OR analyses.item_id IS NULL
              OR analyses.status != 'ok'
              OR trim(COALESCE(analyses.title_zh, '')) = ''
          )
        ORDER BY rank, stamp DESC
        """,
        (feed_id,),
    ).fetchall()
    chosen = []
    for row in rows:
        identity = row["identity"] or ""
        if not identity or identity in skip:
            continue
        chosen.append(identity)
        if len(chosen) >= limit:
            break
    return chosen


def _page_identities(conn, goals, feed_id: str, skip: set[str], limit: int) -> list[str]:
    """Lede rows whose article page has not been opened yet."""
    if limit <= 0 or not _model_is_on(goals, feed_id):
        return []
    rows = conn.execute(
        """
        SELECT items.canonical_url AS identity
        FROM items
        JOIN analyses ON analyses.item_id = items.id
        WHERE items.feed_id = ?
          AND analyses.brief_grade = 'lede'
          AND items.body_status = 'missing'
          AND EXISTS (
              SELECT 1 FROM goal_readings
              WHERE goal_readings.item_id = items.id
                AND goal_readings.status = 'ok'
                AND typeof(goal_readings.score) = 'integer'
          )
        ORDER BY COALESCE(items.published_at, items.source_updated_at, '') DESC
        """,
        (feed_id,),
    ).fetchall()
    chosen = []
    for row in rows:
        identity = row["identity"] or ""
        if not identity or identity in skip:
            continue
        chosen.append(identity)
        if len(chosen) >= limit:
            break
    return chosen


def _selected_feeds(config: Config, goals: list[dict], only_feed_ids: set[str] | None):
    enabled = [goal for goal in goals if goal["enabled"]]
    if not enabled or any(not goal["feed_ids"] for goal in enabled):
        allowed = None
    else:
        allowed = set()
        for goal in enabled:
            allowed.update(goal["feed_ids"])
    selected = [
        feed
        for feed in config.feeds
        if feed.enabled and (allowed is None or feed.id in allowed)
    ]
    if only_feed_ids is not None:
        selected = [feed for feed in selected if feed.id in only_feed_ids]
    return selected


def _ask_model(config, prompt, title, content, client, targets, parse, ledger=None):
    """One request loop. parse reads either the whole reply or one stage."""
    messages = analyze.build_messages(prompt, title, content, config.max_chars)
    last_error = "no model"
    call = _Call(prompt, title, content, list(targets), parse)
    budget = None if ledger is None else ledger.budget
    for target in targets:
        model = target["model"]
        attempts = int(target.get("retry_limit", config.retry_limit)) + 1
        temperature = float(target.get("temperature", config.temperature))
        max_tokens = int(target.get("max_tokens", config.max_tokens))
        model_timeout = int(target.get("timeout_seconds", config.model_timeout_seconds))
        prompt_digest = analyze.prompt_hash(messages)
        spec_digest = analyze.model_spec_hash(
            model=model,
            subscription_id=str(target.get("id") or ""),
            timeout_seconds=model_timeout,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        for attempt in range(attempts):
            if budget is not None and not budget.can_send():
                budget.skip(1)
                _bump(ledger, "model_budget")
                return _attach_hashes(
                    call, {"status": "failed", "error": last_error, "attributes": {}}
                )
            payload = analyze.build_payload(model, messages, temperature, max_tokens)
            endpoint, headers, data = model_request(target, payload)
            _remember_hash(call, {"prompt_hash": prompt_digest, "model_spec_hash": spec_digest})
            if budget is not None:
                budget.consume(1)
                _report(
                    getattr(ledger, "progress", None),
                    model_calls_used=budget.used,
                    model_calls_cap=budget.cap,
                )
            try:
                status, body = client(
                    "POST",
                    endpoint,
                    timeout=model_timeout,
                    headers=headers,
                    data=data,
                )
            except http.HttpFailure as exc:
                last_error = str(exc)
                if attempt + 1 < attempts:
                    continue
                break
            if status == 429 and attempt + 1 < attempts:
                last_error = "HTTP 429"
                continue
            if status != 200:
                last_error = f"HTTP {status}"
                break
            try:
                parsed = parse(analyze.content_from_response(body))
            except analyze.AnalyzeError as exc:
                last_error = str(exc)
                break
            parsed["model"] = model
            parsed["status"] = "ok"
            return _attach_hashes(call, parsed)
    return _attach_hashes(call, {"status": "failed", "error": last_error, "attributes": {}})


def _factory_text(config, name: str) -> str:
    path = config.prompt_path.parent / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"prompt is missing: {name}")
    return path.read_text(encoding="utf-8")


def _score_appendix(config, goal: dict) -> str:
    text = (goal.get("score_prompt") or "").strip()
    if text:
        return text
    path = config.prompt_path.parent / "score" / f"appendix-{goal.get('id')}.md"
    if path.is_file():
        return prompt_pack.without_header_comment(path.read_text(encoding="utf-8"))
    return ""


def _wording_terms(config) -> list[str]:
    path = config.prompt_path.parent / "write" / "wording.md"
    if not path.is_file():
        return []
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.strip()
        if not word or word.startswith("#"):
            continue
        terms.append(word)
    return terms


def _mend_wording(config, client, ready, parsed: dict, ledger) -> dict:
    """Replace listed wording only. A failed call keeps the original text."""
    if not config.mend_wording or client is None or not ready:
        return parsed
    title = parsed.get("title_zh") or ""
    summary = parsed.get("summary_zh") or ""
    hits = [word for word in _wording_terms(config) if word in title or word in summary]
    if not hits:
        return parsed
    _bump(ledger, "mend")
    try:
        instruction = prompt_pack.load(
            "write/mend-wording.md",
            {"hits": "、".join(hits)},
            root=config.prompt_path.parent,
        )
    except prompt_pack.PromptPackError:
        return parsed
    target = ready[0]
    messages = analyze.build_messages(instruction, title, summary, config.max_chars)
    payload = analyze.build_payload(
        target["model"],
        messages,
        float(target.get("temperature", config.temperature)),
        int(target.get("max_tokens", config.max_tokens)),
    )
    endpoint, headers, data = model_request(target, payload)
    try:
        status, body = client(
            "POST",
            endpoint,
            timeout=int(target.get("timeout_seconds", config.model_timeout_seconds)),
            headers=headers,
            data=data,
        )
    except http.HttpFailure:
        return parsed
    if status != 200:
        return parsed
    try:
        repaired = analyze.parse_mend_text(analyze.content_from_response(body))
    except analyze.AnalyzeError:
        return parsed
    parsed["title_zh"] = repaired["title_zh"]
    parsed["summary_zh"] = repaired["summary_zh"]
    return parsed


def _below_brief_floor(config, conn, goals, feed_id: str, item_id: int) -> bool:
    floor = int(config.brief_min_score or 0)
    if floor <= 0:
        return False
    covering = [
        goal["id"]
        for goal in _goals_for_feed(goals, feed_id)
        if goal.get("enabled", True)
    ]
    if not covering:
        return True
    marks = ",".join("?" for _ in covering)
    row = conn.execute(
        f"""
        SELECT MAX(score) AS best
        FROM goal_readings
        WHERE item_id = ? AND goal_id IN ({marks}) AND typeof(score) = 'integer'
        """,
        (item_id, *covering),
    ).fetchone()
    best = None if row is None else row["best"]
    return best is None or int(best) < floor


def _has_translation(conn, item_id: int) -> bool:
    row = conn.execute(
        "SELECT status, title_zh FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    return row is not None and row["status"] == "ok" and bool((row["title_zh"] or "").strip())


def _brief_grade(conn, item_id: int) -> str:
    row = conn.execute(
        "SELECT brief_grade FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    return "" if row is None else (row["brief_grade"] or "")


def _translate_once(
    config, conn, item_id, title, content, client, ready, now, grade: str, ledger=None
) -> bool:
    current = _brief_grade(conn, item_id)
    if current == "body":
        return True
    if _has_translation(conn, item_id) and not (current == "lede" and grade == "body"):
        return True
    instruction = analyze.translation_instruction(
        _factory_text(config, "translate"),
        _factory_text(config, "brief"),
        grade,
    )
    parsed = _ask_model(
        config,
        instruction,
        title,
        content,
        client,
        ready,
        lambda text: analyze.parse_translation_text(text, require_summary=grade != "title"),
        ledger,
    )
    if parsed.get("status") != "ok":
        _bump(ledger, "translate_failed")
        return False
    if grade == "title":
        parsed["summary_zh"] = ""
        parsed["summary_en"] = ""
        parsed["brief_grade"] = ""
    else:
        parsed["brief_grade"] = grade
    parsed = _mend_wording(config, client, ready, parsed, ledger)
    store.save_translation(conn, item_id, parsed, now)
    _bump(ledger, "translate_ok")
    if ledger is not None:
        _slog(
            ledger.logs,
            "poll_translate",
            ledger.retention,
            item_id=item_id,
            status="ok",
            prompt_hash=parsed.get("prompt_hash"),
            model_spec_hash=parsed.get("model_spec_hash"),
        )
    return True


def _has_scored_reading(conn, item_id: int) -> bool:
    rows = conn.execute(
        "SELECT score FROM goal_readings WHERE item_id = ? AND status = 'ok'",
        (item_id,),
    ).fetchall()
    return any(isinstance(row["score"], int) and not isinstance(row["score"], bool) for row in rows)


@dataclass
class _Call:
    prompt: str
    title: str
    content: str
    targets: list
    parse: object
    target_index: int = 0
    attempt: int = 0
    last_error: str = "no model"
    prompt_hashes: list = None
    spec_hashes: list = None
    seen_hashes: set = None
    terminal: bool = False

    def __post_init__(self):
        if self.prompt_hashes is None:
            self.prompt_hashes = []
        if self.spec_hashes is None:
            self.spec_hashes = []
        if self.seen_hashes is None:
            self.seen_hashes = set()

    def hash_fields(self) -> dict:
        return {
            "prompt_hash": ",".join(self.prompt_hashes),
            "model_spec_hash": ",".join(self.spec_hashes),
        }


@dataclass
class _Job:
    identity: str
    feed_id: str
    item_id: int
    title: str
    summary: str
    body: str
    pending: list
    call: _Call | None = None
    call_kind: str = ""
    write_grade: str = ""
    done: bool = False
    keep_titles: bool = False


def _stored_body(config, row) -> str:
    if row["body_status"] == "ok" and row["body_text"]:
        return row["body_text"][: config.max_chars]
    return ""


def _call_spec(config, call: _Call) -> dict:
    target = call.targets[call.target_index]
    messages = analyze.build_messages(call.prompt, call.title, call.content, config.max_chars)
    model = target["model"]
    timeout = int(target.get("timeout_seconds", config.model_timeout_seconds))
    max_tokens = int(target.get("max_tokens", config.max_tokens))
    temperature = float(target.get("temperature", config.temperature))
    endpoint, headers, data = model_request(
        target, analyze.build_payload(model, messages, temperature, max_tokens)
    )
    return {
        "endpoint": endpoint,
        "headers": headers,
        "data": data,
        "timeout": timeout,
        "attempts": int(target.get("retry_limit", config.retry_limit)) + 1,
        "model": model,
        "prompt_hash": analyze.prompt_hash(messages),
        "model_spec_hash": analyze.model_spec_hash(
            model=model,
            subscription_id=str(target.get("id") or ""),
            timeout_seconds=timeout,
            max_tokens=max_tokens,
            temperature=temperature,
        ),
    }


def _remember_hash(call: _Call, spec: dict) -> None:
    key = (spec.get("prompt_hash") or "", spec.get("model_spec_hash") or "")
    if not key[0] and not key[1]:
        return
    if key in call.seen_hashes:
        return
    call.seen_hashes.add(key)
    if key[0]:
        call.prompt_hashes.append(key[0])
    if key[1]:
        call.spec_hashes.append(key[1])


def _attach_hashes(call: _Call | None, parsed: dict) -> dict:
    if call is not None:
        parsed.update(call.hash_fields())
    return parsed


def _consume_attempt(call: _Call, spec: dict, outcome):
    """Finish this logical request, or return None to send the call again."""
    attempts = spec["attempts"]
    if isinstance(outcome, http.HttpFailure):
        call.last_error = str(outcome)
        if call.attempt + 1 < attempts:
            call.attempt += 1
            return None
        nxt = _next_model(call)
        return None if nxt is None else _attach_hashes(call, nxt)
    status, body = outcome
    if status == 429 and call.attempt + 1 < attempts:
        call.last_error = "HTTP 429"
        call.attempt += 1
        return None
    if status != 200:
        call.last_error = f"HTTP {status}"
        nxt = _next_model(call)
        return None if nxt is None else _attach_hashes(call, nxt)
    try:
        parsed = call.parse(analyze.content_from_response(body))
    except analyze.AnalyzeError as exc:
        call.last_error = str(exc)
        call.terminal = True
        nxt = _next_model(call)
        return None if nxt is None else _attach_hashes(call, nxt)
    parsed["model"] = spec["model"]
    parsed["status"] = "ok"
    return _attach_hashes(call, parsed)


def _next_model(call: _Call):
    call.target_index += 1
    call.attempt = 0
    if call.target_index >= len(call.targets):
        return {
            "status": "failed",
            "error": call.last_error,
            "attributes": {},
            "terminal": call.terminal,
        }
    return None


def _post_specs(client, specs: list[dict], workers: int) -> list:
    def send(spec: dict):
        try:
            return client(
                "POST",
                spec["endpoint"],
                timeout=spec["timeout"],
                headers=spec["headers"],
                data=spec["data"],
            )
        except http.HttpFailure as exc:
            return exc

    if workers <= 1 or len(specs) <= 1:
        return [send(spec) for spec in specs]
    with ThreadPoolExecutor(max_workers=min(workers, len(specs))) as pool:
        return list(pool.map(send, specs))


def _score_call(config, goal, allowed, title, content, ready, tags) -> _Call | None:
    names = store.goal_model_names(goal.get("score_model"))
    targets = _targets_for(ready, names)
    if not targets:
        return None
    prompt_text = _score_appendix(config, goal)
    one_class = goal.get("id") == "pv"
    instruction = analyze.stage_instruction(
        prompt_text, "score", tags, topic_choice="one" if one_class else ""
    )
    allowed_tags = set(allowed)

    def parse(text: str):
        parsed = analyze.parse_stage_text(text, "score", allowed_tags=allowed_tags)
        if one_class:
            parsed["topics"] = analyze.require_single_leaf(parsed["topics"], allowed_tags, parent="pv")
        return parsed

    return _Call(instruction, title, content[: config.max_chars], targets, parse)


def _write_call(config, title, content, ready, grade: str) -> _Call:
    instruction = analyze.translation_instruction(
        _factory_text(config, "translate"),
        _factory_text(config, "brief"),
        grade,
    )

    def parse(text: str):
        return analyze.parse_translation_text(text, require_summary=False)

    return _Call(instruction, title, content[: config.max_chars], list(ready), parse)


def _bump(ledger, bucket: str, n: int = 1) -> None:
    if ledger is None or n <= 0:
        return
    ledger.accounts[bucket] = ledger.accounts.get(bucket, 0) + n


def _arm_job(config, conn, job: _Job, ready, topic_rows, now: str, ledger=None) -> None:
    if job.call_kind == "translate":
        if job.call is not None or job.done:
            return
        if not ready:
            job.done = True
            return
        if job.write_grade == "body" and job.body:
            content = job.body
        elif job.write_grade == "lede":
            content = lede_text(job.title, job.summary) or job.title
        else:
            content = job.title
        job.call = _write_call(config, job.title, content, ready, job.write_grade or "title")
        return
    if job.pending:
        if not ready:
            store.save_analysis(
                conn, job.item_id, {"status": "unconfigured", "attributes": {}}, now
            )
            for goal in job.pending:
                store.save_goal_reading(
                    conn, goal["id"], job.item_id, {"status": "unconfigured"}, now
                )
                _bump(ledger, "model_unconfigured")
            job.pending = []
            job.done = True
            return
        goal = job.pending[0]
        content = job.body or job.summary
        allowed = store.topic_ids_for_goal(conn, goal)
        tags = [tag for tag in topic_rows if tag["id"] in set(allowed)]
        call = _score_call(config, goal, allowed, job.title, content, ready, tags)
        if call is None:
            store.save_goal_reading(
                conn,
                goal["id"],
                job.item_id,
                {"status": "failed", "error": "找不到模型", "attributes": {}},
                now,
            )
            job.pending = job.pending[1:]
            _arm_job(config, conn, job, ready, topic_rows, now, ledger)
            return
        job.call = call
        job.call_kind = "score"
        return
    job.done = True


def _apply_job(
    config, conn, job: _Job, parsed: dict, ready, topic_rows, now: str, ledger=None
) -> None:
    job.call = None
    if job.call_kind == "score":
        goal = job.pending[0]
        score_in = parsed.get("score")
        _cap_threat_score(goal["id"], parsed)
        store.save_goal_reading(conn, goal["id"], job.item_id, parsed, now)
        if parsed.get("status") == "ok":
            _bump(ledger, "model_ok")
            _bump(ledger, "model_ok_body" if job.body else "model_ok_summary")
        elif parsed.get("status") == "unconfigured":
            _bump(ledger, "model_unconfigured")
        else:
            _bump(ledger, "model_failed")
        if ledger is not None:
            _slog(
                ledger.logs,
                "poll_score",
                ledger.retention,
                goal_id=goal["id"],
                item_id=job.item_id,
                status=parsed.get("status"),
                score_in=score_in,
                score_out=parsed.get("score"),
                basis=parsed.get("basis") or "",
                prompt_hash=parsed.get("prompt_hash"),
                model_spec_hash=parsed.get("model_spec_hash"),
            )
        job.pending = job.pending[1:]
        job.call_kind = ""
        _arm_job(config, conn, job, ready, topic_rows, now, ledger)
        return
    if parsed.get("status") == "ok" and (parsed.get("title_zh") or "").strip() and (
        parsed.get("title_en") or ""
    ).strip():
        if job.keep_titles:
            summaries = (parsed.get("summary_zh") or "").strip() and (
                parsed.get("summary_en") or ""
            ).strip()
            if not summaries:
                _bump(ledger, "translate_failed")
                return
            parsed["brief_grade"] = "body"
            parsed["text_state"] = "ok"
            if store.save_translation(conn, job.item_id, parsed, now, keep_titles=True):
                _bump(ledger, "translate_ok")
                _bump(ledger, "text_with_brief")
            else:
                _bump(ledger, "translate_failed")
            return
        needs_brief = job.write_grade in {"lede", "body"}
        summaries = (parsed.get("summary_zh") or "").strip() and (
            parsed.get("summary_en") or ""
        ).strip()
        if job.write_grade == "title" or not needs_brief:
            parsed["summary_zh"] = ""
            parsed["summary_en"] = ""
            parsed["brief_grade"] = ""
            parsed["text_state"] = "title" if job.write_grade == "title" else "ok"
        elif summaries:
            parsed["brief_grade"] = job.write_grade
            parsed["text_state"] = "ok"
        else:
            parsed["summary_zh"] = ""
            parsed["summary_en"] = ""
            parsed["brief_grade"] = ""
            parsed["text_state"] = "stopped"
        store.save_translation(conn, job.item_id, parsed, now)
        _bump(ledger, "translate_ok")
        if parsed.get("text_state") == "ok" and needs_brief:
            _bump(ledger, "text_with_brief")
        elif parsed.get("text_state") == "title":
            _bump(ledger, "text_title_only")
    else:
        error = str(parsed.get("error") or "")
        if parsed.get("terminal"):
            store.mark_text_stopped(conn, job.item_id, now, error)
        else:
            store.mark_text_state(conn, job.item_id, now, "failed", error)
        _bump(ledger, "translate_failed")
    if ledger is not None:
        _slog(
            ledger.logs,
            "poll_translate",
            ledger.retention,
            item_id=job.item_id,
            status=parsed.get("status"),
            prompt_hash=parsed.get("prompt_hash"),
            model_spec_hash=parsed.get("model_spec_hash"),
        )
    job.done = True


def _load_job(config, conn, goals, feed_id: str, identity: str) -> _Job | None:
    row = conn.execute("SELECT * FROM items WHERE canonical_url = ?", (identity,)).fetchone()
    if row is None:
        return None
    title = row["title"] or ""
    country = geo.match_country(title)
    return _Job(
        identity=identity,
        feed_id=feed_id,
        item_id=int(row["id"]),
        title=title,
        summary=row["summary"] or "",
        body=_stored_body(config, row),
        pending=_pending_model_goals(conn, goals, feed_id, int(row["id"]), country),
    )


def _run_model_jobs(
    config, conn, jobs: list[_Job], client, ready, topic_rows, now, progress,
    should_stop, ledger=None
) -> bool:
    """Send model requests model_concurrency at a time. Saves stay on this thread."""
    queued = list(jobs)
    active: list[_Job] = []
    finished = 0
    workers = config.model_concurrency
    budget = None if ledger is None else ledger.budget
    while queued or active:
        if _stopped(should_stop) and not active:
            return True
        if budget is not None and not budget.can_send():
            leftover = len(queued) + sum(1 for job in active if job.call is not None)
            budget.skip(leftover)
            _bump(ledger, "model_budget", leftover)
            if ledger is not None:
                _slog(
                    ledger.logs,
                    "poll_budget_stop",
                    ledger.retention,
                    used=budget.used,
                    cap=budget.cap,
                    skipped=budget.stopped,
                )
            return False
        while queued and len(active) < workers:
            if _stopped(should_stop):
                return True
            job = queued.pop(0)
            _arm_job(config, conn, job, ready, topic_rows, now, ledger)
            if job.done:
                finished += 1
                _report(
                    progress,
                    phase="item",
                    item_index=finished,
                    item_total=len(jobs),
                    step="解析",
                    model_calls_used=0 if budget is None else budget.used,
                    model_calls_cap=0 if budget is None else budget.cap,
                )
                continue
            active.append(job)
        if not active:
            break
        flying = [job for job in active if job.call is not None]
        if budget is not None:
            allowed = budget.remaining()
            if allowed == 0:
                budget.skip(len(flying) + len(queued))
                _bump(ledger, "model_budget", len(flying) + len(queued))
                return False
            if allowed is not None and allowed < len(flying):
                skipped = flying[allowed:]
                flying = flying[:allowed]
                budget.skip(len(skipped) + len(queued))
                _bump(ledger, "model_budget", len(skipped) + len(queued))
                queued = []
        specs = [_call_spec(config, job.call) for job in flying]
        for job, spec in zip(flying, specs):
            _remember_hash(job.call, spec)
        if budget is not None:
            budget.consume(len(specs))
            _report(
                progress,
                model_calls_used=budget.used,
                model_calls_cap=budget.cap,
            )
        outcomes = _post_specs(client, specs, workers)
        nxt: list[_Job] = []
        sent_ids = {id(job) for job in flying}
        for job, outcome, spec in zip(flying, outcomes, specs):
            parsed = _consume_attempt(job.call, spec, outcome)
            if parsed is None:
                nxt.append(job)
                continue
            _apply_job(config, conn, job, parsed, ready, topic_rows, now, ledger)
            if job.done:
                finished += 1
                _report(
                    progress,
                    phase="item",
                    item_index=finished,
                    item_total=len(jobs),
                    step="解析",
                    model_calls_used=0 if budget is None else budget.used,
                    model_calls_cap=0 if budget is None else budget.cap,
                )
            else:
                nxt.append(job)
        for job in active:
            if id(job) not in sent_ids and job.call is not None:
                job.call = None
                job.done = True
        active = nxt
        if budget is not None and not budget.can_send() and not active:
            return False
        if _stopped(should_stop):
            return True
    return False


def _open_ready_pages(
    config, conn, pages, client, cache, headers, ready, now, progress, should_stop, ledger=None
):
    """Open a lede page once. A partial body is not opened again."""
    budget = None if ledger is None else ledger.budget
    for index, (feed_id, identity) in enumerate(pages, start=1):
        if _stopped(should_stop):
            return True
        if budget is not None and not budget.can_send():
            remain = len(pages) - index + 1
            budget.skip(remain)
            _bump(ledger, "model_budget", remain)
            _slog(
                ledger.logs,
                "poll_budget_stop",
                ledger.retention,
                used=budget.used,
                cap=budget.cap,
                skipped=budget.stopped,
                step="open_lede",
            )
            return False
        row = conn.execute("SELECT * FROM items WHERE canonical_url = ?", (identity,)).fetchone()
        item_id = 0 if row is None else int(row["id"])
        if row is None or row["body_status"] != "missing" or _brief_grade(conn, item_id) != "lede":
            continue
        _report(progress, phase="item", feed_id=feed_id, item_index=index, step="读取正文")
        body = _body_text(config, row, client, cache, headers, conn, now)
        if body and ready:
            _translate_once(
                config, conn, item_id, row["title"] or "", body, client, ready, now, "body", ledger
            )
    return False


def _fetch_feed(client, feed, config, headers):
    try:
        status, payload = client(
            "GET", feed.url, timeout=config.timeout_seconds, headers=headers
        )
        return feed, status, payload, None
    except http.HttpFailure as exc:
        return feed, 0, b"", exc


def _fetch_batch(client, batch, config, headers) -> list:
    if len(batch) <= 1:
        return [_fetch_feed(client, feed, config, headers) for feed in batch]
    workers = min(config.feed_concurrency, len(batch))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda feed: _fetch_feed(client, feed, config, headers), batch))


def _gate_blocks(conn, goals, feed_id: str, item: dict) -> bool:
    """Skip a new item when every task on this feed requires a qualifying term."""
    owners = [
        goal
        for goal in goals
        if goal.get("enabled") and feed_id in (goal.get("feed_ids") or [])
    ]
    if not owners or any(not goal.get("qualify_terms") for goal in owners):
        return False
    blob = "\n".join(
        [
            item.get("title") or "",
            item.get("summary") or "",
            item.get("content") or "",
        ]
    )
    if any(text_hits(blob, goal.get("qualify_terms") or []) for goal in owners):
        return False
    found = conn.execute(
        "SELECT 1 FROM items WHERE canonical_url = ?",
        (item.get("canonical_url") or "",),
    ).fetchone()
    return found is None


def _note_fresh_body(conn, item_id: int, fresh_bodies) -> None:
    """Remember a body that just became ok on a row that already has a title."""
    if fresh_bodies is None:
        return
    row = conn.execute(
        """
        SELECT items.text_cohort, analyses.status, analyses.title_zh,
               analyses.brief_grade, analyses.text_state
        FROM items
        LEFT JOIN analyses ON analyses.item_id = items.id
        WHERE items.id = ?
        """,
        (item_id,),
    ).fetchone()
    if row is None or int(row["text_cohort"] or 0) != 1:
        return
    if row["status"] != "ok" or not (row["title_zh"] or "").strip():
        return
    if (row["text_state"] or "") == "stopped":
        return
    grade = row["brief_grade"] or ""
    if grade == "body" or grade not in {"", "title", "lede"}:
        return
    fresh_bodies.add(int(item_id))


def _store_feed_items(
    config, conn, feed, items, goals, now: str, fresh_bodies=None, born=None
) -> None:
    skipped = 0
    sections = 0
    for item in items:
        item["feed_id"] = feed.id
        if is_section_page(item.get("title") or ""):
            sections += 1
            _log(
                config.logs,
                f"{now} section skip {item.get('title') or ''} {item.get('canonical_url') or ''}",
                config.retention_days,
            )
            continue
        if _gate_blocks(conn, goals, feed.id, item):
            skipped += 1
            _log(
                config.logs,
                f"{now} gate skip {item.get('title') or ''} {item.get('canonical_url') or ''}",
                config.retention_days,
            )
            continue
        previous = conn.execute(
            "SELECT id FROM items WHERE canonical_url = ?",
            (item.get("canonical_url") or "",),
        ).fetchone()
        if previous is not None:
            continue
        feed_body = _feed_article(item, config.min_chars)
        item_id = store.upsert_item(conn, item, now)
        if born is not None:
            born.add(int(item_id))
        if feed_body:
            store.save_body(conn, item_id, "ok", feed_body, now, "feed")
            _note_fresh_body(conn, item_id, fresh_bodies)
        country = geo.match_country(item.get("title") or "")
        store.assign_country(conn, item_id, country, now)
        for goal in _goals_for_feed(goals, feed.id):
            if store.reading_status(conn, goal["id"], item_id) == "ok":
                continue
            if not store.place_matches(conn, goal, country):
                continue
            store.save_rule_reading(
                conn,
                goal["id"],
                item_id,
                store.rule_topics_for_goal(conn, goal, item.get("title") or ""),
                now,
            )
    if sections:
        _log(
            config.logs,
            f"{now} {feed.id} section skipped {sections}",
            config.retention_days,
        )
    if skipped:
        _log(
            config.logs,
            f"{now} {feed.id} gate skipped {skipped}",
            config.retention_days,
        )


def _ingest_feeds(
    config, conn, selected, client, headers, goals, run_id, now, failed, progress,
    should_stop, ledger=None, fresh_bodies=None, born=None
) -> bool:
    size = max(1, config.feed_concurrency)
    total = len(selected)
    cursor = 0
    for start in range(0, total, size):
        if _stopped(should_stop):
            return True
        window = selected[start : start + size]
        held = [feed for feed in window if feed.kind in _HOLD_KINDS]
        batch = [feed for feed in window if feed.kind not in _HOLD_KINDS]
        for feed in held:
            cursor += 1
            note = (
                "浏览器列表仍关闭"
                if feed.kind == "browser_list"
                else "外部推送不在轮询里打开页面"
            )
            store.record_feed(conn, run_id, feed.id, "ok", note, 0, "empty")
            _log(config.logs, f"{now} {feed.id} {note}", config.retention_days)
        fetched = _fetch_batch(client, batch, config, headers)
        for feed, status, payload, error in fetched:
            cursor += 1
            _report(
                progress,
                phase="feed",
                feed_id=feed.id,
                feed_name=feed.name,
                feed_index=cursor,
                feed_total=total,
                item_index=0,
                item_total=0,
                step="拉取订阅",
            )
            if error is not None or status != 200:
                message = str(error) if error is not None else f"HTTP {status}"
                error_class = _classify_feed_error(error, status)
                store.record_feed(conn, run_id, feed.id, "failed", message, 0, error_class)
                failed.append({"id": feed.id, "name": feed.name, "error": message})
                if ledger is not None:
                    _bump(ledger, f"feed_{error_class}")
                _slog(
                    config.logs,
                    "poll_feed",
                    config.retention_days,
                    feed_id=feed.id,
                    status="failed",
                    error_class=error_class,
                )
                _log(config.logs, f"{now} {feed.id} failed {message}", config.retention_days)
                continue
            try:
                source = get_source(feed.kind)
                items = _newest(
                    source.parse(payload, feed.url, feed), config.max_items_per_feed
                )
            except (UnknownSource, ValueError) as exc:
                store.record_feed(conn, run_id, feed.id, "failed", str(exc), 0, "parse")
                failed.append({"id": feed.id, "name": feed.name, "error": str(exc)})
                if ledger is not None:
                    _bump(ledger, "feed_parse")
                _slog(
                    config.logs,
                    "poll_feed",
                    config.retention_days,
                    feed_id=feed.id,
                    status="failed",
                    error_class="parse",
                )
                _log(config.logs, f"{now} {feed.id} failed {exc}", config.retention_days)
                continue
            undated = sum(1 for item in items if not (item.get("published_at") or "").strip())
            if ledger is not None and undated:
                ledger.undated += undated
                _bump(ledger, "items_undated", undated)
            _store_feed_items(config, conn, feed, items, goals, now, fresh_bodies, born)
            for item_index, item in enumerate(items, start=1):
                _report(
                    progress,
                    phase="item",
                    feed_id=feed.id,
                    feed_name=feed.name,
                    feed_index=cursor,
                    feed_total=total,
                    item_index=item_index,
                    item_total=len(items),
                    step="规则主题",
                )
            if items:
                store.record_feed(conn, run_id, feed.id, "ok", "", len(items), "ok")
                if ledger is not None:
                    _bump(ledger, "feed_ok")
            else:
                store.record_feed(conn, run_id, feed.id, "ok", "", 0, "empty")
                if ledger is not None:
                    _bump(ledger, "feed_empty")
            _slog(
                config.logs,
                "poll_feed",
                config.retention_days,
                feed_id=feed.id,
                status="ok",
                error_class="ok" if items else "empty",
                item_count=len(items),
                undated=undated,
            )
            _log(config.logs, f"{now} {feed.id} ok {len(items)}", config.retention_days)
            _report(
                progress,
                phase="feed",
                feed_id=feed.id,
                feed_name=feed.name,
                feed_index=cursor,
                feed_total=total,
                item_index=len(items),
                item_total=len(items),
                step="已完成这个源",
            )
    return False


def _exchange_article(client, source_url: str, config, headers) -> tuple[str, str]:
    """Ask Google for the publisher URL. Outcome is ready, empty, or failed.

    The article shell is read only for its timestamp and signature. It is not
    stored as the body.
    """
    try:
        status, payload = client(
            "GET", source_url, timeout=config.timeout_seconds, headers=headers
        )
    except http.HttpFailure:
        return "", "failed"
    if status != 200:
        return "", "failed"
    timestamp, signature = google_stamp(payload.decode("utf-8", "replace"))
    if not timestamp:
        return "", "failed"
    article_id = urlsplit(source_url).path.rstrip("/").rsplit("/", 1)[-1]
    post_headers = dict(headers)
    post_headers["Content-Type"] = "application/x-www-form-urlencoded;charset=UTF-8"
    post_headers["Referer"] = "https://news.google.com/"
    try:
        status, payload = client(
            "POST",
            GOOGLE_BATCH_URL,
            timeout=config.timeout_seconds,
            headers=post_headers,
            data=google_batch_body(article_id, timestamp, signature),
        )
    except http.HttpFailure:
        return "", "failed"
    if status != 200:
        return "", "failed"
    found, mark = batch_article(payload)
    if mark == "broken":
        return "", "failed"
    if mark == "ready":
        return found, "ready"
    return "", "empty"


def _store_page(
    config, conn, client, headers, now, item_id: int, target: str, streaks, paused, fresh_bodies=None
) -> None:
    host = urlsplit(target).netloc.lower()
    if host in paused:
        return
    previous = conn.execute(
        "SELECT body_status FROM items WHERE id = ?", (item_id,)
    ).fetchone()
    previous_status = "" if previous is None else (previous["body_status"] or "")
    landed: list[str] = []
    try:
        status, payload = client(
            "GET", target, timeout=config.timeout_seconds, headers=headers, landed=landed
        )
    except http.HttpFailure:
        status, payload = 0, b""
    if short_link(target):
        article = publisher_landing(landed[-1] if landed else "")
        if not article:
            store.save_publisher(conn, item_id, "short", target)
            return
        store.save_publisher(conn, item_id, "ready", article)
        target = article
        host = urlsplit(target).netloc.lower()
        if host in paused:
            return
    if status in {401, 403, 451}:
        store.save_body(conn, item_id, "blocked", "", now, "")
        streaks[host] = streaks.get(host, 0) + 1
    elif status != 200:
        store.save_body(conn, item_id, "request_failed", "", now, "")
        streaks[host] = streaks.get(host, 0) + 1
    else:
        found, via, text = extract.page_text(payload, config.min_chars)
        if found == "ok":
            store.add_page_assets(conn, item_id, extract.page_assets(payload, target))
            store.save_body(conn, item_id, "ok", text[: config.max_chars], now, via)
            if previous_status != "ok":
                _note_fresh_body(conn, item_id, fresh_bodies)
            streaks[host] = 0
        elif found == "menu":
            store.save_body(conn, item_id, "menu", "", now, "")
            streaks[host] = 0
        else:
            store.save_body(conn, item_id, "short", "", now, "")
            streaks[host] = 0
    if streaks.get(host, 0) >= 3:
        paused.add(host)
        _log(config.logs, f"{now} fetch pause {host}", config.retention_days)


def _fetch_open_pages(
    config, conn, selected, client, headers, now, fresh_bodies=None, born=None
) -> None:
    """One page fetch for a new article that the feed did not already fill.

    This is not a model call. A host that fails three times in a row is left
    alone for the rest of the run. A later ingest does not reopen an old
    request_failed row. A short page, a menu, or a block is not collapsed
    into an empty partial. A Google News article link is resolved to the
    publisher URL first. The shell page is not stored as the body. Each feed
    opens at most max_items_per_feed pages this run. That cap is not the
    score cap. A born set limits the fetch to items inserted by this ingest.
    """
    if born is not None and not born:
        return
    feed_ids = [feed.id for feed in selected if getattr(feed, "open_page", False)]
    if not feed_ids:
        return
    limit = int(getattr(config, "max_items_per_feed", 0) or 0)
    if limit <= 0:
        return
    marks = ",".join("?" for _ in feed_ids)
    params: list = list(feed_ids)
    born_sql = ""
    status_sql = "items.body_status IN ('missing', 'request_failed')"
    if born is not None:
        born_sql = " AND items.id IN (" + ",".join("?" for _ in born) + ")"
        params.extend(int(item_id) for item_id in born)
        status_sql = "items.body_status = 'missing'"
    rows = conn.execute(
        f"""
        SELECT items.* FROM items
        JOIN feeds ON feeds.id = items.feed_id
        WHERE items.feed_id IN ({marks})
          AND feeds.open_page = 1
          AND items.text_cohort = 1
          AND {status_sql}
          {born_sql}
        ORDER BY COALESCE(items.published_at, '') DESC, items.id DESC
        """,
        tuple(params),
    ).fetchall()
    picked = []
    seen: dict[str, int] = {}
    for row in rows:
        count = seen.get(row["feed_id"], 0)
        if count >= limit:
            continue
        seen[row["feed_id"]] = count + 1
        picked.append(row)
    rows = picked
    streaks: dict[str, int] = {}
    paused: set[str] = set()
    decode_fails = 0
    decode_paused = False
    for row in rows:
        source = row["source_url"] or ""
        if not source:
            continue
        target = article_url(source)
        if not target and google_article(source):
            if decode_paused:
                continue
            target, mark = _exchange_article(client, source, config, headers)
            if mark == "failed":
                store.save_publisher(conn, row["id"], "failed", "")
                decode_fails += 1
                if decode_fails >= 3:
                    decode_paused = True
                    _log(config.logs, f"{now} fetch pause google-decode", config.retention_days)
                continue
            decode_fails = 0
            if mark == "empty" or not target:
                store.save_publisher(conn, row["id"], "empty", "")
                store.save_body(conn, row["id"], "short", "", now, "")
                continue
            if not short_link(target):
                store.save_publisher(conn, row["id"], "ready", target)
        elif not target:
            store.save_body(conn, row["id"], "short", "", now, "")
            continue
        if google_article(target):
            store.save_body(conn, row["id"], "short", "", now, "")
            continue
        _store_page(
            config, conn, client, headers, now, int(row["id"]), target, streaks, paused, fresh_bodies
        )


def reopen_failed_bodies(conn, feed_ids: list[str]) -> int:
    """Put failed cohort-1 bodies back to missing for another fetch.

    Not called from execute. Only the feed ids passed in are touched.
    """
    if not feed_ids:
        return 0
    marks = ",".join("?" for _ in feed_ids)
    cur = conn.execute(
        f"""
        UPDATE items
        SET body_status = 'missing', body_text = NULL, body_via = ''
        WHERE feed_id IN ({marks})
          AND text_cohort = 1
          AND body_status IN ('short', 'request_failed')
        """,
        tuple(feed_ids),
    )
    conn.commit()
    return int(cur.rowcount)


def _read_selected(
    config,
    conn,
    selected,
    goals,
    client,
    cache,
    headers,
    ready,
    topic_rows,
    now,
    progress,
    should_stop,
    ledger=None,
    born=None,
) -> bool:
    """Score this ingest's new rows. Without a born set, keep the stored window."""
    if born is not None and not born:
        return False
    jobs: list[_Job] = []
    for feed in selected:
        if not _model_is_on(goals, feed.id):
            continue
        if born is not None:
            marks = ",".join("?" for _ in born)
            window = conn.execute(
                f"""
                SELECT id, canonical_url, title, published_at, source_updated_at
                FROM items
                WHERE feed_id = ?
                  AND id IN ({marks})
                  AND COALESCE(published_at, source_updated_at, '') != ''
                """,
                (feed.id, *[int(item_id) for item_id in born]),
            ).fetchall()
        else:
            window = conn.execute(
                """
                SELECT id, canonical_url, title, published_at, source_updated_at
                FROM items
                WHERE feed_id = ?
                  AND COALESCE(published_at, source_updated_at, '') != ''
                ORDER BY COALESCE(published_at, source_updated_at, '') DESC
                LIMIT ?
                """,
                (feed.id, config.max_items_per_feed),
            ).fetchall()
        dated = [dict(row) for row in window]
        scores = _score_identities(
            conn,
            goals,
            feed.id,
            dated,
            config.model_items_per_feed,
            config,
            now,
            ledger,
            client,
            ready,
        )
        for identity in scores:
            job = _load_job(config, conn, goals, feed.id, identity)
            if job is not None and job.pending:
                jobs.append(job)
    return _run_model_jobs(
        config, conn, jobs, client, ready, topic_rows, now, progress, should_stop, ledger
    )


def _upgrade_job(config, conn, goals, item_id: int):
    row = conn.execute(
        """
        SELECT items.*, analyses.country_code, analyses.title_zh,
               analyses.status AS analysis_status,
               analyses.brief_grade, analyses.text_state
        FROM items
        LEFT JOIN analyses ON analyses.item_id = items.id
        WHERE items.id = ?
        """,
        (item_id,),
    ).fetchone()
    if row is None or int(row["text_cohort"] or 0) != 1:
        return None
    if (row["text_state"] or "") == "stopped":
        return None
    if row["analysis_status"] != "ok" or not (row["title_zh"] or "").strip():
        return None
    grade = row["brief_grade"] or ""
    if grade == "body" or grade not in {"", "title", "lede"}:
        return None
    body = _stored_body(config, row)
    if not body:
        return None
    title = row["title"] or ""
    country = (row["country_code"] or "") or geo.match_country(title)
    labeled = [
        {
            "enabled": True,
            "place_ok": store.place_matches(conn, goal, country),
            "wants_brief": bool(goal.get("wants_brief")),
        }
        for goal in _goals_for_feed(goals, row["feed_id"])
    ]
    if not any(goal["enabled"] and goal["place_ok"] and goal["wants_brief"] for goal in labeled):
        return None
    return _Job(
        identity=row["canonical_url"],
        feed_id=row["feed_id"],
        item_id=int(row["id"]),
        title=title,
        summary=row["summary"] or "",
        body=body,
        pending=[],
        call_kind="translate",
        write_grade="body",
        keep_titles=True,
    )


def _translate_selected(
    config,
    conn,
    selected,
    goals,
    client,
    ready,
    topic_rows,
    now,
    progress,
    should_stop,
    ledger=None,
    fresh_bodies=None,
    born=None,
) -> bool:
    """One shared-text request per new item. This does not use the score slots."""
    if born is not None and not born:
        return False
    feed_ids = [feed.id for feed in selected]
    if not feed_ids:
        return False
    marks = ",".join("?" for _ in feed_ids)
    params: list = list(feed_ids)
    born_sql = ""
    if born is not None:
        born_sql = " AND items.id IN (" + ",".join("?" for _ in born) + ")"
        params.extend(int(item_id) for item_id in born)
    rows = conn.execute(
        f"""
        SELECT items.*, analyses.country_code, analyses.status AS analysis_status,
               analyses.title_zh, analyses.text_state
        FROM items
        LEFT JOIN analyses ON analyses.item_id = items.id
        WHERE items.feed_id IN ({marks}) AND items.text_cohort = 1
        {born_sql}
        """,
        tuple(params),
    ).fetchall()
    jobs: list[_Job] = []
    for row in rows:
        title = row["title"] or ""
        has_title = row["analysis_status"] == "ok" and bool((row["title_zh"] or "").strip())
        country = (row["country_code"] or "") or geo.match_country(title)
        brief_ok = not _below_brief_floor(config, conn, goals, row["feed_id"], int(row["id"]))
        labeled = [
            {
                "enabled": True,
                "place_ok": store.place_matches(conn, goal, country),
                "wants_brief": bool(goal.get("wants_brief")) and brief_ok,
            }
            for goal in _goals_for_feed(goals, row["feed_id"])
        ]
        body = _stored_body(config, row)
        lede = lede_text(title, row["summary"] or "")
        grade = text_policy.plan_text(
            cohort=int(row["text_cohort"] or 0),
            text_state=row["text_state"] or "",
            has_title=has_title,
            body=body,
            lede=lede,
            goals=labeled,
        )
        if grade is None:
            continue
        jobs.append(
            _Job(
                identity=row["canonical_url"],
                feed_id=row["feed_id"],
                item_id=int(row["id"]),
                title=title,
                summary=row["summary"] or "",
                body=body if grade == "body" else "",
                pending=[],
                call_kind="translate",
                write_grade=grade,
            )
        )
    if fresh_bodies:
        seen = {job.item_id for job in jobs}
        for item_id in fresh_bodies:
            if born is not None and int(item_id) not in born:
                continue
            if item_id in seen:
                continue
            upgrade = _upgrade_job(config, conn, goals, item_id)
            if upgrade is not None:
                jobs.append(upgrade)
    return _run_model_jobs(
        config, conn, jobs, client, ready, topic_rows, now, progress, should_stop, ledger
    )


def execute(
    config: Config,
    *,
    client,
    environ: dict,
    now: str,
    targets: list[dict] | None = None,
    only_feed_ids: set[str] | None = None,
    task_id: str = "",
    trigger: str = "",
    progress=None,
    should_stop=None,
    skip_ingest: bool = False,
    route_note: str = "",
) -> int:
    template_path = config.prompt_path.parent.parent / "templates" / "board.html"
    if not config.prompt_path.is_file():
        raise FileNotFoundError("prompt is missing")
    if targets is None:
        key = str(environ.get(config.api_key_env, "") or "").strip()
        base = str(environ.get(config.base_url_env, "") or "").strip() or config.default_base_url
        targets = [
            {"model": model, "base_url": base, "api_key": key, "enabled": True}
            for model in config.models
        ]
    ready = [
        item
        for item in targets
        if item.get("enabled", True) and str(item.get("api_key") or "").strip()
    ]
    headers = {"User-Agent": config.user_agent}
    conn = store.connect(config.database)
    try:
        store.init_db(conn)
        store.interrupt_stale_runs(conn, now, lock_held=True)
        topic_rows = store.active_topics(conn)
        goals = store.list_goals(conn)
        store.sync_feeds(
            conn,
            [
                {
                    "id": feed.id,
                    "name": feed.name,
                    "url": feed.url,
                    "enabled": feed.enabled,
                    "kind": feed.kind,
                    "open_page": feed.open_page,
                }
                for feed in config.feeds
            ],
        )
        run_id = store.start_run(conn, now, task_id=task_id, trigger=trigger)
        if route_note:
            conn.execute(
                "INSERT OR IGNORE INTO feeds(id, name, url, enabled) VALUES ('model', '模型', '', 0)"
            )
            conn.commit()
            store.record_feed(conn, run_id, "model", "skipped", route_note, 0, "platform")
        failed = []
        paused = False
        fresh_bodies: set[int] = set()
        born = None if skip_ingest else set()
        cache: dict[str, tuple[int, bytes]] = {}
        selected = _selected_feeds(config, goals, only_feed_ids)
        total = len(selected)
        cap = int(getattr(config, "max_model_calls_per_run", 0) or 0)
        ledger = _Ledger(
            budget=_Budget(cap=cap),
            accounts={},
            logs=config.logs,
            retention=config.retention_days,
            progress=progress,
        )
        _report(progress, model_calls_used=0, model_calls_cap=cap)
        if not only_feed_ids and any(goal["enabled"] and not goal["feed_ids"] for goal in goals):
            _log(
                config.logs,
                f"警告：有启用任务的源名单为空，这一轮抓全部 {total} 个启用源。",
                config.retention_days,
            )
        for step_name in pipeline.enabled_step_names():
            if paused and step_name in {
                "ingest",
                "rule_tags",
                "fetch_body",
                "score",
                "translate",
                "open_lede",
            }:
                continue
            if step_name == "ingest":
                if skip_ingest:
                    continue
                paused = _ingest_feeds(
                    config,
                    conn,
                    selected,
                    client,
                    headers,
                    goals,
                    run_id,
                    now,
                    failed,
                    progress,
                    should_stop,
                    ledger,
                    fresh_bodies,
                    born,
                )
            elif step_name == "rule_tags":
                # Rule tags are written with ingest for the items just stored.
                continue
            elif step_name == "fetch_body":
                _fetch_open_pages(
                    config, conn, selected, client, headers, now, fresh_bodies, born
                )
            elif step_name == "score":
                refresh_title_holds(config, conn, goals, now, born)
                paused = _read_selected(
                    config,
                    conn,
                    selected,
                    goals,
                    client,
                    cache,
                    headers,
                    ready,
                    topic_rows,
                    now,
                    progress,
                    should_stop,
                    ledger,
                    born,
                )
            elif step_name == "translate":
                paused = _translate_selected(
                    config,
                    conn,
                    selected,
                    goals,
                    client,
                    ready,
                    topic_rows,
                    now,
                    progress,
                    should_stop,
                    ledger,
                    fresh_bodies,
                    born,
                )
            elif step_name == "open_lede":
                continue
            elif step_name == "render":
                if paused:
                    _report(
                        progress,
                        phase="paused",
                        step="已暂停",
                        model_calls_used=ledger.budget.used,
                        model_calls_cap=cap,
                    )
                else:
                    _report(
                        progress,
                        phase="board",
                        step="写看板",
                        model_calls_used=ledger.budget.used,
                        model_calls_cap=cap,
                    )
            elif step_name == "outlet":
                continue
        records = store.list_board_records(conn)
        snapshot = render.build_snapshot(
            records,
            generated_at=now,
            timezone=config.timezone,
            title=config.title,
            flag_label=config.flag_label if config.flag_enabled else "",
            recent_days=config.recent_days,
            export_days=config.export_days,
            page_size=config.page_size,
            attribute_filters=list(config.attribute_filters),
            failed_feeds=failed,
            topic_catalog=store.active_topics(conn),
            goals=[
                {
                    "id": goal["id"],
                    "name": goal["name"],
                    "name_en": goal.get("name_en") or "",
                    "read_with_model": bool(goal.get("read_with_model")),
                    "topic_ids": store.topic_ids_for_goal(conn, goal),
                }
                for goal in goals
                if goal["enabled"]
            ],
            goal_id="",
        )
        data_path = config.board.with_name("board-data.json")
        if not template_path.is_file():
            raise FileNotFoundError("board template is missing")
        template = template_path.read_text(encoding="utf-8")
        render.write_board(snapshot, template, config.board, data_path)
        if "outlet" in pipeline.enabled_step_names():
            try:
                deliver(config, conn, client=client, now=now)
            except (http.HttpFailure, OSError) as exc:
                _log(config.logs, f"{now} outlet failed {exc}", config.retention_days)
        store.set_run_counts(
            conn,
            run_id,
            undated_count=ledger.undated,
            budget_stopped=ledger.budget.stopped,
        )
        store.replace_run_accounts(conn, run_id, ledger.accounts)
        _slog(
            config.logs,
            "poll_run",
            config.retention_days,
            run_id=run_id,
            undated=ledger.undated,
            budget_stopped=ledger.budget.stopped,
            model_calls_used=ledger.budget.used,
            model_calls_cap=cap,
        )
        if paused:
            run_status = "paused"
        elif failed:
            run_status = "partial"
        else:
            run_status = "ok"
        store.finish_run(conn, run_id, run_status, now)
        return EXIT_OK
    finally:
        conn.close()


def _writing_marks(config: Config) -> tuple[int, int]:
    conn = store.connect(config.database)
    try:
        store.init_db(conn)
        scores = conn.execute(
            """
            SELECT COUNT(*) FROM goal_readings
            WHERE status = 'ok' AND typeof(score) = 'integer'
            """
        ).fetchone()[0]
        titles = conn.execute(
            """
            SELECT COUNT(*) FROM analyses
            WHERE status = 'ok' AND trim(COALESCE(title_zh, '')) != ''
            """
        ).fetchone()[0]
        return int(scores), int(titles)
    finally:
        conn.close()


def _drain(config: Config, client, environ: dict, targets) -> int:
    """Keep writing stored items. Do not fetch feeds again."""
    code = EXIT_OK
    while True:
        before = _writing_marks(config)
        code = execute(
            config,
            client=client,
            environ=environ,
            now=utc_now(),
            targets=targets,
            task_id="",
            trigger="manual",
            skip_ingest=True,
        )
        if _writing_marks(config) == before:
            return code


def main(
    argv: list[str] | None = None,
    cwd: Path | None = None,
    environ: dict | None = None,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in (["poll"], ["poll", "drain"]):
        print("usage: python -m news_board poll [drain]", file=sys.stderr)
        return EXIT_ERROR
    root = Path.cwd() if cwd is None else Path(cwd)
    try:
        config = load_config(root / "config.yaml")
        overlay = load_overlay(root)
        config = apply_overlay(config, overlay)
    except (ConfigError, OverlayError, OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return EXIT_ERROR
    try:
        fd = acquire_lock(config.lock)
    except LockHeld as exc:
        print(f"poll lock is held: {exc}", file=sys.stderr)
        return EXIT_ERROR
    try:
        settings = dict(os.environ if environ is None else environ)
        targets, note = resolve_targets(root, endpoint_targets(config, overlay, read_model_keys(root)))
        client = _client(config)
        if args == ["poll", "drain"]:
            return _drain(config, client, settings, targets)
        return execute(
            config,
            client=client,
            environ=settings,
            now=utc_now(),
            targets=targets,
            task_id="",
            trigger="manual",
            route_note=note,
        )
    except Exception as exc:
        print(exc, file=sys.stderr)
        return EXIT_ERROR
    finally:
        release_lock(fd, config.lock)
