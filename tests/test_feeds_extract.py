from news_board.extract import extract_text
from news_board.feeds import canonicalize, parse_rss

RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel>
<item>
  <title>Storm &amp; flood</title>
  <link>https://Example.com/story?utm_source=rss&amp;id=7#top</link>
  <pubDate>Mon, 09 Nov 2026 01:02:03 GMT</pubDate>
  <description><![CDATA[<p>Heavy rain</p>]]></description>
</item>
<item>
  <title>Relative</title>
  <link>/local/story</link>
</item>
</channel></rss>
"""


def test_rss_items_keep_pubdate_and_canonical_links():
    items = parse_rss(RSS, "https://feeds.example.com/weather")
    assert items[0]["title"] == "Storm & flood"
    assert items[0]["summary"] == "Heavy rain"
    assert items[0]["published_at"] == "2026-11-09T01:02:03Z"
    assert items[0]["canonical_url"] == "https://example.com/story?id=7"
    assert items[1]["canonical_url"] == "https://feeds.example.com/local/story"
    assert items[1]["published_at"] is None


def test_canonical_url_drops_fragment_default_port_and_empty_path():
    assert canonicalize("https://Example.com:443") == "https://example.com/"


def test_short_html_is_not_treated_as_an_article_by_the_caller_threshold():
    html = b"<html><body><script>var x=1</script><p>Too short</p></body></html>"
    assert "var x" not in extract_text(html)
    assert extract_text(html) == "Too short"


def test_article_text_is_preferred_over_navigation():
    body = "A" * 180
    article = "B" * 240
    html = f"<html><body><nav>{body}</nav><article>{article}</article></body></html>".encode()
    text = extract_text(html)
    assert text == article
    assert len(text) >= 200
