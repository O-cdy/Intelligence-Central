"""Serve the repository so the static board can be opened."""

from __future__ import annotations

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8765


def browser_probe(path: str) -> bool:
    """Chrome and the IDE ask /json/version to see if this port is a debugger."""
    bare = path.split("?", 1)[0]
    return bare == "/json" or bare.startswith("/json/") or bare.startswith("/devtools")


def make_handler(directory: Path):
    root = str(directory)

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=root, **kwargs)

        def end_headers(self) -> None:
            path = self.path.split("?", 1)[0].lower()
            if path.endswith((".html", ".js", ".css")):
                self.send_header("Cache-Control", "no-cache")
            super().end_headers()

        def log_message(self, fmt: str, *args) -> None:
            if browser_probe(self.path):
                return
            try:
                super().log_message(fmt, *args)
            except OSError:
                return

    return Handler


def main(cwd: Path | None = None) -> int:
    root = Path.cwd() if cwd is None else Path(cwd)
    try:
        server = ThreadingHTTPServer((HOST, PORT), make_handler(root))
    except OSError as exc:
        print(f"阅读页没有启动：{exc}")
        return 2
    print(f"阅读页已启动：http://{HOST}:{PORT}/var/board.html")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("阅读页已停止")
    finally:
        server.server_close()
    return 0
