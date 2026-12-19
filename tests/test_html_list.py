from news_board.sources import UnknownSource, get_source
from news_board.sources.html_list import parse_list

PAGE = """
<html><body>
<nav><a href="/">Home</a><a href="/about">About</a></nav>
<main>
  <article>
    <a href="/posts/new-model">A new model release</a>
    <time datetime="2026-11-25T00:00:00Z"></time>
  </article>
  <article>
    <a href="https://example.com/posts/notes">Lab notes on agents</a>
  </article>
</main>
</body></html>
""".encode()


def test_list_page_returns_article_links_and_ignores_the_nav():
    items = parse_list(PAGE, "https://example.com/blog")
    assert [item["title"] for item in items] == [
        "A new model release",
        "Lab notes on agents",
    ]
    assert items[0]["source_url"] == "https://example.com/posts/new-model"
    assert items[0]["published_at"] == "2026-11-25T00:00:00Z"
    assert items[0]["canonical_url"]
    assert items[0]["content"] == ""
    assert items[0]["source_updated_at"] is None
    assert items[0]["extra_state"] == "checked"
    assert items[0]["image_state"] == "none"
    assert items[0]["title_via"] == "html:link_text"
    assert items[0]["summary_via"] == "html:absent"
    assert items[0]["updated_via"] == "html:absent"
    assert items[0]["published_via"] == "html:time"
    assert items[1]["published_at"] is None
    assert items[1]["content"] == ""


def test_html_list_source_accepts_the_page():
    source = get_source("html_list")
    report = source.describe(200, PAGE, "https://example.com/blog")
    assert report["accepted"] is True
    assert report["titles"][0] == "A new model release"


def test_empty_page_is_rejected():
    source = get_source("html_list")
    report = source.describe(200, b"<html><body><p>Hello</p></body></html>", "https://example.com")
    assert report["accepted"] is False
    assert "文章链接" in report["message"]


def test_unknown_kind_still_raises():
    try:
        get_source("future")
    except UnknownSource as exc:
        assert "future" in str(exc)
    else:
        raise AssertionError("unknown kind should fail")
