"""One in-process gate shared by manual polls and the scheduler."""

from __future__ import annotations

import threading
from collections.abc import Callable

from .overlay import OverlayError

Worker = Callable[[str, str], None]

EMPTY_PROGRESS = {
    "phase": "",
    "feed_id": "",
    "feed_name": "",
    "feed_index": 0,
    "feed_total": 0,
    "item_index": 0,
    "item_total": 0,
    "step": "",
    "model_calls_used": 0,
    "model_calls_cap": 0,
}


def idle_snapshot() -> dict:
    return {
        "running": False,
        "stopping": False,
        "message": "",
        "progress": dict(EMPTY_PROGRESS),
    }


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
        self._stopping = False
        self._message = ""
        self._progress = dict(EMPTY_PROGRESS)
        self.thread: threading.Thread | None = None

    def start(self, kind: str, task_id: str = "", *, wait: bool = False) -> None:
        with self._lock:
            if self._running:
                raise OverlayError("上一次还在跑")
            self._running = True
            self._stopping = False
            self._message = ""
            self._progress = dict(EMPTY_PROGRESS)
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

    def request_stop(self) -> None:
        with self._lock:
            if not self._running:
                raise OverlayError("现在没有在抓取")
            self._stopping = True
            self._message = "这一条结束后暂停"

    def stopping(self) -> bool:
        with self._lock:
            return self._stopping

    def report(self, payload: dict) -> None:
        with self._lock:
            for key in EMPTY_PROGRESS:
                if key in payload:
                    self._progress[key] = payload[key]

    def join(self, timeout: float | None = None) -> None:
        thread = self.thread
        if thread is not None:
            thread.join(timeout)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "running": self._running,
                "stopping": self._stopping,
                "message": self._message,
                "progress": dict(self._progress),
            }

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
                paused = self._progress.get("step") == "已暂停"
                if self._message == "这一条结束后暂停":
                    self._message = "已暂停" if paused else ""
                self._running = False
                self._stopping = False
                self._progress = dict(EMPTY_PROGRESS)
