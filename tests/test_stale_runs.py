from pathlib import Path

from news_board.store import begin_fire, connect, init_db, interrupt_stale_runs, start_run


def test_interrupt_stale_runs_closes_old_running_rows(tmp_path: Path):
    db = tmp_path / "board.sqlite"
    conn = connect(db)
    init_db(conn)
    run_id = start_run(conn, "2026-12-14T06:08:10Z", task_id="daily", trigger="schedule")
    begin_fire(conn, "daily", "2026-12-14", "2026-12-14T06:08:10Z")
    result = interrupt_stale_runs(conn, "2026-12-22T03:00:00Z", lock_held=True)
    run = conn.execute("SELECT status, finished_at FROM poll_runs WHERE id = ?", (run_id,)).fetchone()
    fire = conn.execute(
        "SELECT status, error FROM task_fires WHERE task_id = 'daily' AND slot = '2026-12-14'"
    ).fetchone()
    conn.close()
    assert result["runs"] == [run_id]
    assert run["status"] == "interrupted"
    assert run["finished_at"] == "2026-12-22T03:00:00Z"
    assert fire["status"] == "interrupted"
    assert "6h" in fire["error"]


def test_interrupt_stale_runs_leaves_fresh_running_when_lock_not_held(tmp_path: Path):
    db = tmp_path / "board.sqlite"
    conn = connect(db)
    init_db(conn)
    run_id = start_run(conn, "2026-12-22T02:50:00Z", task_id="daily", trigger="schedule")
    begin_fire(conn, "daily", "2026-12-22", "2026-12-22T02:50:00Z")
    result = interrupt_stale_runs(conn, "2026-12-22T03:00:00Z", lock_held=False)
    run = conn.execute("SELECT status FROM poll_runs WHERE id = ?", (run_id,)).fetchone()
    fire = conn.execute(
        "SELECT status FROM task_fires WHERE task_id = 'daily' AND slot = '2026-12-22'"
    ).fetchone()
    conn.close()
    assert result["runs"] == []
    assert run["status"] == "running"
    assert fire["status"] == "running"
