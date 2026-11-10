"""One in-process gate shared by manual polls and the scheduler."""

from __future__ import annotations

import threading
from collections.abc import Callable

from .overlay import OverlayError

Worker = Callable[[str, str], None]


class Runner:
    """Busy flag for a poll or tick.

    start claims the flag before it returns, then runs the worker on a daemon
    thread. wait=True runs that same worker on the caller and does not return
    until it finishes, so the scheduler can tick without overlapping itself.
    """

    def __init__(self, worker: Worker) -> None:
        self._worker = worker
        self._lock = threading.Lock()
        self._running = False
        self._message = ""

    def start(self, kind: str, task_id: str = "", *, wait: bool = False) -> None:
        with self._lock:
            if self._running:
                raise OverlayError("上一次还在跑")
            self._running = True
            self._message = ""
        if wait:
            self._finish(kind, task_id, reraise=True)
            return
        thread = threading.Thread(
            target=self._finish,
            args=(kind, task_id, False),
            daemon=True,
            name="news-board-run",
        )
        try:
            thread.start()
        except Exception:
            with self._lock:
                self._running = False
            raise

    def snapshot(self) -> dict:
        with self._lock:
            return {"running": self._running, "message": self._message}

    def _finish(self, kind: str, task_id: str, reraise: bool) -> None:
        try:
            self._worker(kind, task_id)
        except Exception as exc:
            with self._lock:
                self._message = str(exc)
            if reraise:
                raise
        finally:
            with self._lock:
                self._running = False
