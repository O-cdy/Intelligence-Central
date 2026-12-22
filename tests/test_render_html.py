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
                "topics": [{"id": "outage", "name": "停电"}],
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
        topic_catalog=[{"id": "outage", "name": "停电"}],
    )


def test_score_label_uses_the_name_for_the_interface_language():
    assert "goal.name_en" in TEMPLATE
    assert 'if (uiLang === "en") return en ||' in TEMPLATE
    assert "TAG_EN" not in TEMPLATE
    assert "tag.name_en || row.name_en" in TEMPLATE
    assert 'id="pane-jump"' in TEMPLATE


def test_list_card_omits_the_score_reason():
    listing = TEMPLATE.split("function drawList", 1)[1].split("function ", 1)[0]
    assert "${reason}" not in listing
    section = TEMPLATE.split("function readingScoreSection", 1)[1].split("function ", 1)[0]
    assert "item.readings" in section
    assert "reading.reason" in section
    reading = TEMPLATE.split("function readingHtml", 1)[1].split("function ", 1)[0]
    assert "detailHead(view)" in reading
    assert "readingScoreSection(item)" not in reading


def test_day_row_sticks_inside_the_list_and_folds():
    listing = TEMPLATE.split("function drawList", 1)[1].split("function ", 1)[0]
    assert 'class="day-mark"' in listing
    assert "aria-expanded" in listing
    assert "aria-controls" in listing
    assert 'type="button"' in listing
    assert 'parts.week + " · "' in listing
    assert "foldedDays.has" in listing
    assert "is-folded" in listing
    assert "day-items" in listing
    mark = TEMPLATE.split(".day-mark {", 1)[1].split("}", 1)[0]
    assert "position: sticky" in mark
    assert "position: fixed" not in mark
    folded = TEMPLATE.split(".day.is-folded .day-items", 1)[1].split("}", 1)[0]
    assert "display: none" in folded
    assert "foldedDays" in TEMPLATE
    assert "data-day=" in listing


def test_pager_can_choose_a_page_size():
    assert "function listPageSize(" in TEMPLATE
    assert "[10, 20, 50]" in TEMPLATE
    assert 'pageSizeId: "page-size"' in TEMPLATE
    assert 'params.set("size"' in TEMPLATE
    listing = TEMPLATE.split("function drawList", 1)[1].split("function ", 1)[0]
    assert "listPageSize()" in listing
    assert "snapshot.page_size || 10" not in listing
    opened = TEMPLATE.split("function placeOpen", 1)[1].split("function ", 1)[0]
    assert "listPageSize()" in opened


def test_peek_opens_before_the_reading_page():
    assert 'id="peek"' in TEMPLATE
    assert "function drawPeek" in TEMPLATE
    assert "peekExpand" in TEMPLATE
    assert '"peek-prev"' in TEMPLATE
    assert '"read-prev"' in TEMPLATE
    assert "state.peek = card.dataset.id" in TEMPLATE
    assert 'params.get("item")' in TEMPLATE
    assert "state.peek = state.item ? \"\"" in TEMPLATE
    assert 'params.set("item", state.item)' in TEMPLATE
    assert 'params.set("peek", state.peek)' in TEMPLATE
    assert "Math.floor(index / listPageSize())" in TEMPLATE
    assert "ArrowLeft" in TEMPLATE
    peek = TEMPLATE.split("function drawPeek", 1)[1].split("function ", 1)[0]
    assert "sourceActions(view)" in peek
    assert "detailHead(view)" in peek
    assert "readingBody(view)" in peek
    assert "peek-foot" in peek
    foot = peek.split("const foot", 1)[1].split(";", 1)[0]
    assert "read-clock" not in foot
    assert "topics" not in foot
    assert 'id="peek-expand"' in peek or "peek-expand" in peek
    assert "readingLangSwitch" not in peek
    assert "reading.reason" not in peek


def test_template_guards_non_http_source_links():
    assert "function usableSourceUrl" in TEMPLATE
    assert "/^https?:\\/\\//i.test(value)" in TEMPLATE
    assert "sourceLink(item)" not in TEMPLATE
    actions = TEMPLATE.split("function sourceActions", 1)[1].split("function ", 1)[0]
    assert "view.sourceUrl" in actions
    assert "publisher_url" not in actions
    assert "data-copy-url" in actions
    assert 'componentEnabled("copyLink")' in actions
    listing = TEMPLATE.split("function drawList", 1)[1].split("function ", 1)[0]
    assert "sourceActions(view)" in listing
    assert 'closest("a, button")' in TEMPLATE
    reading = TEMPLATE.split("function readingHtml", 1)[1].split("function ", 1)[0]
    assert "readingBody(view)" in reading
    assert "detailHead(view)" in reading
    assert "publisher_url" not in reading
    view = TEMPLATE.split("function itemView", 1)[1].split("function ", 1)[0]
    assert "body_text" in view
    assert "body_zh" not in view
    assert 'goal === "pv"' not in view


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
    assert 'class="day${folded' in html
    assert 'class="dot"' in html
    assert 'id="nav-geo"' not in html
    assert 'data-card="glance"' in html
    assert 'id="kpi-row"' in html
    assert "Segoe UI" in html
    assert "Palatino Linotype" not in html
    assert "news-board-cards-v2" not in TEMPLATE
    assert "pointer-events:none" not in TEMPLATE
    assert "pointercancel" not in TEMPLATE
    assert 'id="country-count"' in html
    assert 'id="map-legend"' in html
    assert "rank-bar" in html
    assert "来自 {n} 个源" in html
    assert html.index('data-card="glance"') < html.index('data-card="map"')
    assert 'data-card="feed"' in html
    assert "编辑布局" not in html
    assert "恢复布局" not in html
    assert "完成编辑" not in html
    assert "openInTimeline" not in html
    assert 'id="tab-geo"' not in html
    assert 'id="tab-timeline"' not in html
    assert "setUpdatedAt" in TEMPLATE
    assert "exportHref" in TEMPLATE
    assert "查看原文" in html
    assert "Fetched storm body" in html
    assert "do not embed this body" not in html
    assert '"id": 7' in html
    assert "返回列表" in html
    assert 'id="reader"' in html
    assert 'class="read-page"' in html
    assert 'class="read-layout"' in html
    assert 'class="read-modal"' not in html
    assert "全文译文还没有，这里是抓到的原文。" not in html
    assert "max-width:46%" not in html
    assert ".pager[hidden] { display:none; }" in html
    assert "停电" in html
    assert 'id="goal"' not in html
    assert "oh_news_project_id" in html
    assert "onProjectChange" in html
    assert 'id="filters-more-toggle"' in html
    assert 'id="time-panel"' in html
    assert 'id="time-more"' not in html
    assert 'id="time-current"' in html
    assert 'data-range="${value}"' in html
    assert "本月" in html
    assert "近3月" in html
    assert 'data-range="today"' not in html
    assert "cursor:pointer" in html
    assert 'id="view-heading"' in html
    assert 'id="view-heading" data-i18n="globalNews"' not in html
    assert "国界按当前结果着色" not in html
    assert "卡片时间均为北京时间" not in html
    assert 'id="continent"' in html
    assert 'id="tag-filter"' in html
    assert 'taskScore: "{task} | {n} 分"' in html
    assert "function topicIndex" in html
    assert "data-branch=" in html
    assert "tree-toggle" in html
    assert 'data-read-lang="${value}"' in html
    assert 'if (value == null || value === "" || value === "any") return ""' in html
    assert 'value === "any"' in html
    assert 'params.set("min", "any")' in html
    assert "Object.values(item.readings || {})" in html
    assert '["zh", "contentZh"], ["en", "contentEn"]' in html
    assert "contentSrc" not in html
    assert "function readingBody" in html
    assert "这条还没有英文全文" not in html
    assert "这条还没有英文" in html
    assert "这条没有要点" in html
    assert "这条还没有要点" not in html
    assert "No brief" in html
    assert "No brief yet" not in html
    brief_fn = TEMPLATE.split("function cardBrief", 1)[1].split("function ", 1)[0]
    assert "return original" not in brief_fn
    assert "COPY[mode]" in brief_fn
    assert ".noBrief" in brief_fn
    assert 'brief_grade === "lede"' in brief_fn
    assert ".ledeLead" in brief_fn
    assert "新闻中心" in html
    assert "Intelligence Central" in html
    assert "globalShort" in html
    assert "全球新闻" in html
    assert "__CHANGELOG__" in TEMPLATE
    assert "__CHANGELOG__" not in html
    assert "updated-note" in TEMPLATE
    assert "function updateNote" in TEMPLATE
    assert '"updated_date": ""' in html
    assert "一条新闻，从订阅收到阅读页" in html
    assert "没有足够原文时不写要点" not in html
    assert "卡片可以拖完再松手" not in html
    assert "store.py" not in html
    assert 'id="nav-log"' not in html
    assert "mountOhTopbar" in html
    assert 'data-theme="system"' in html
    assert 'id="oh-topbar-host"' in html
    assert 'id="open-settings"' not in html
    assert "#18202b" not in html
    marker = '<section class="board-card" data-card="feed">'
    feed = TEMPLATE.split(marker, 1)[1].split("</section>", 1)[0]
    assert 'id="lang"' not in feed
    assert "function readingLangSwitch" in TEMPLATE
    assert 'params.set("lang"' not in TEMPLATE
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


def test_reader_readability_keeps_stats_and_catalog():
    assert "const H_KPI = 252" in TEMPLATE
    assert "grid-template-columns:minmax(0,1fr)" in TEMPLATE
    assert "function allListGroups" in TEMPLATE
    assert "data-page=" in TEMPLATE
    assert "priorCount" in TEMPLATE
    assert "tree-heading" in TEMPLATE
    assert "render: newsCardHtml" in TEMPLATE
    assert "listKeys" in TEMPLATE
    assert "day-items::before" not in TEMPLATE
    listing = TEMPLATE.split("function drawList", 1)[1].split("function ", 1)[0]
    assert "sourceActions(view)" in listing
    assert "allListGroups(items)" in listing
    tree = TEMPLATE.split("function topicTreeHtml", 1)[1].split("function ", 1)[0]
    assert 'goal === "pv"' not in tree


def test_source_actions_are_one_icon_row():
    actions = TEMPLATE.split("function sourceActions", 1)[1].split("function ", 1)[0]
    assert 'icon("external")' in actions
    assert 'icon("copy")' in actions
    assert "publisher_url" not in actions
    assert 'goal === "pv"' not in actions
    assert "flex-wrap:nowrap" in TEMPLATE
    assert "white-space:nowrap" in TEMPLATE
    assert "function displayLayer" in TEMPLATE
    assert "function previousWindow" in TEMPLATE
