import base64
import json
from pathlib import Path

import pytest

from news_board.extract import extract_text, looks_like_menu, page_assets
from news_board.feeds import (
    article_url,
    batch_article,
    canonicalize,
    google_stamp,
    lede_text,
    parse_rss,
    strip_subscription_tail,
    qualified_feed_body,
    subscription_record,
)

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


def test_subscription_record_shares_one_shape_and_drops_a_copied_body():
    item = subscription_record(
        title="",
        summary="same text",
        content="same text",
        source_url="https://Example.com/a?utm_source=x",
        published_at=None,
        source_updated_at=None,
    )
    assert item["title"] == "https://Example.com/a?utm_source=x"
    assert item["extra_state"] == "checked"
    assert item["image_state"] == "none"
    assert item["categories"] == []
    assert item["content"] == ""
    assert item["summary"] == "same text"
    assert item["source_url"] == "https://Example.com/a?utm_source=x"
    assert item["canonical_url"] == "https://example.com/a"
    assert item["published_at"] is None
    assert item["source_updated_at"] is None


def test_qualified_feed_body_keeps_a_long_article_and_fills_an_empty_summary():
    article = "The plant would supply the grid. " * 20
    body, summary = qualified_feed_body(article, "A short lede.", 200)
    assert body == article.strip()
    assert summary == "A short lede."
    body, summary = qualified_feed_body("too short", "", 200)
    assert body == ""
    assert summary == "too short"
    menu = "\n".join(["x" * 40] * 8)
    body, summary = qualified_feed_body(menu, "", 200)
    assert body == ""
    assert summary == menu


CHALLENGE = """
Why am I seeing this?
Close
This page runs a brief security check to confirm you are not a bot.
The verification is automatic and typically completes within a few seconds. No action is required on your part.
Cookies must be enabled for this site: the result of the check is stored in one.
This check is powered by
, a collaborative cybersecurity platform.
"""

READING_LIST = """
The tug of war for Americans' wallets is turning grocery stocks into a battleground
3 min read
Don't look now, but the yield curve is close to inverting again
3 min read
Fresh AI financing fears and Fed woes send stocks plummeting
4 min read
Citi says the stock market sell-off is masking signs of a resilient US economy
3 min read
"""

DATED_LIST = """
December 10, 2026
Iran orders a shutdown amid the energy crisis
The cabinet met exporters and the note ended there. The evening session was postponed...
December 9, 2026
UNICEF marks an anniversary in Pristina
With a solemn ceremony in Pristina, the anniversary was marked. The event began with...
December 8, 2026
A road project returns to the council agenda
The visit ended without a second session. Officials left the hall...
"""


def test_challenge_and_other_story_lists_do_not_become_the_feed_body():
    body, summary = qualified_feed_body(CHALLENGE, "A short lede.", 200)
    assert body == ""
    assert summary == "A short lede."
    body, summary = qualified_feed_body(CHALLENGE, "", 200)
    assert body == ""
    assert summary == ""
    body, summary = qualified_feed_body(READING_LIST, "The holding note.", 200)
    assert body == ""
    assert summary == "The holding note."
    body, summary = qualified_feed_body(DATED_LIST, "", 200)
    assert body == ""
    assert summary == ""
    article = (
        "The survey teams finished the last boreholes along the river. "
        "On December 10, 2026 the ministry said the work had covered the northern site. "
        "Crews stayed through the night so the grid connection could be marked. "
        "A portal once asked a visitor to confirm they are not a bot before a map download. "
    ) * 3
    body, summary = qualified_feed_body(article, "A short lede.", 200)
    assert body == article.strip()
    assert summary == "A short lede."


def test_rss_does_not_keep_encoded_text_that_copies_the_description():
    data = b"""<?xml version="1.0"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
<title>Note</title>
<link>https://example.com/note</link>
<description>Hello there</description>
<content:encoded>Hello there</content:encoded>
</item></channel></rss>"""
    item = parse_rss(data, "https://feeds.example/a")[0]
    assert item["summary"] == "Hello there"
    assert item["content"] == ""
    assert item["source_updated_at"] is None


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


def test_stored_summary_and_body_drop_a_generic_subscription_tail():
    article = "The plant would supply the grid during the evening peak. " * 8
    title = "Austria shifts renewable energy subsidies toward battery storage"
    tail = f" The post {title} appeared first on pv magazine Global."
    item = subscription_record(
        title=title,
        summary="A short subsidy note." + tail,
        content="<p>" + article + "Extra detail about the subsidy rule." + tail + "</p>",
        source_url="https://example.com/storage",
        published_at=None,
        source_updated_at=None,
        author="Brian Publicover",
    )
    assert "appeared first on" not in item["summary"].casefold()
    assert "appeared first on" not in item["content"].casefold()
    assert "pv magazine" not in item["summary"].casefold()
    assert "pv magazine" not in item["content"].casefold()
    assert "the post" not in item["summary"].casefold()
    assert "the post" not in item["content"].casefold()
    assert item["summary"] == "A short subsidy note."
    assert item["content"].startswith("The plant would supply the grid")
    assert item["content"].endswith("Extra detail about the subsidy rule.")
    assert item["author"] == "Brian Publicover"
    kept = strip_subscription_tail(
        "The post was reviewed in the body. The post Some Other Title",
        title,
    )
    assert kept == "The post was reviewed in the body. The post Some Other Title"
    bare = subscription_record(
        title="Note",
        summary="阅读全文",
        content="Read more",
        source_url="https://example.com/tail",
        published_at=None,
        source_updated_at=None,
    )
    assert bare["summary"] == ""
    assert bare["content"] == ""


def test_lede_keeps_a_paragraph_and_drops_a_read_more_tail():
    title = "Nuclear plan"
    paragraph = (
        "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    )
    assert lede_text(title, paragraph + " Read the full story on Example.") == paragraph
    assert lede_text(title, "Read more") == ""
    assert lede_text(title, "Heavy rain and outages") == ""
    assert lede_text(title, title) == ""


def _token(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def test_article_url_keeps_a_publisher_link_and_reads_an_embedded_one():
    assert article_url("https://example.com/story?id=7") == "https://example.com/story?id=7"
    token = _token(b"note https://example.com/story tail")
    google = f"https://news.google.com/rss/articles/{token}?oc=5"
    assert article_url(google) == "https://example.com/story"


def test_article_url_rejects_search_pages_google_targets_and_bad_tokens():
    assert article_url("https://news.google.com/rss/search?q=energy+crisis") == ""
    token = _token(b"https://news.google.com/rss/articles/again")
    assert article_url(f"https://news.google.com/rss/articles/{token}") == ""
    assert article_url("https://news.google.com/rss/articles/%%%") == ""
    assert (
        article_url("https://www.google.com/url?url=https://example.com/story&q=https://other.example/a")
        == "https://example.com/story"
    )
    wrapped = "https://www.google.com/url?url=https://www.google.com/url%3Fq%3Dhttps://example.com/story"
    assert article_url(wrapped) == ""


def test_batch_response_yields_an_offsite_url_or_empty():
    inner = json.dumps(["garturlres", "https://example.com/story", 1], separators=(",", ":"))
    ready = (")]}'\n\n" + json.dumps([["wrb.fr", "Fbv4je", inner, None, None, None, "generic"]])).encode()
    assert batch_article(ready) == ("https://example.com/story", "ready")
    empty = b")]}'\n\n" b'[["wrb.fr","Fbv4je",null,null,null,[3],"generic"]]'
    assert batch_article(empty) == ("", "empty")
    assert batch_article(b"not-json") == ("", "broken")
    assert google_stamp('<c-wiz data-n-a-ts="1796950935" data-n-a-sg="abc">') == (
        "1796950935",
        "abc",
    )
    assert google_stamp("<html></html>") == ("", "")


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


def test_shared_record_strips_tags_and_leaves_the_link():
    item = subscription_record(
        title="<b>Grid &amp; storm</b>",
        summary="<i>A short note</i>",
        content="<p>" + ("The plant kept running. " * 20) + "</p>",
        source_url="https://example.com/a?q=1&amp;ok=2",
        published_at=None,
        source_updated_at=None,
    )
    assert item["title"] == "Grid & storm"
    assert item["summary"] == "A short note"
    assert "<" not in item["content"]
    assert item["source_url"] == "https://example.com/a?q=1&amp;ok=2"
    body, summary = qualified_feed_body(item["content"], item["summary"], 200)
    assert body
    assert summary == "A short note"
    tags = "<br>" * 80
    empty, filled = qualified_feed_body(
        subscription_record(
            title="Tagged",
            summary="",
            content=tags,
            source_url="https://example.com/tags",
            published_at=None,
            source_updated_at=None,
        )["content"],
        "",
        200,
    )
    assert empty == ""
    assert filled == ""


def test_rss_reads_author_media_and_marks_a_bare_item_checked():
    full = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"
     xmlns:media="http://search.yahoo.com/mrss/">
<channel><language>en</language>
<item>
  <title>Pipeline notice</title>
  <link>https://example.com/pipe</link>
  <description>A line broke.</description>
  <dc:creator>Ada Lovelace</dc:creator>
  <category>Energy</category>
  <category>Grid</category>
  <guid>pipe-1</guid>
  <source url="https://publisher.example">Publisher</source>
  <comments>https://example.com/pipe/comments</comments>
  <enclosure url="https://cdn.example/a.jpg" type="image/jpeg"/>
  <media:content url="https://cdn.example/b.mp4" type="video/mp4"/>
  <media:thumbnail url="https://cdn.example/c.jpg"/>
</item>
</channel></rss>"""
    item = parse_rss(full, "https://feeds.example/a")[0]
    assert item["author"] == "Ada Lovelace"
    assert item["categories"] == ["Energy", "Grid"]
    assert item["source_guid"] == "pipe-1"
    assert item["language"] == "en"
    assert item["rss_source_name"] == "Publisher"
    assert item["rss_source_url"] == "https://publisher.example"
    assert item["comments_url"] == "https://example.com/pipe/comments"
    assert item["source_url"] == "https://example.com/pipe"
    assert [asset["role"] for asset in item["assets"]] == ["enclosure", "media", "thumbnail"]
    assert item["image_state"] == "present"
    assert item["extra_state"] == "checked"
    assert item["title_via"] == "rss:title"
    assert item["summary_via"] == "rss:description"
    assert item["link_via"] == "rss:link"
    bare = b"""<?xml version="1.0"?><rss><channel><item>
<title>Only</title><link>https://example.com/only</link>
</item></channel></rss>"""
    empty = parse_rss(bare, "https://feeds.example/a")[0]
    assert empty["extra_state"] == "checked"
    assert empty["author"] == ""
    assert empty["categories"] == []
    assert empty["source_guid"] == ""
    assert empty["rss_source_url"] == ""
    assert empty["comments_url"] == ""
    assert empty["image_state"] == "none"
    assert empty["summary_via"] == "rss:absent"
    assert empty["published_via"] == "rss:absent"
    assert empty["updated_via"] == "rss:absent"


def test_json_list_strips_tags_and_records_absent_fields():
    from news_board.sources.json_list import parse_list

    article = "<p>" + ("The refinery stayed open. " * 20) + "</p>"
    payload = json.dumps(
        [
            {
                "title": "<b>Hello</b> world",
                "url": "https://example.com/a",
                "summary": "<i>Short</i>",
                "body": article,
            }
        ]
    ).encode()
    item = parse_list(payload, "https://example.com/feed")[0]
    assert item["title"] == "Hello world"
    assert item["summary"] == "Short"
    assert "<" not in item["content"]
    body, _summary = qualified_feed_body(item["content"], item["summary"], 200)
    assert "refinery" in body
    assert item["extra_state"] == "checked"
    assert item["author"] == ""
    assert item["image_state"] == "none"
    assert item["title_via"] == "json:title"
    assert item["summary_via"] == "json:summary"
    assert item["updated_via"] == "json:absent"
    missing = parse_list(
        json.dumps([{"title": "Bare title", "url": "https://example.com/b"}]).encode(),
        "https://example.com/feed",
    )[0]
    assert missing["summary_via"] == "json:absent"
    assert missing["published_via"] == "json:absent"
    assert missing["content"] == ""


def test_short_links_are_a_host_class():
    from news_board.feeds import publisher_landing, short_link

    assert short_link("https://t.co/R4fV4hZpxx")
    assert short_link("https://bit.ly/abc")
    assert not short_link("https://publisher.example/story")
    assert publisher_landing("https://publisher.example/story") == "https://publisher.example/story"
    assert publisher_landing("https://t.co/R4fV4hZpxx") == ""
    assert publisher_landing("https://news.google.com/rss/articles/abc") == ""


def test_page_assets_collect_img_and_og_image():
    html = b"""<html><head>
<meta property="og:image" content="https://cdn.example/og.jpg"/>
</head><body><article>
<img src="/photos/one.jpg"/>
<img src="https://cdn.example/two.png"/>
</article></body></html>"""
    assets = page_assets(html, "https://news.example/story")
    urls = {(item["role"], item["url"]) for item in assets}
    assert ("meta", "https://cdn.example/og.jpg") in urls
    assert ("page", "https://news.example/photos/one.jpg") in urls
    assert ("page", "https://cdn.example/two.png") in urls


def test_page_assets_drop_chrome_and_keep_the_article_image():
    html = b"""<html><head>
<meta property="og:image" content="https://cdn.example/og.jpg"/>
<meta property="og:image" content="https://cdn.example/logo.png"/>
</head><body>
<header><img src="/assets/logo.svg"/></header>
<img src="https://www.facebook.com/tr?id=1" width="1" height="1"/>
<img class="share-icon" src="/icons/share.png"/>
<aside><img src="/related/thumb.jpg"/></aside>
<article><img src="/photos/story.jpg"/></article>
<img src="/pixel.gif" width="16" height="16"/>
</body></html>"""
    assets = page_assets(html, "https://news.example/story")
    urls = {(item["role"], item["url"]) for item in assets}
    assert urls == {
        ("meta", "https://cdn.example/og.jpg"),
        ("page", "https://news.example/photos/story.jpg"),
    }


def test_page_assets_without_an_article_region_keep_the_body_image():
    html = b"""<html><body>
<header><img src="/assets/logo.svg"/></header>
<div><img src="/photos/story.jpg"/></div>
</body></html>"""
    assets = page_assets(html, "https://news.example/story")
    assert {(item["role"], item["url"]) for item in assets} == {
        ("page", "https://news.example/photos/story.jpg"),
    }


def test_page_assets_does_not_read_enclosure_addresses():
    html = b"""<article><img src="/photos/story.jpg"/></article>
<enclosure url="https://www.energy-storage.news/wp-content/uploads/2026/12/Screenshot-143-766x290.png"/>"""
    assets = page_assets(html, "https://news.example/story")
    assert [item["url"] for item in assets] == ["https://news.example/photos/story.jpg"]
    item = parse_rss(
        b"""<?xml version="1.0"?><rss version="2.0"><channel><item>
<title>Battery</title><link>https://www.energy-storage.news/story</link>
<enclosure url="https://www.energy-storage.news/wp-content/uploads/2026/12/Screenshot-143-766x290.png" type="image/png"/>
</item></channel></rss>""",
        "https://www.energy-storage.news/feed/",
    )[0]
    assert item["assets"] == [
        {
            "role": "enclosure",
            "url": "https://www.energy-storage.news/wp-content/uploads/2026/12/Screenshot-143-766x290.png",
            "mime": "image/png",
        }
    ]


def test_saved_publisher_pages_drop_placeholder_default_and_stream_thumbs():
    root = Path(__file__).parent / "fixtures" / "page-assets"
    pages = {
        "1127-scmp": "https://www.scmp.com/week-asia/explained/article/3377670/southeast-asia-wants-nuclear-power-ai-data-centres-who-will-run-reactors",
        "1128-tradingview": "https://www.tradingview.com/news/tradingview:77f1ab2143a44:0-traction-uranium-corp-trac-upsizes-flow-through-placement-to-c-561-000/",
        "1130-intellinews": "https://www.intellinews.com/pdvsa-to-repair-colombian-section-of-gas-pipeline/",
        "1131-yahoo": "https://www.yahoo.com/news/us/articles/more-frat-trouble-pipeline-pause-230439240.html",
        "1133-akipress": "https://akipress.com/news:935862:Putin_says_Russia_faces_slight_fuel_shortage,_turns_to_imports_amid_refinery_attacks/",
    }
    found = {
        name: page_assets((root / f"{name}.html").read_bytes(), url)
        for name, url in pages.items()
    }

    scmp = found["1127-scmp"]
    scmp_pages = [item["url"] for item in scmp if item["role"] == "page"]
    assert any("7a4fa670" in item["url"] and item["role"] == "meta" for item in scmp)
    assert any("7a4fa670" in url for url in scmp_pages)
    assert any("f7207519" in url for url in scmp_pages)
    assert any("75d76601" in url for url in scmp_pages)
    assert "generic" in next(item["url"] for item in scmp if item["role"] == "meta")

    assert found["1128-tradingview"] == []

    intel = " ".join(item["url"] for item in found["1130-intellinews"])
    assert "placeholder.jpg" not in intel
    assert "story-pic" not in intel

    yahoo = found["1131-yahoo"]
    assert any(item["role"] == "meta" and "resizefill_w1200" in item["url"] for item in yahoo)
    assert any(item["role"] == "page" and "resizefill_w1200" in item["url"] for item in yahoo)
    assert not any("smartcrop" in item["url"] for item in yahoo)

    aki = {(item["role"], item["url"]) for item in found["1133-akipress"]}
    assert aki == {
        ("meta", "https://cdn-1.aki.kg/cdn-st-0/qiY/B/9/en-935862.1796959555.b.jpg"),
        ("page", "https://cdn-1.aki.kg/cdn-st-0/qiY/B/9/en-935862.1796959555.b.jpg"),
    }
