import pytest

from news_board.extract import extract_text, looks_like_menu
from news_board.feeds import canonicalize, lede_text, parse_rss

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


def test_feed_with_dtd_is_rejected():
    data = (
        b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "boom">]>'
        b"<rss><channel><item><title>&a;</title>"
        b"<link>https://example.com/1</link></item></channel></rss>"
    )
    with pytest.raises(ValueError, match="DTD"):
        parse_rss(data, "https://feeds.example/a")


def test_billion_laughs_is_rejected_before_parsing():
    data = (
        b'<!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">'
        b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
        b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">]><r>&c;</r>'
    )
    with pytest.raises(ValueError, match="DTD"):
        parse_rss(data, "https://feeds.example/a")


def test_cdata_doctype_text_is_not_rejected():
    data = (
        b"<rss><channel><item>"
        b"<title><![CDATA[<!DOCTYPE html> tutorial]]></title>"
        b"<link>https://example.com/1</link></item></channel></rss>"
    )
    items = parse_rss(data, "https://feeds.example/a")
    assert len(items) == 1
    assert items[0]["title"] == "tutorial"


def test_utf16_feed_with_dtd_is_rejected():
    xml = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE rss [<!ENTITY a "x">]><rss/>'
    with pytest.raises(ValueError, match="DTD"):
        parse_rss(xml.encode("utf-16"), "https://feeds.example/a")


def test_rss_item_with_javascript_link_is_dropped():
    data = b"""<?xml version="1.0"?>
<rss><channel>
<item><title>bad</title><link>javascript:alert(1)</link></item>
<item><title>good</title><link>https://example.com/ok</link></item>
</channel></rss>"""
    items = parse_rss(data, "https://feeds.example/a")
    assert [item["title"] for item in items] == ["good"]


def test_atom_entry_with_data_link_is_dropped():
    data = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>bad</title><link rel="alternate" href="data:text/html,hi"/></entry>
<entry><title>good</title><link rel="alternate" href="https://example.com/ok"/></entry>
</feed>"""
    items = parse_rss(data, "https://feeds.example/a")
    assert [item["title"] for item in items] == ["good"]


def test_rss_items_keep_pubdate_and_canonical_links():
    items = parse_rss(RSS, "https://feeds.example.com/weather")
    assert items[0]["title"] == "Storm & flood"
    assert items[0]["summary"] == "Heavy rain"
    assert items[0]["published_at"] == "2026-11-09T01:02:03Z"
    assert items[0]["canonical_url"] == "https://example.com/story?id=7"
    assert items[1]["canonical_url"] == "https://feeds.example.com/local/story"
    assert items[1]["published_at"] is None
    assert items[0]["source_updated_at"] is None
    assert items[1]["source_updated_at"] is None


def test_update_time_does_not_become_the_publish_time():
    feed = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel>
    <item>
      <title>Both</title>
      <link>https://example.com/both</link>
      <pubDate>Mon, 09 Nov 2026 01:02:03 GMT</pubDate>
      <updated>2026-11-18T00:53:51Z</updated>
    </item>
    <item>
      <title>Only update</title>
      <link>https://example.com/only</link>
      <modified>2026-11-18T00:53:51Z</modified>
    </item>
    </channel></rss>
    """
    items = parse_rss(feed, "https://feeds.example.com/weather")
    assert items[0]["published_at"] == "2026-11-09T01:02:03Z"
    assert items[0]["source_updated_at"] == "2026-11-18T00:53:51Z"
    assert items[1]["published_at"] is None
    assert items[1]["source_updated_at"] == "2026-11-18T00:53:51Z"


def test_description_stays_a_lede_when_encoded_is_the_article():
    lede = "South Africa is moving forward on plans to install 5.2 gigawatts."
    article = "<p>" + ("The plant would supply the grid. " * 20) + "</p>"
    data = f"""<?xml version="1.0"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
<title>Nuclear plan</title>
<link>https://example.com/nuclear</link>
<description>{lede}</description>
<content:encoded><![CDATA[{article}]]></content:encoded>
</item></channel></rss>""".encode()
    item = parse_rss(data, "https://feeds.example/a")[0]
    assert item["summary"] == lede
    assert "supply the grid" in item["content"]
    assert "<p>" not in item["content"]


def test_lede_keeps_a_paragraph_and_drops_a_read_more_tail():
    title = "Nuclear plan"
    paragraph = (
        "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    )
    assert lede_text(title, paragraph + " Read the full story on Example.") == paragraph
    assert lede_text(title, "Read more") == ""
    assert lede_text(title, "Heavy rain and outages") == ""
    assert lede_text(title, title) == ""


def test_canonical_url_drops_fragment_default_port_and_empty_path():
    assert canonicalize("https://Example.com:443") == "https://example.com/"


def test_short_html_is_not_treated_as_an_article_by_the_caller_threshold():
    html = b"<html><body><article><script>var x=1</script><p>Too short</p></article></body></html>"
    assert "var x" not in extract_text(html)
    assert extract_text(html) == "Too short"


def test_page_without_an_article_region_is_empty():
    html = b"<html><body><p>Only the page shell</p></body></html>"
    assert extract_text(html) == ""


def test_navigation_list_is_not_an_article():
    links = "".join(f"<a>{name}</a>" for name in (
        "Home", "Oil Prices", "Oil Futures", "Rig Count", "Energy",
        "Crude Oil", "Natural Gas", "Coal", "Company News",
    ))
    html = f"<html><body><main>{links}</main></body></html>".encode()
    assert extract_text(html) == ""
    labels = ["Home", "Oil Prices", "Oil Futures", "Rig Count", "Energy", "Crude Oil"]
    assert looks_like_menu("\n".join(labels))
    article = (
        "The Senate opened an investigation into the oil trading contract "
        "and asked for the documents by December."
    )
    assert looks_like_menu("\n".join(labels + [article]))
    assert not looks_like_menu(article)


def test_article_text_is_preferred_over_navigation():
    body = "A" * 180
    article = "B" * 240
    html = f"<html><body><nav>{body}</nav><article>{article}</article></body></html>".encode()
    text = extract_text(html)
    assert text == article
    assert len(text) >= 200
