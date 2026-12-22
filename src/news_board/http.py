"""The only module that opens a network connection. Returns status and bytes."""

from __future__ import annotations

import ipaddress
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request


class HttpFailure(Exception):
    """The request could not be completed. Callers decide whether to continue."""


class _SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme.lower() not in {"http", "https"}:
            raise HttpFailure(f"unsupported redirect scheme: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _decompress(body: bytes, encoding: str, limit: int) -> bytes:
    if encoding not in {"gzip", "deflate"}:
        return body
    import zlib

    wbits = 31 if encoding == "gzip" else 15
    decompressor = zlib.decompressobj(wbits)
    out = decompressor.decompress(body, limit + 1)
    if len(out) > limit or not decompressor.eof:
        raise HttpFailure(f"response exceeds {limit} bytes after decompression")
    return out


def host_bypasses_proxy(url: str) -> bool:
    host = (urlsplit(str(url or "")).hostname or "").strip().lower()
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(address.is_private or address.is_loopback)


def _remember(landed: list | None, response, fallback: str) -> None:
    if landed is None:
        return
    getter = getattr(response, "geturl", None)
    final = ""
    if callable(getter):
        try:
            final = getter() or ""
        except Exception:
            final = ""
    landed.append(final or fallback)


def exchange(
    method: str,
    url: str,
    *,
    timeout: int,
    headers: dict[str, str] | None = None,
    proxy: str = "",
    data: bytes | None = None,
    opener=None,
    max_bytes: int = 10_000_000,
    landed: list | None = None,
) -> tuple[int, bytes]:
    if urlsplit(url).scheme.lower() not in {"http", "https"}:
        raise HttpFailure(f"unsupported URL scheme: {url}")
    request = Request(url, data=data, method=method, headers=headers or {})
    if opener is None:
        if host_bypasses_proxy(url):
            handlers = [ProxyHandler({})]
        elif proxy:
            handlers = [ProxyHandler({"http": proxy, "https": proxy})]
        else:
            handlers = []
        opener = urllib.request.build_opener(_SafeRedirect(), *handlers)
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise HttpFailure(f"response exceeds {max_bytes} bytes")
            encoding = response.headers.get("Content-Encoding", "").lower()
            _remember(landed, response, url)
            return response.status, _decompress(raw, encoding, max_bytes)
    except urllib.error.HTTPError as exc:
        body = exc.read(max_bytes + 1)[:max_bytes] if exc.fp is not None else b""
        _remember(landed, exc, url)
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        raise HttpFailure(str(reason)) from exc
