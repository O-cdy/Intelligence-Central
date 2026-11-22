from pathlib import Path

from news_board.render import build_snapshot, render_html

ROOT = Path(__file__).parents[1]
TEMPLATE = (ROOT / "templates" / "board.html").read_text(encoding="utf-8")


def snapshot():
    return build_snapshot(
        [
            {
                "title": "Storm hits",
                "title_zh": "风暴来袭",
                "summary": "Heavy rain",
                "summary_zh": "多地停电。",
                "country_code": "US",
                "score": 4,
                "storage_positive": 1,
                "source_name": "Fox Weather",
                "published_at": "2026-11-09T01:00:00Z",
                "source_url": "https://example.com/storm",
                "status": "ok",
                "id": 7,
                "body_status": "ok",
                "body_text": "Fetched storm body",
                "attributes": {"news_type": "灾害"},
                "tags": [{"id": "outage", "name": "停电"}],
            },
            {
                "title": "Old item",
                "title_zh": "八天前的新闻",
                "status": "ok",
                "published_at": "2026-11-01T01:00:00Z",
                "source_name": "France 24",
                "source_url": "https://example.com/old",
                "id": 8,
                "body_status": "partial",
                "body_text": "do not embed this body",
            },
        ],
        generated_at="2026-11-09T02:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻日报",
        flag_label="利好储能",
        recent_days=7,
        page_size=10,
        attribute_filters=["news_type"],
        failed_feeds=[{"id": "ercc", "name": "ERCC", "error": "HTTP 500"}],
        tag_catalog=[{"id": "outage", "name": "停电"}],
    )


def test_template_guards_non_http_source_links():
    assert "!/^https?:\\/\\//i.test(item.source_url)" in TEMPLATE


def test_all_time_choice_shows_the_export_window():
    data = snapshot()
    data["export_days"] = 30
    html = render_html(data, TEMPLATE)
    assert "allWindow" in html
    assert "全部（近{days}日）" in html
    assert '"export_days": 30' in html
    data["export_days"] = None
    assert '"export_days": null' in render_html(data, TEMPLATE)


def test_board_contains_map_list_and_no_external_assets():
    html = render_html(snapshot(), TEMPLATE)
    assert 'id="world-map"' in html
    assert '"code":"US"' in html
    assert "ellipse" not in html
    assert "__WORLD_MAP__" not in html
    assert "风暴来袭" in html
    assert "Storm hits" in html
    assert "八天前的新闻" in html
    assert 'class="day"' in html
    assert 'class="dot"' in html
    assert 'id="nav-geo"' not in html
    assert 'data-card="feed"' in html
    assert "恢复布局" in html
    assert "分布" not in html
    assert "查看原文" in html
    assert "Fetched storm body" in html
    assert "do not embed this body" not in html
    assert '"id": 7' in html
    assert "返回列表" in html
    assert 'id="reader"' in html
    assert 'class="read-close"' in html
    assert "全文译文还没有，这里是抓到的原文。" in html
    assert "-webkit-line-clamp:2" in html
    assert "max-width:46%" not in html
    assert ".pager[hidden] { display:none; }" in html
    assert "停电" in html
    assert 'id="goal"' in html
    assert 'id="time-more"' in html
    assert 'id="time-current"' in html
    assert 'data-range="${value}"' in html
    assert "本月" in html
    assert "近3月" in html
    assert 'data-range="today"' not in html
    assert "cursor:pointer" in html
    assert 'id="view-heading" data-i18n="globalNews"' in html
    assert "国界按当前结果着色" not in html
    assert "卡片时间均为北京时间" not in html
    assert 'id="continent"' in html
    assert 'id="tag-filter"' in html
    assert 'data-lang="zh"' in html
    assert 'data-lang="en"' in html
    assert 'data-lang="src"' in html
    assert "这条还没有英文" in html
    assert "新闻中心" in html
    assert "News Central" in html
    assert "globalShort" in html
    assert "全球新闻" in html
    assert "__CHANGELOG__" in TEMPLATE
    assert "__CHANGELOG__" not in html
    assert "updated-note" in TEMPLATE
    assert "function updateNote" in TEMPLATE
    assert '"updated_date": ""' in html
    assert "一条新闻，从订阅收到阅读页" in html
    assert "store.py" not in html
    assert 'id="nav-log"' in html
    assert "重大更新" in html
    assert "通用配置" in html
    assert 'data-theme="system"' in html
    assert 'id="open-settings"' in html
    marker = '<section class="board-card" data-card="feed">'
    feed = TEMPLATE.split(marker, 1)[1].split("</section>", 1)[0]
    assert 'id="lang"' in feed
    assert "新闻日报" in html
    assert "上一页" in html
    assert "下一页" in html
    assert 'src="http' not in html
    assert "fonts.googleapis.com" not in html
    assert "unpkg.com" not in html
    assert "__BOARD_DATA__" not in html


def test_storage_label_is_present_only_as_data_for_positive_items():
    html = render_html(snapshot(), TEMPLATE)
    assert "利好储能" in html
    assert '"storage_positive": true' in html
    assert "灾害与极端天气新闻" not in TEMPLATE


def test_flag_label_can_be_turned_off():
    data = snapshot()
    data["flag_label"] = ""
    html = render_html(data, TEMPLATE)
    assert "利好储能" not in html
