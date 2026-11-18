"""Run one poll. This module only orders the others; it does not parse their formats."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import analyze, extract, geo, http, render, store
from .analyze import compose_prompt
from .config import Config, ConfigError, load_config
from .overlay import (
    OverlayError,
    apply_overlay,
    endpoint_targets,
    factory_prompts,
    load_overlay,
    read_model_keys,
)
from .sources import UnknownSource, get_source

EXIT_OK = 0
EXIT_ERROR = 2


class LockHeld(Exception):
    """Another poll still owns the lock file."""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def acquire_lock(path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(path, flags)
    except FileExistsError as exc:
        raise LockHeld(str(path)) from exc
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


def _client(config: Config):
    def send(method: str, url: str, *, timeout: int, headers: dict, data: bytes | None = None):
        return http.exchange(
            method,
            url,
            timeout=timeout,
            headers=headers,
            proxy=config.proxy,
            data=data,
        )

    return send


def _stopped(should_stop) -> bool:
    return bool(should_stop and should_stop())


def _report(progress, **fields) -> None:
    if progress is not None:
        progress(fields)


def _newest(items: list[dict], limit: int) -> list[dict]:
    ordered = sorted(items, key=lambda item: item.get("published_at") or "", reverse=True)
    return ordered[:limit]


def _get(client, cache: dict, url: str, timeout: int, headers: dict) -> tuple[int, bytes]:
    if url not in cache:
        cache[url] = client("GET", url, timeout=timeout, headers=headers)
    return cache[url]


def _body_text(config: Config, row, client, cache: dict, headers: dict, conn, now: str) -> str:
    if row["body_status"] == "ok" and row["body_text"]:
        return row["body_text"][: config.max_chars]
    summary = row["summary"] or ""
    try:
        status, payload = _get(client, cache, row["source_url"], config.timeout_seconds, headers)
        text = extract.extract_text(payload) if status == 200 else ""
    except http.HttpFailure:
        text = ""
    if len(text) >= config.min_chars:
        store.save_body(conn, row["id"], "ok", text, now)
        return text[: config.max_chars]
    store.save_body(conn, row["id"], "partial", "", now)
    return summary[: config.max_chars]


def _signature(goal: dict, allowed: list[str]) -> tuple:
    return (
        goal["translate_model"],
        goal["translate_prompt"],
        goal["brief_model"],
        goal["brief_prompt"],
        goal["score_model"],
        goal["score_prompt"],
        tuple(allowed),
    )


def _models_diverge(goal: dict) -> bool:
    keys = ("translate_model", "brief_model", "score_model")
    filled = [tuple(store.goal_model_names(goal[key])) for key in keys]
    filled = [item for item in filled if item]
    return len(set(filled)) > 1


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


def _model_quota(conn, goals: list[dict], feed_id: str, items: list[dict], limit: int) -> set[str]:
    """Pick dated items a model-on task may upgrade. Tagged titles go first."""
    if limit <= 0:
        return set()
    interested = [goal for goal in _goals_for_feed(goals, feed_id) if goal.get("read_with_model")]
    if not interested:
        return set()
    tagged = []
    other = []
    for item in items:
        published = item.get("published_at") or ""
        if not published:
            continue
        identity = item.get("canonical_url") or ""
        if not identity:
            continue
        title = item.get("title") or ""
        country = geo.match_country(title)
        wanted = False
        has_tag = False
        for goal in interested:
            if not store.place_matches(conn, goal, country):
                continue
            wanted = True
            if store.rule_tags_for_goal(conn, goal, title):
                has_tag = True
        if not wanted:
            continue
        bucket = tagged if has_tag else other
        bucket.append((published, identity))
    tagged.sort(reverse=True)
    other.sort(reverse=True)
    return {identity for _published, identity in (tagged + other)[:limit]}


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


def _analyze_stage(config, prompt, title, content, client, targets, allowed_tags, stage):
    messages = analyze.build_messages(prompt, title, content, config.max_chars)
    last_error = "no model"
    for target in targets:
        model = target["model"]
        endpoint = str(target["base_url"]).rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {target['api_key']}",
            "Content-Type": "application/json",
        }
        attempts = int(target.get("retry_limit", config.retry_limit)) + 1
        temperature = float(target.get("temperature", config.temperature))
        max_tokens = int(target.get("max_tokens", config.max_tokens))
        model_timeout = int(target.get("timeout_seconds", config.model_timeout_seconds))
        for attempt in range(attempts):
            payload = analyze.build_payload(model, messages, temperature, max_tokens)
            data = json.dumps(payload).encode()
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
                parsed = analyze.parse_stage_text(
                    analyze.content_from_response(body),
                    stage,
                    allowed_tags=allowed_tags,
                )
            except analyze.AnalyzeError as exc:
                last_error = str(exc)
                break
            parsed["model"] = model
            parsed["status"] = "ok"
            return parsed
    return {"status": "failed", "error": last_error, "attributes": {}}


def _analyze_item(config, prompt, title, content, client, targets, allowed_tags):
    messages = analyze.build_messages(prompt, title, content, config.max_chars)
    last_error = "no model"
    for target in targets:
        model = target["model"]
        endpoint = str(target["base_url"]).rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {target['api_key']}",
            "Content-Type": "application/json",
        }
        attempts = int(target.get("retry_limit", config.retry_limit)) + 1
        temperature = float(target.get("temperature", config.temperature))
        max_tokens = int(target.get("max_tokens", config.max_tokens))
        model_timeout = int(target.get("timeout_seconds", config.model_timeout_seconds))
        for attempt in range(attempts):
            payload = analyze.build_payload(model, messages, temperature, max_tokens)
            data = json.dumps(payload).encode()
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
                parsed = analyze.parse_model_text(
                    analyze.content_from_response(body),
                    allowed_tags=allowed_tags,
                )
            except analyze.AnalyzeError as exc:
                last_error = str(exc)
                break
            parsed["model"] = model
            return parsed
    return {"status": "failed", "error": last_error, "attributes": {}}


def _interpret_goal(config, goal, allowed, title, content, client, ready, tags):
    if _models_diverge(goal):
        merged = {"status": "ok", "attributes": {}, "tags": []}
        models = []
        stages = (
            ("translate", goal["translate_model"], goal["translate_prompt"]),
            ("brief", goal["brief_model"], goal["brief_prompt"]),
            ("score", goal["score_model"], goal["score_prompt"]),
        )
        for stage, model_name, prompt_text in stages:
            names = store.goal_model_names(model_name)
            targets = _targets_for(ready, names)
            if not targets:
                return {"status": "failed", "error": "找不到模型", "attributes": {}}
            instruction = analyze.stage_instruction(prompt_text, stage, tags)
            parsed = _analyze_stage(
                config, instruction, title, content, client, targets, set(allowed), stage
            )
            if parsed.get("status") != "ok":
                return parsed
            merged.update(parsed)
            used = parsed.get("model") or (names[0] if names else "")
            models.append(str(used))
        merged["model"] = ",".join(models)
        merged["status"] = "ok"
        return merged
    names = (
        store.goal_model_names(goal["score_model"])
        or store.goal_model_names(goal["translate_model"])
        or store.goal_model_names(goal["brief_model"])
    )
    targets = _targets_for(ready, names)
    if not targets:
        return {"status": "failed", "error": "找不到模型", "attributes": {}}
    slots = {
        "translate": goal["translate_prompt"],
        "brief": goal["brief_prompt"],
        "score": goal["score_prompt"],
    }
    prompt = compose_prompt(slots, tags)
    return _analyze_item(config, prompt, title, content, client, targets, set(allowed))


def _as_tag_ids(result: dict) -> dict:
    tags = result.get("tags") or []
    if tags and isinstance(tags[0], dict):
        result = dict(result)
        result["tags"] = [tag["id"] for tag in tags]
    return result


def _reusable(conn, item_id: int, goal: dict, allowed: list[str], country: str):
    signature = _signature(goal, allowed)
    for other in store.list_goals(conn):
        if other["id"] == goal["id"]:
            continue
        if store.reading_status(conn, other["id"], item_id) != "ok":
            continue
        other_allowed = store.topic_ids_for_goal(conn, other)
        if _signature(other, other_allowed) != signature:
            continue
        reading = store.get_reading(conn, other["id"], item_id)
        if reading is None:
            continue
        return {
            "status": "ok",
            "title_zh": reading["title_zh"],
            "title_en": reading["title_en"],
            "summary_zh": reading["summary_zh"],
            "summary_en": reading["summary_en"],
            "score": reading["score"],
            "reason": reading["reason"],
            "model": reading["model"],
            "country_code": country or "UN",
            "tags": [tag["id"] for tag in reading["tags"]],
            "attributes": {},
        }
    return None


def _read_for_goals(
    config,
    conn,
    pending,
    item_id,
    title,
    content,
    client,
    ready,
    topic_rows,
    now,
    fallback_prompt,
):
    row = conn.execute(
        "SELECT status, country_code FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    known = row is not None and row["status"] == "ok"
    country = (row["country_code"] if row is not None else "") or ""
    cache: dict[tuple, dict] = {}

    def obtain(goal):
        allowed = store.topic_ids_for_goal(conn, goal)
        signature = _signature(goal, allowed)
        if signature in cache:
            return cache[signature]
        reused = _reusable(conn, item_id, goal, allowed, country or "UN")
        if reused is not None:
            cache[signature] = reused
            return reused
        tags = [tag for tag in topic_rows if tag["id"] in set(allowed)]
        blank = not any(
            goal[key] for key in ("translate_prompt", "brief_prompt", "score_prompt")
        )
        if blank and fallback_prompt:
            result = _analyze_item(
                config, fallback_prompt, title, content, client, ready, set(allowed)
            )
        else:
            result = _interpret_goal(
                config, goal, allowed, title, content, client, ready, tags
            )
        result = _as_tag_ids(result)
        cache[signature] = result
        return result

    def keep(goal, result):
        if result.get("status") == "ok" and not known:
            store.save_analysis(conn, item_id, result, now)
        store.save_goal_reading(conn, goal["id"], item_id, result, now)

    if not known:
        writer = next((goal for goal in pending if not goal["place_ids"]), pending[0])
        result = obtain(writer)
        if result.get("status") == "ok":
            store.save_analysis(conn, item_id, result, now)
            known = True
            if store.place_matches(conn, writer, country):
                store.save_goal_reading(conn, writer["id"], item_id, result, now)
        else:
            store.save_goal_reading(conn, writer["id"], item_id, result, now)
        rest = [goal for goal in pending if goal["id"] != writer["id"]]
    else:
        rest = list(pending)
    for goal in rest:
        if store.reading_status(conn, goal["id"], item_id) == "ok":
            continue
        if not store.place_matches(conn, goal, country):
            continue
        keep(goal, obtain(goal))


def execute(
    config: Config,
    *,
    client,
    environ: dict,
    now: str,
    prompt_text: str | None = None,
    targets: list[dict] | None = None,
    only_feed_ids: set[str] | None = None,
    task_id: str = "",
    trigger: str = "",
    progress=None,
    should_stop=None,
) -> int:
    template_path = config.prompt_path.parent.parent / "templates" / "board.html"
    if prompt_text is None:
        if not config.prompt_path.is_file():
            raise FileNotFoundError("prompt is missing")
        prompt = config.prompt_path.read_text(encoding="utf-8")
    else:
        prompt = prompt_text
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
        topic_rows = store.active_tags(conn)
        goals = store.list_goals(conn)
        store.sync_feeds(
            conn,
            [
                {"id": feed.id, "name": feed.name, "url": feed.url, "enabled": feed.enabled}
                for feed in config.feeds
            ],
        )
        run_id = store.start_run(conn, now, task_id=task_id, trigger=trigger)
        failed = []
        paused = False
        cache: dict[str, tuple[int, bytes]] = {}
        selected = _selected_feeds(config, goals, only_feed_ids)
        total = len(selected)
        for index, feed in enumerate(selected, start=1):
            if _stopped(should_stop):
                paused = True
                break
            try:
                _report(
                    progress,
                    phase="feed",
                    feed_id=feed.id,
                    feed_name=feed.name,
                    feed_index=index,
                    feed_total=total,
                    item_index=0,
                    item_total=0,
                    step="拉取订阅",
                )
                status, body = _get(client, cache, feed.url, config.timeout_seconds, headers)
                if status != 200:
                    raise http.HttpFailure(f"HTTP {status}")
                try:
                    source = get_source(feed.kind)
                except UnknownSource as exc:
                    raise http.HttpFailure(str(exc)) from exc
                items = _newest(source.parse(body, feed.url), config.max_items_per_feed)
                quota = _model_quota(conn, goals, feed.id, items, config.model_items_per_feed)
                handled = 0
                feed_paused = False
                for item_index, item in enumerate(items, start=1):
                    if _stopped(should_stop):
                        feed_paused = True
                        break
                    item["feed_id"] = feed.id
                    item_id = store.upsert_item(conn, item, now)
                    store.assign_country(
                        conn, item_id, geo.match_country(item.get("title") or ""), now
                    )
                    interested = _goals_for_feed(goals, feed.id)
                    country = geo.match_country(item.get("title") or "")
                    for goal in interested:
                        if store.reading_status(conn, goal["id"], item_id) == "ok":
                            continue
                        if not store.place_matches(conn, goal, country):
                            continue
                        store.save_rule_reading(
                            conn,
                            goal["id"],
                            item_id,
                            store.rule_tags_for_goal(conn, goal, item.get("title") or ""),
                            now,
                        )
                    identity = item.get("canonical_url") or ""
                    model_goals = [
                        goal
                        for goal in interested
                        if goal.get("read_with_model")
                        and store.reading_status(conn, goal["id"], item_id) != "ok"
                        and store.place_matches(conn, goal, country)
                        and identity in quota
                    ]
                    if not model_goals:
                        _report(
                            progress,
                            phase="item",
                            feed_id=feed.id,
                            feed_name=feed.name,
                            feed_index=index,
                            feed_total=total,
                            item_index=item_index,
                            item_total=len(items),
                            step="规则标签",
                        )
                        handled += 1
                        continue
                    if not ready:
                        store.save_analysis(
                            conn,
                            item_id,
                            {"status": "unconfigured", "attributes": {}},
                            now,
                        )
                        for goal in model_goals:
                            store.save_goal_reading(
                                conn,
                                goal["id"],
                                item_id,
                                {"status": "unconfigured"},
                                now,
                            )
                        handled += 1
                        continue
                    _report(
                        progress,
                        phase="item",
                        feed_id=feed.id,
                        feed_name=feed.name,
                        feed_index=index,
                        feed_total=total,
                        item_index=item_index,
                        item_total=len(items),
                        step="读取正文",
                    )
                    row = store.get_item(conn, item_id)
                    content = _body_text(config, row, client, cache, headers, conn, now)
                    _report(
                        progress,
                        phase="item",
                        feed_id=feed.id,
                        feed_name=feed.name,
                        feed_index=index,
                        feed_total=total,
                        item_index=item_index,
                        item_total=len(items),
                        step="解析",
                    )
                    _read_for_goals(
                        config,
                        conn,
                        model_goals,
                        item_id,
                        row["title"],
                        content,
                        client,
                        ready,
                        topic_rows,
                        now,
                        prompt,
                    )
                    handled += 1
                if feed_paused:
                    store.record_feed(conn, run_id, feed.id, "paused", "", handled)
                    _log(config.logs, f"{now} {feed.id} paused {handled}", config.retention_days)
                    paused = True
                    break
                store.record_feed(conn, run_id, feed.id, "ok", "", len(items))
                _log(config.logs, f"{now} {feed.id} ok {len(items)}", config.retention_days)
                _report(
                    progress,
                    phase="feed",
                    feed_id=feed.id,
                    feed_name=feed.name,
                    feed_index=index,
                    feed_total=total,
                    item_index=len(items),
                    item_total=len(items),
                    step="已完成这个源",
                )
            except (http.HttpFailure, ValueError) as exc:
                store.record_feed(conn, run_id, feed.id, "failed", str(exc), 0)
                failed.append({"id": feed.id, "name": feed.name, "error": str(exc)})
                _log(config.logs, f"{now} {feed.id} failed {exc}", config.retention_days)
        if paused:
            _report(progress, phase="paused", step="已暂停")
        else:
            _report(progress, phase="board", step="写看板")
        records = store.list_board_records(conn)
        snapshot = render.build_snapshot(
            records,
            generated_at=now,
            timezone=config.timezone,
            title=config.title,
            flag_label=config.flag_label if config.flag_enabled else "",
            recent_days=config.recent_days,
            page_size=config.page_size,
            attribute_filters=list(config.attribute_filters),
            failed_feeds=failed,
            tag_catalog=store.active_tags(conn),
            goals=[
                {
                    "id": goal["id"],
                    "name": goal["name"],
                    "read_with_model": bool(goal.get("read_with_model")),
                }
                for goal in goals
                if goal["enabled"]
            ],
            goal_id=store.DEFAULT_GOAL_ID,
        )
        data_path = config.board.with_name("board-data.json")
        if not template_path.is_file():
            raise FileNotFoundError("board template is missing")
        template = template_path.read_text(encoding="utf-8")
        render.write_board(snapshot, template, config.board, data_path)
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


def main(
    argv: list[str] | None = None,
    cwd: Path | None = None,
    environ: dict | None = None,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["poll"]:
        print("usage: python -m news_board poll", file=sys.stderr)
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
        prompt_conn = store.connect(config.database)
        try:
            store.init_db(prompt_conn)
            prompt_tags = store.active_tags(prompt_conn)
        finally:
            prompt_conn.close()
        prompt_text = compose_prompt(factory_prompts(root), prompt_tags)
    except OverlayError:
        prompt_text = None
    try:
        fd = acquire_lock(config.lock)
    except LockHeld as exc:
        print(f"poll lock is held: {exc}", file=sys.stderr)
        return EXIT_ERROR
    try:
        settings = dict(os.environ if environ is None else environ)
        targets = endpoint_targets(config, overlay, read_model_keys(root))
        return execute(
            config,
            client=_client(config),
            environ=settings,
            now=utc_now(),
            prompt_text=prompt_text,
            targets=targets,
            task_id="",
            trigger="manual",
        )
    except Exception as exc:
        print(exc, file=sys.stderr)
        return EXIT_ERROR
    finally:
        release_lock(fd, config.lock)
