from urllib.request import Request

import pytest

from news_board.http import HttpFailure, _SafeRedirect, exchange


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