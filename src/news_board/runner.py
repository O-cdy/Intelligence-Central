"""One in-process gate shared by manual polls and the scheduler."""

from __future__ import annotations

import threading
from collections.abc import Callable

from .overlay import OverlayError

Worker = Callable[[str, str], None]


class Runner:
    """Busy flag for a poll or tick.

    start claims the flag before it returns, then runs the worker on a thread
    kept here. That thread is not a daemon, so process exit can wait for it to
    release the poll lock. wait=True runs the worker on the caller instead.
    """

    def __init__(self, worker: Worker) -> None:
        self._worker = worker
        self._lock = threading.Lock()
        self._running = False
        self._message = ""
        self.thread: threading.Thread | None = None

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
            name="news-board-run",
        )
        self.thread = thread
        try:
            thread.start()
        except Exception:
            self.thread = None
            with self._lock:
                self._running = False
            raise

    def join(self, timeout: float | None = None) -> None:
        thread = self.thread
        if thread is not None:
            thread.join(timeout)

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
