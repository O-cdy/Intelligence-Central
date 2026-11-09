"""The only module that opens a network connection. Returns status and bytes."""

from __future__ import annotations

import gzip
import urllib.error
import urllib.request
from urllib.request import ProxyHandler, Request


class HttpFailure(Exception):
    """The request could not be completed. Callers decide whether to continue."""


def _decompress(body: bytes, encoding: str) -> bytes:
    if encoding == "gzip":
        return gzip.decompress(body)
    if encoding == "deflate":
        import zlib

        return zlib.decompress(body)
    return body


def exchange(
    method: str,
    url: str,
    *,
    timeout: int,
    headers: dict[str, str] | None = None,
    proxy: str = "",
    data: bytes | None = None,
    opener=None,
) -> tuple[int, bytes]:
    request = Request(url, data=data, method=method, headers=headers or {})
    if opener is None:
        handlers = [ProxyHandler({"http": proxy, "https": proxy})] if proxy else []
        opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(request, timeout=timeout) as response:
            encoding = response.headers.get("Content-Encoding", "").lower()
            return response.status, _decompress(response.read(), encoding)
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp is not None else b""
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        raise HttpFailure(str(reason)) from exc
