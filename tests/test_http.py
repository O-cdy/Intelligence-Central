import gzip
from urllib.request import Request

import pytest

from news_board.http import HttpFailure, _SafeRedirect, exchange


class _FakeResponse:
    def __init__(self, body: bytes, headers: dict | None = None):
        self._body = body
        self.headers = headers or {}
        self.status = 200

    def read(self, amount: int = -1) -> bytes:
        return self._body if amount < 0 else self._body[:amount]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeOpener:
    def __init__(self, response: _FakeResponse):
        self._response = response

    def open(self, request, timeout=None):
        return self._response


def test_non_http_scheme_is_rejected_before_any_network():
    for url in ("file:///C:/x", "ftp://example.com/a", "javascript:alert(1)"):
        with pytest.raises(HttpFailure):
            exchange("GET", url, timeout=1)


def test_redirect_to_non_http_scheme_is_rejected():
    handler = _SafeRedirect()
    req = Request("https://example.com/a")
    with pytest.raises(HttpFailure):
        handler.redirect_request(req, None, 302, "Found", {}, "file:///c:/x")
    with pytest.raises(HttpFailure):
        handler.redirect_request(req, None, 302, "Found", {}, "ftp://example.com/b")
    moved = handler.redirect_request(req, None, 302, "Found", {}, "https://example.com/b")
    assert moved.full_url == "https://example.com/b"


def test_response_over_the_byte_cap_fails():
    opener = _FakeOpener(_FakeResponse(b"x" * 11))
    with pytest.raises(HttpFailure):
        exchange("GET", "https://example.com/a", timeout=1, opener=opener, max_bytes=10)


def test_exchange_reports_the_url_it_landed_on():
    class _Landed(_FakeResponse):
        def geturl(self):
            return "https://publisher.example/story"

    landed = []
    opener = _FakeOpener(_Landed(b"ok"))
    status, body = exchange(
        "GET", "https://t.co/abc", timeout=1, opener=opener, max_bytes=10, landed=landed
    )
    assert status == 200
    assert body == b"ok"
    assert landed == ["https://publisher.example/story"]


def test_response_at_the_byte_cap_passes():
    opener = _FakeOpener(_FakeResponse(b"x" * 10))
    status, body = exchange("GET", "https://example.com/a", timeout=1, opener=opener, max_bytes=10)
    assert status == 200
    assert body == b"x" * 10


def test_gzip_bomb_is_capped_during_decompression():
    bomb = gzip.compress(b"x" * 1_000_000)
    opener = _FakeOpener(_FakeResponse(bomb, {"Content-Encoding": "gzip"}))
    with pytest.raises(HttpFailure):
        exchange("GET", "https://example.com/a", timeout=1, opener=opener, max_bytes=1000)


def test_gzip_within_the_cap_round_trips():
    packed = gzip.compress(b"hello")
    opener = _FakeOpener(_FakeResponse(packed, {"Content-Encoding": "gzip"}))
    status, body = exchange(
        "GET", "https://example.com/a", timeout=1, opener=opener, max_bytes=1000
    )
    assert status == 200
    assert body == b"hello"


def test_truncated_gzip_fails():
    opener = _FakeOpener(_FakeResponse(gzip.compress(b"hello")[:-4], {"Content-Encoding": "gzip"}))
    with pytest.raises(HttpFailure):
        exchange("GET", "https://example.com/a", timeout=1, opener=opener, max_bytes=1000)