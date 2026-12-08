import shutil
import subprocess
from pathlib import Path

from news_board.render import build_snapshot, render_html

ROOT = Path(__file__).parents[1]
TEMPLATE = (ROOT / "templates" / "board.html").read_text(encoding="utf-8")
SPEC = (Path(__file__).parent / "support" / "board_crop_spec.js").read_text(encoding="utf-8")


def _script_block() -> str:
    parts = TEMPLATE.split("<script>")
    return parts[-1].rsplit("</script>", 1)[0]


def test_template_registers_inline_components_and_dual_panes():
    assert 'id="pane-tabs"' in TEMPLATE
    assert 'id="tab-geo"' in TEMPLATE
    assert 'id="tab-timeline"' in TEMPLATE
    assert "全球分布" in TEMPLATE
    assert "事件追踪" in TEMPLATE
    assert 'id="excluded-hint"' in TEMPLATE
    assert "另有 {n} 条未纳入当前任务" in TEMPLATE
    assert "改回「全部」后仍受时间、国家等其它筛选影响，看见的条数可能少于 {n}" in TEMPLATE
    assert 'GEO_DEFAULT_ORDER = ["map", "rank", "feed"]' in TEMPLATE
    assert "news-board-cards-v2" in TEMPLATE
    assert 'if (id === "glance") return;' in TEMPLATE
    assert 'registerComponent("filters"' in TEMPLATE
    assert 'registerComponent("clusterGroup"' in TEMPLATE
    cluster = TEMPLATE.split('registerComponent("clusterGroup"', 1)[1].split(");", 1)[0]
    assert "enabled: false" in cluster
    assert "import(" not in TEMPLATE
    assert "还没打分" in TEMPLATE
    assert 'params.set("min", "any")' in TEMPLATE
    assert 'parseGoalParam(params.get("goal"))' in TEMPLATE
    assert 'params.set("goal", "all")' not in TEMPLATE
    assert "tabs.hidden = showingLog" in TEMPLATE
    assert 'state.view === "log"' in TEMPLATE
    apply_layout = TEMPLATE.split("function applyLayout", 1)[1].split("function ", 1)[0]
    assert "readLayout()" in apply_layout
    assert "GEO_DEFAULTS" in apply_layout
    assert "layoutHeight(" in apply_layout
    assert "refreshDefaultLayoutHeights()" in apply_layout
    assert "rawHeight === 148" not in TEMPLATE
    assert "rawHeight === 96" not in TEMPLATE
    assert "timelineAllChecked(selected)" in TEMPLATE
    assert 'selected.length === 1 ? "" : " checked"' not in TEMPLATE
    assert "height:1100px" not in TEMPLATE
    assert "height: 1100" not in TEMPLATE
    assert "computeDefaultHeights" in TEMPLATE
    assert "allocateCombo" in TEMPLATE
    assert "filters-more" in TEMPLATE
    assert "filters-more-toggle" in TEMPLATE
    assert "rankExpanded" in TEMPLATE
    assert "rank-expand" in TEMPLATE
    assert "geoContext" in TEMPLATE
    assert "is-combo" in TEMPLATE
    assert "row-gap: 0" in TEMPLATE
    assert "data-rank-label" in TEMPLATE
    assert ".filters-more[hidden]" in TEMPLATE
    assert 'id="time-more"' not in TEMPLATE
    assert "customDatesHtml()" in TEMPLATE
    assert "writing-mode:horizontal-tb" in TEMPLATE
    assert 'slice(0, 5)' in TEMPLATE or "rows.slice(0, 5)" in TEMPLATE
    assert "--h-map" in TEMPLATE
    assert "height:var(--h-map)" in TEMPLATE
    assert "grid-column:5 / span 8" in TEMPLATE or "span: 8" in TEMPLATE
    assert "grid-row:1;" in TEMPLATE or "grid-row:1 " in TEMPLATE
    assert "grid-row:2" in TEMPLATE
    assert 'card.style.gridRow = "1 / span 2"' in TEMPLATE
    assert 'card.style.gridRow = "1"' in TEMPLATE
    assert 'card.style.gridRow = "2"' in TEMPLATE
    assert "isDefault && !narrow" in TEMPLATE
    assert "gap:12px" in TEMPLATE
    assert "gap:16px" not in TEMPLATE.split(".board-grid {", 1)[1].split("}", 1)[0]
    assert "max-height:min(20vh, 180px)" in TEMPLATE
    assert "max-height:min(42vh" not in TEMPLATE
    assert "available < H_BOARD_MIN" in TEMPLATE
    assert "defaultCardHeight" in TEMPLATE
    assert "measureFeedTitleMin" in TEMPLATE
    assert "sanitizeStructMin" in TEMPLATE
    assert "safeColumnWidth" in TEMPLATE
    assert "wideDefault" in TEMPLATE
    assert "preserveAspectRatio=\"xMidYMid meet\"" in TEMPLATE
    assert "filter-bar .layout-bar button" in TEMPLATE
    assert "min-height:44px" in TEMPLATE
    assert ", .layout-bar { display:none; }" not in TEMPLATE
    assert "layoutResizeTimer" in TEMPLATE
    assert "if (readLayout()) return;" in TEMPLATE
    css_default = TEMPLATE.split(".board-grid.is-default", 1)[1].split("@media", 1)[0]
    assert "var(--h-map)" in css_default
    assert "1100px" not in css_default
    filters = TEMPLATE.split("function drawFilters", 1)[1].split("function ", 1)[0]
    assert "timelineAllChecked(selected)" in filters
    assert "timelineTaskChecked(selected, goal.id)" in filters
    assert "goalFilterSummary(selected, goals)" in filters
    reset = TEMPLATE.split('getElementById("layout-reset")', 1)[1].split("};", 1)[0]
    assert 'state.pane === "timeline"' in reset
    assert "function requestTimeline" in TEMPLATE
    assert "open-timeline-map" in TEMPLATE
    short_narrow = TEMPLATE.split("Short + narrow (CSS", 1)[1].split("</style>", 1)[0]
    assert "@media (max-width: 900px) and (max-height: 740px)" in short_narrow
    assert "#news-view .filter-bar" in short_narrow
    assert "flex-wrap: nowrap" in short_narrow
    assert "flex-direction: row" in short_narrow
    assert "#news-view .filter-bar .layout-bar" in short_narrow
    assert "min-height: 32px" in short_narrow
    assert ".board-card[data-card=\"feed\"] .card-head" in short_narrow


def test_export_snapshot_keeps_every_item_and_empty_goal_id():
    records = [
        {
            "title": "In task",
            "status": "ok",
            "published_at": "2026-11-09T01:00:00Z",
            "source_name": "Fox",
            "source_url": "https://example.com/a",
            "id": 1,
            "readings": {"alpha": {"status": "ok", "score": 80, "topics": []}},
        },
        {
            "title": "Outside task",
            "status": "ok",
            "published_at": "2026-11-09T02:00:00Z",
            "source_name": "BBC",
            "source_url": "https://example.com/b",
            "id": 2,
            "readings": {},
        },
    ]
    snapshot = build_snapshot(
        records,
        generated_at="2026-11-09T03:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻日报",
        flag_label="",
        recent_days=7,
        page_size=10,
        attribute_filters=[],
        goals=[{"id": "alpha", "name": "任务甲", "name_en": "Alpha", "read_with_model": True}],
        goal_id="",
        export_days=30,
    )
    assert snapshot["goal_id"] == ""
    assert [item["id"] for item in snapshot["items"]] == [1, 2]
    html = render_html(snapshot, TEMPLATE)
    assert '"goal_id": ""' in html
    assert "Outside task" in html
    assert "In task" in html


def _extract_function(script: str, name: str) -> str:
    token = "function " + name
    start = script.find(token)
    if start < 0:
        raise AssertionError("missing " + name)
    rest = script[start:]
    nxt = rest.find("\nfunction ", 1)
    return rest if nxt < 0 else rest[:nxt]


def test_client_crop_and_hash_helpers(tmp_path: Path):
    node = shutil.which("node")
    assert node, "node is required to check board hash helpers"
    script = _script_block()
    # selectedGoalIds through showExcludedHint live in one run of helpers
    start = script.find("function selectedGoalIds")
    end = script.find("function readHash")
    helpers = script[start:end]
    read_hash = _extract_function(script, "readHash")
    write_hash = _extract_function(script, "writeHash")
    card_defaults_start = script.find("const CARD_DEFAULTS =")
    card_defaults_end = script.find("const GEO_DEFAULT_ORDER", card_defaults_start)
    card_defaults = script[card_defaults_start:card_defaults_end]
    layout_helpers = "\n".join(
        [
            "const LAYOUT_GAP = 12;",
            "const H_BOARD_MIN = 520;",
            "const H_BOARD_MAX = 760;",
            "const H_BOARD_MAX_MID = 680;",
            "const H_RANK_MIN = 240;",
            "const H_RANK_MAX = 360;",
            "const H_FEED_MIN = 240;",
            "const H_MAP_STRUCT_MIN = 180;",
            _extract_function(script, "boardMaxForWidth"),
            _extract_function(script, "estimateFeedColumnWidth"),
            _extract_function(script, "estimateRankColumnWidth"),
            _extract_function(script, "estimateTitleHeight"),
            _extract_function(script, "estimateFeedTitleMin"),
            _extract_function(script, "estimateRankStructMin"),
            _extract_function(script, "sanitizeStructMin"),
            _extract_function(script, "safeColumnWidth"),
            _extract_function(script, "computeDefaultHeights"),
            _extract_function(script, "cardFloor"),
            _extract_function(script, "layoutHeight"),
            _extract_function(script, "defaultCardHeight"),
        ]
    )
    prelude = '''
const location = { hash: "", pathname: "/", search: "" };
const history = {
  replaceState(_a, _b, url) {
    const text = String(url || "");
    const idx = text.indexOf("#");
    location.hash = idx >= 0 ? text.slice(idx) : "";
  }
};
const snapshot = {
  goals: [
    {id: "alpha", name: "任务甲", read_with_model: true},
    {id: "beta", name: "任务乙", read_with_model: false}
  ],
  items: [
    {id: 1, readings: {alpha: {status: "ok", score: 80, topics: [{id: "outage"}]}}},
    {id: 2, readings: {beta: {status: "rule", score: 20, topics: []}}},
    {id: 3, readings: {alpha: {status: "failed"}}},
    {id: 4, readings: {}},
    {id: 5, readings: {alpha: {status: "pending"}}}
  ],
  attribute_filters: [],
  page_size: 10
};
const LOG_KIND_HASH = {};
const LOG_KIND_CODE = {};
const state = {
  continent: "", country: "", range: "recent", start: "", end: "",
  storage: false, min: "", undated: false, query: "", tags: [],
  goals: [], goal: "", pane: "geo", page: 1, view: "news",
  logKind: "", item: "", peek: "", attributes: {}
};
function topicParam(params) { return params.get("topic") || params.get("tag") || ""; }
function readTags(raw) { return raw ? String(raw).split(",").filter(Boolean) : []; }
function readMin(raw) {
  if (raw == null || raw === "" || raw === "any") return "";
  return raw;
}
function t(key) { return key === "allOption" ? "全部" : key; }
function goalLabel(goal) { return goal.name; }
'''.replace("任务甲", "TaskA").replace("任务乙", "TaskB")
    # Keep Chinese names: undo the accidental replace by writing names in ascii from the start.
    prelude = prelude.replace("TaskA", "任务甲").replace("TaskB", "任务乙")
    path = tmp_path / "board-logic.js"
    path.write_text(
        prelude + helpers + read_hash + "\n" + write_hash + "\n"
        + card_defaults + "\n" + layout_helpers + "\n" + SPEC,
        encoding="utf-8",
    )
    result = subprocess.run([node, path], capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or "") + "\n" + (result.stdout or "")
        detail += "\n" + path.read_text(encoding="utf-8")[:2000]
        raise AssertionError(detail)
    assert "ok" in result.stdout
