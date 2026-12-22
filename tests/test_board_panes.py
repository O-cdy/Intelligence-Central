import shutil
import subprocess
from pathlib import Path

from news_board.render import build_snapshot, render_html

ROOT = Path(__file__).parents[1]
TEMPLATE = (ROOT / "templates" / "board.html").read_text(encoding="utf-8")
SPEC = (Path(__file__).parent / "support" / "board_crop_spec.js").read_text(encoding="utf-8")


def _script_block() -> str:
    marker = "const snapshot = JSON.parse"
    start = TEMPLATE.index(marker)
    begin = TEMPLATE.rfind("<script>", 0, start)
    end = TEMPLATE.find("</script>", start)
    return TEMPLATE[begin + len("<script>") : end]


def test_template_registers_inline_components_and_dual_panes():
    assert "mountOhTopbar" in TEMPLATE
    assert 'id="oh-topbar-host"' in TEMPLATE
    assert "newsTopbarApi" in TEMPLATE
    assert "setUpdatedAt" in TEMPLATE
    assert "onRefresh" in TEMPLATE
    assert "exportHref" in TEMPLATE
    assert 'id="pane-tabs"' not in TEMPLATE
    assert 'id="tab-geo"' not in TEMPLATE
    assert 'id="tab-timeline"' not in TEMPLATE
    assert "paneTimeline" not in TEMPLATE
    assert "openInTimeline" not in TEMPLATE
    assert 'id="count-tip"' in TEMPLATE
    assert 'id="topic-tip"' in TEMPLATE
    assert "paintTopicTop" in TEMPLATE
    assert "kpi-topic-name" in TEMPLATE
    assert "kpi-topic-share" in TEMPLATE
    assert "另有 {n} 条未纳入当前项目" in TEMPLATE
    assert "当前项目仍受时间、国家等其它筛选影响，看见的条数可能少于 {n}" in TEMPLATE
    assert 'id="goal"' not in TEMPLATE
    assert "data-goal-all" not in TEMPLATE
    assert "projects: null" not in TEMPLATE
    assert 'GEO_DEFAULT_ORDER = ["glance", "map", "rank", "feed"]' in TEMPLATE
    assert "news-board-cards-v2" not in TEMPLATE
    assert 'if (id === "glance") return;' in TEMPLATE
    assert 'registerComponent("filters"' in TEMPLATE
    assert "import(" not in TEMPLATE
    assert "还没打分" in TEMPLATE
    assert 'params.set("min", "any")' in TEMPLATE
    assert "setActiveProject(params.get(\"goal\"))" in TEMPLATE
    assert "oh_news_project_id" in TEMPLATE
    assert 'params.set("goal", "all")' not in TEMPLATE
    assert "drawLog" not in TEMPLATE
    assert 'id="log-view"' not in TEMPLATE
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
    assert "allocateCombo" not in TEMPLATE
    assert "filters-more" in TEMPLATE
    assert "filters-more-toggle" in TEMPLATE
    assert "rank-dual" in TEMPLATE
    assert "unresolvedFootnote" in TEMPLATE
    assert "rankingTop10" in TEMPLATE
    assert "热点国家 TOP 10" in TEMPLATE
    assert "Hot countries TOP 10" in TEMPLATE
    assert "--geo-panel" in TEMPLATE
    assert "--series-count:#2563eb" in TEMPLATE
    assert "rgba(37, 99, 235, 0.12)" in TEMPLATE
    assert "rgba(150, 180, 200, 0.16)" not in TEMPLATE
    assert "kpi-row" in TEMPLATE
    assert "white-space:nowrap" in TEMPLATE
    assert "text-overflow:ellipsis" in TEMPLATE
    assert "grid-template-columns:20px max-content minmax(16px, 1fr) auto 44px" in TEMPLATE
    assert "sourceOverview" in TEMPLATE
    assert "regionNewsMap" in TEMPLATE
    assert "geoContext" in TEMPLATE
    assert "is-combo" in TEMPLATE
    assert "data-rank-label" in TEMPLATE
    assert ".filters-more[hidden]" in TEMPLATE
    assert 'id="time-more"' not in TEMPLATE
    assert "customDatesHtml()" in TEMPLATE
    assert "writing-mode:horizontal-tb" in TEMPLATE
    assert "rows.slice(0, 5)" in TEMPLATE
    assert "rows.slice(5, 10)" in TEMPLATE
    assert 'if (unresolved(item))' in TEMPLATE
    assert '"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif' in TEMPLATE
    assert "Palatino Linotype" not in TEMPLATE
    assert "Songti SC" not in TEMPLATE
    assert "--h-kpi" in TEMPLATE
    assert "--h-map" in TEMPLATE
    assert "height:var(--h-map)" in TEMPLATE
    assert "grid-column:6 / span 7" in TEMPLATE
    assert 'card.style.gridRow = "1 / span 3"' in TEMPLATE
    assert 'card.style.gridRow = "1"' in TEMPLATE
    assert 'card.style.gridRow = "2"' in TEMPLATE
    assert 'card.style.gridRow = "3"' in TEMPLATE
    assert '["feed", "glance", "map", "rank"]' in TEMPLATE
    assert "function allocateViewport" in TEMPLATE
    assert "function applyChipRows" in TEMPLATE
    assert "function fitChipRow" not in TEMPLATE
    assert "useCompose" in TEMPLATE
    assert "wideGeo" in TEMPLATE
    assert "useCompose && id === \"rank\"" in TEMPLATE
    assert "gap:12px" in TEMPLATE
    assert "gap:16px" not in TEMPLATE.split(".board-grid {", 1)[1].split("}", 1)[0]
    assert "height:var(--h-map); border-radius:16px 16px 0 0" in TEMPLATE
    assert "max-height:min(20vh, 180px)" not in TEMPLATE
    assert "max-height:min(42vh" not in TEMPLATE
    assert "available < H_BOARD_MIN" in TEMPLATE
    assert "defaultCardHeight" in TEMPLATE
    assert "measureFeedTitleMin" in TEMPLATE
    assert "sanitizeStructMin" in TEMPLATE
    assert "safeColumnWidth" in TEMPLATE
    assert "wideDefault" in TEMPLATE
    assert "preserveAspectRatio=\"xMidYMid meet\"" in TEMPLATE
    assert "filter-bar .layout-bar button" not in TEMPLATE
    assert "layoutResizeTimer" in TEMPLATE
    assert "useSavedPixels" in TEMPLATE
    assert "const useCompose = wideGeo;" in TEMPLATE
    assert "is-combo.is-editing" not in TEMPLATE
    assert "readLayout() && window.matchMedia(\"(max-width: 900px)\").matches" not in TEMPLATE
    css_default = TEMPLATE.split(".board-grid.is-default", 1)[1].split("@media", 1)[0]
    assert "var(--h-map)" in css_default
    assert "1100px" not in css_default
    filters = TEMPLATE.split("function drawFilters", 1)[1].split("function ", 1)[0]
    assert 'id="goal"' not in filters
    assert "data-goal-all" not in filters
    assert "onProjectChange" in TEMPLATE
    assert 'id="layout-edit"' not in TEMPLATE
    assert "    width:32px; height:32px; padding:0; border:1px solid var(--line); border-radius:10px; background:transparent; cursor:pointer;" not in TEMPLATE
    assert "    width:32px; height:32px; padding:0; display:inline-flex; align-items:center; justify-content:center;" not in TEMPLATE
    style = TEMPLATE.split("<style>", 1)[1].split("</style>", 1)[0]
    assert style.count("{") == style.count("}")
    assert "layout-bar" not in TEMPLATE
    assert "open-timeline-row" not in TEMPLATE
    assert 'updatedAt: stamp ? { text: stamp, title: stamp } : null' in TEMPLATE
    assert "updatedAt: null" not in TEMPLATE
    assert 'document.getElementById("settings").hidden' not in TEMPLATE
    assert "editLayout" not in TEMPLATE
    assert "doneEdit" not in TEMPLATE
    assert "syncLayoutEditChrome" not in TEMPLATE
    assert "layoutEditing" not in TEMPLATE
    assert "pageNumberTokens" in TEMPLATE
    assert "page-nums" in TEMPLATE
    assert "wideDefault) {" in TEMPLATE or "if (wideDefault) {" in TEMPLATE
    assert 'getElementById("layout-reset").onclick' not in TEMPLATE
    assert 'getElementById("layout-edit").onclick' not in TEMPLATE
    assert 'getElementById("layout-done").onclick' not in TEMPLATE
    assert "function requestTimeline" not in TEMPLATE
    assert "open-timeline-map" not in TEMPLATE
    short_narrow = TEMPLATE.split("Short + narrow (CSS", 1)[1].split("</style>", 1)[0]
    assert "@media (max-height: 740px)" in short_narrow
    assert '#news-view[data-layout="narrow"] .filter-bar' in short_narrow
    assert "flex-wrap: nowrap" in short_narrow
    assert "flex-direction: row" in short_narrow
    assert '#news-view[data-layout="narrow"] .filter-bar .layout-bar' not in short_narrow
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
    start = script.find("const PROJECT_STORE")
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
            "const H_KPI = 96;",
            "const H_BOARD_MIN = 520;",
            "const H_BOARD_MAX = 760;",
            "const H_BOARD_MAX_MID = 680;",
            "const H_RANK_MIN = 240;",
            "const H_RANK_MAX = 360;",
            "const H_FEED_MIN = 240;",
            "const H_MAP_STRUCT_MIN = 180;",
            "const H_RANK_CONTENT = 228;",
            _extract_function(script, "boardMaxForWidth"),
            _extract_function(script, "estimateFeedColumnWidth"),
            _extract_function(script, "estimateRankColumnWidth"),
            _extract_function(script, "estimateTitleHeight"),
            _extract_function(script, "estimateFeedTitleMin"),
            _extract_function(script, "estimateRankStructMin"),
            _extract_function(script, "sanitizeStructMin"),
            _extract_function(script, "safeColumnWidth"),
            _extract_function(script, "allocateViewport"),
            _extract_function(script, "pageNumberTokens"),
            _extract_function(script, "computeDefaultHeights"),
            _extract_function(script, "cardFloor"),
            _extract_function(script, "layoutHeight"),
            _extract_function(script, "defaultCardHeight"),
        ]
    )
    prelude = '''
const location = { hash: "", pathname: "/", search: "" };
const localStorage = {
  store: {},
  getItem(key) { return Object.prototype.hasOwnProperty.call(this.store, key) ? this.store[key] : null; },
  setItem(key, value) { this.store[key] = String(value); }
};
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
    goals: [], goal: "", pane: "geo", page: 1, pageSize: 0, view: "news",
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
        prelude + helpers
        + _extract_function(script, "defaultPageSize") + "\n"
        + _extract_function(script, "pageSizeChoices") + "\n"
        + _extract_function(script, "readPageSize") + "\n"
        + _extract_function(script, "listPageSize") + "\n"
        + _extract_function(script, "applyChip") + "\n"
        + read_hash + "\n" + write_hash + "\n"
        + card_defaults + "\n" + layout_helpers + "\n" + SPEC,
        encoding="utf-8",
    )
    result = subprocess.run([node, path], capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or "") + "\n" + (result.stdout or "")
        detail += "\n" + path.read_text(encoding="utf-8")[:2000]
        raise AssertionError(detail)
    assert "ok" in result.stdout


def test_topic_tree_follows_the_goal_boundary_not_a_project_name(tmp_path: Path):
    node = shutil.which("node")
    assert node, "node is required to check the topic tree"
    script = _script_block()
    assert 'tag.id === "ai"' not in script
    assert 'goal === "pv"' not in script
    assert "先选择一个项目" in script
    bind = _extract_function(script, "bindFilterChips")
    assert "render()" in bind
    for name in ("drawGlance", "drawMap", "drawRanking", "drawList"):
        assert name not in bind
    names = [
        "selectedGoalIds",
        "syncGoalState",
        "hasExistingReading",
        "inTaskUnion",
        "itemTopics",
        "selectedGoalRecords",
        "displayGoals",
        "allowedTopicIds",
        "topicFilterAvailable",
        "pruneTopicSelection",
        "withGoal",
        "unresolved",
        "numericScore",
        "meetsScore",
        "passesSharedFilters",
        "visible",
        "visibleExceptTopic",
        "queueItems",
        "topicBaseItems",
        "topicIndex",
        "topicScopeKey",
        "prepareTopicTree",
        "topicFacetMap",
        "displayLayer",
        "topicFacetMap",
        "topicCountsFor",
        "topicTreeHtml",
        "topicChoiceHtml",
        "filterLabel",
        "scoreChipLabel",
        "countryChipLabel",
        "applyChip",
        "dimensionChip",
        "filterChipsHtml",
    ]
    body = "\n".join(_extract_function(script, name) for name in names)
    prelude = r'''
var uiLang = "zh";
function t(key) {
  const pack = {
    allOption: "全部", pickProject: "先选择一个项目", topicCount: "{n} 条",
    clearFilters: "清空", noPlace: "无地点", scoreBelow60: "60 分以下",
    scoreExact: "{n} 分", scoreLeast: "{n} 分及以上", undated: "包含未注明日期"
  };
  return pack[key] || key;
}
function tf(key, values) {
  return t(key).replace(/\{(\w+)\}/g, (_, name) => String(values[name] == null ? "" : values[name]));
}
function tagLabel(tag) { return tag.name || tag.id; }
function goalLabel(goal) { return goal.name; }
function continentLabel(name) { return name; }
function placeName(code, fallback) { return fallback || code; }
function escapeHtml(value) { return String(value == null ? "" : value); }
function escapeAttr(value) { return escapeHtml(value); }
function timeLabel() { return state.range; }
function assert(cond, msg) {
  if (!cond) { console.error("FAIL", msg); process.exit(1); }
}
const snapshot = {
  today: "2026-12-12",
  recent_days: 7,
  flag_label: "",
  attribute_filters: [],
  topics: [
    {id: "dock", name: "码头", parent_id: ""},
    {id: "berth", name: "泊位", parent_id: "dock"},
    {id: "quiet", name: "静泊", parent_id: "dock"},
    {id: "ai", name: "AI", parent_id: ""},
    {id: "signal", name: "中继", parent_id: ""}
  ],
  goals: [
    {id: "harbor", name: "港口", name_en: "Harbor", read_with_model: true, topic_ids: ["dock", "berth", "quiet"]},
    {id: "relay", name: "中继任务", name_en: "Relay", read_with_model: true, topic_ids: ["signal"]}
  ],
  items: [
    {id: 1, published_date: "2026-12-11", continent: "亚洲", country_code: "US", country_name: "美国", readings: {harbor: {status: "ok", score: 70, topics: [{id: "dock", name: "码头"}, {id: "berth", name: "泊位"}]}}},
    {id: 2, published_date: "2026-12-11", continent: "欧洲", country_code: "DE", country_name: "德国", readings: {harbor: {status: "ok", score: 80, topics: []}}},
    {id: 3, published_date: "2026-12-11", continent: "亚洲", country_code: "JP", country_name: "日本", readings: {harbor: {status: "ok", score: 10, topics: [{id: "ai", name: "AI"}]}}},
    {id: 4, published_date: "2026-12-11", continent: "亚洲", country_code: "US", country_name: "美国", readings: {}}
  ]
};
const state = {
  continent: "", country: "", range: "all", start: "", end: "",
  storage: false, min: "", undated: false, query: "", tags: [],
  goals: ["harbor"], goal: "harbor", pane: "geo", page: 1, pageSize: 20,
  attributes: {}, tagOpen: new Set(), tagTreeReady: false, tagReveal: null,
  tagScope: "", tagPrepared: new Set()
};
let tree = topicChoiceHtml();
assert(tree.includes('data-tag="dock"'), "harbor shows its root");
assert(tree.includes('data-tag="berth"'), "harbor shows its child");
assert(tree.includes('data-tag="quiet"'), "zero-count topic stays");
assert(tree.includes("is-empty"), "zero count is marked");
assert(!tree.includes('data-tag="ai"'), "ai is outside this goal");
assert(!tree.includes('data-tag="signal"'), "the other goal stays out");
assert(!tree.includes("tree-group"), "one goal is one tree");
const dock = tree.split('data-tag="dock"')[1].split("tree-row")[0];
assert(dock.includes(">1<"), "dock count ignores the topic filter, got " + dock);
assert(queueItems().map(item => item.id).join(",") === "1,2,3", "unfiltered list keeps a scored item with no topic");
state.tags = ["dock"];
assert(queueItems().map(item => item.id).join(",") === "1", "topic filter uses the same queue");
state.tags = [];
state.continent = "亚洲";
tree = topicChoiceHtml();
const dockAsia = tree.split('data-tag="dock"')[1].split("tree-row")[0];
assert(dockAsia.includes(">1<"), "continent narrows the count");
state.goals = ["relay"];
state.goal = "relay";
state.continent = "";
tree = topicChoiceHtml();
assert(!tree.includes("tree-group"), "one project is one tree");
assert(tree.includes('data-tag="signal"'), "relay keeps its topics");
assert(!tree.includes('data-tag="dock"'), "the other project stays out");
assert(!tree.includes('data-tag="ai"'), "outside topics stay out");
state.pane = "timeline";
state.tags = ["dock"];
state.country = "US";
state.goals = ["harbor"];
state.goal = "harbor";
pruneTopicSelection();
assert(JSON.stringify(state.tags) === '["dock"]', "timeline keeps the current project topic");
assert(state.country === "US", "country stays");
assert(topicChoiceHtml().includes('data-tag="dock"'), "timeline draws the current project tree");
assert(!topicChoiceHtml().includes("先选择一个项目"), "timeline does not ask for a project");
state.goals = ["relay"];
state.goal = "relay";
pruneTopicSelection();
assert(JSON.stringify(state.tags) === "[]", "the other goal's topic is dropped");
assert(state.country === "US", "country still stays");
state.goals = ["harbor"];
state.goal = "harbor";
state.pane = "geo";
state.tags = ["dock"];
pruneTopicSelection();
assert(JSON.stringify(state.tags) === '["dock"]', "current project keeps its topic");
assert(queueItems().some(item => item.id === 1), "current project filters with the topic on that reading");
const currentTree = topicChoiceHtml();
assert(!currentTree.includes("tree-group"), "current project is not grouped");
assert(currentTree.includes('data-tag="dock"') && !currentTree.includes('data-tag="signal"'), "current project keeps only its topics");
assert(!currentTree.includes("先选择一个项目"), "current project does not ask for a project");
state.goals = ["harbor"];
state.goal = "harbor";
state.tags = ["dock"];
state.country = "US";
state.continent = "亚洲";
state.range = "month";
state.pageSize = 20;
state.pane = "geo";
const chips = filterChipsHtml();
assert(!chips.includes('data-chip="goal"'), "current project is not a closable chip");
assert(chips.includes('data-chip="topic"') && chips.includes('data-value="dock"'), "topic chip");
assert(chips.includes('data-chip="country"') && chips.includes('data-chip="time"'), "place and time chips");
assert(chips.includes('data-chip="clear"'), "clear chip");
applyChip("topic", "dock");
assert(JSON.stringify(state.tags) === "[]", "removing a topic keeps the goal");
assert(JSON.stringify(state.goals) === '["harbor"]', "goal remains");
applyChip("clear");
assert(JSON.stringify(state.goals) === '["harbor"]', "clear keeps the current project");
assert(state.range === "recent" && state.country === "" && state.continent === "", "clear resets place and time");
assert(state.pageSize === 20 && state.pane === "geo", "clear keeps page size and tab");
console.log("ok");
'''
    path = tmp_path / "topic-tree.js"
    path.write_text(prelude + body, encoding="utf-8")
    result = subprocess.run([node, path], capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or "") + "\n" + (result.stdout or "")
        raise AssertionError(detail)
    assert "ok" in result.stdout


def test_original_body_and_copy_share_one_source_url(tmp_path: Path):
    node = shutil.which("node")
    assert node, "node is required to check the reading body"
    script = _script_block()
    names = [
        "usableSourceUrl",
        "itemView",
        "readingBody",
        "sourceActions",
        "detailHead",
        "detailMeta",
        "escapeHtml",
        "escapeAttr",
        "copySourceUrl",
    ]
    body = "\n".join(_extract_function(script, name) for name in names)
    assert "render()" not in _extract_function(script, "copySourceUrl")
    assert "body_zh" not in _extract_function(script, "itemView")
    assert "publisher_url" not in _extract_function(script, "itemView")
    assert 'goal === "pv"' not in body
    assert "readingBody(view)" in _extract_function(script, "drawPeek")
    prelude = r'''
function productLang() { return "zh"; }
function cardTitle(item) { return item.title_zh || item.title || ""; }
function cardBrief(item) {
  if (!item.summary_zh) return "这条没有要点";
  if (item.brief_grade === "lede") return "导语：" + item.summary_zh;
  if (item.brief_grade === "body") return "要点：" + item.summary_zh;
  return item.summary_zh;
}
function unresolved(item) { return !item.country_code || item.country_code === "UN"; }
function placeName(code, name) { return name || code; }
function goalLabel(goal) { return goal.name; }
function tf(key, values) { return key === "taskScore" ? values.task + " | " + values.n : String(values.n); }
function tagLabel(tag) { return tag.name || tag.id; }
function t(key) {
  return { sourceLink: "查看原文", copyLink: "复制链接", originalText: "原文", copied: "已复制", copyFailed: "复制失败" }[key] || key;
}
function icon() { return ""; }
function itemBandTopics() { return []; }
function placeTagHtml(name) { return name ? String(name) : ""; }
function topicTagHtml() { return ""; }
let copyOn = true;
function componentEnabled(name) { return name !== "copyLink" || copyOn; }
const state = { goal: "harbor" };
const snapshot = { goals: [{ id: "harbor", name: "港口" }] };
function assert(cond, msg) {
  if (!cond) { console.error("FAIL", msg); process.exit(1); }
}
'''
    checks = r'''
const rich = itemView({
  title_zh: "标题",
  summary_zh: "短摘要",
  brief_grade: "lede",
  body_text: "第一段\n\n<script>alert(1)</script>",
  body_zh: "不该出现的中文正文",
  source_name: "源",
  source_url: "https://example.com/a",
  publisher_url: "https://publisher.example/a",
  country_code: "BR",
  country_name: "巴西",
  topics: [{ id: "dock", name: "码头" }],
  score: 60,
  published_date: "2026-12-11",
  published_time: "22:02"
});
assert(rich.originalBody.indexOf("第一段") === 0, "qualified body is kept");
assert(rich.originalBody.indexOf("不该出现") < 0, "body_zh is ignored");
assert(rich.sourceUrl === "https://example.com/a", "copy and open use source_url");
assert(rich.place === "巴西", "place");
assert(rich.scoreText === "港口 | 60", "one goal score");
assert(rich.brief.indexOf("导语：") === 0, "lede label stays");
const html = readingBody(rich);
assert(html.indexOf("原文") >= 0, "original label");
assert(html.indexOf("&lt;script&gt;") >= 0, "body is escaped");
assert(html.indexOf("<script>") < 0, "raw html is not inserted");
assert((html.match(/<p>/g) || []).length >= 2, "paragraphs");
assert(readingBody({ originalBody: "" }) === "", "no empty body block");
assert(readingBody({ originalBody: "   " }) === "", "blank body is not a block");
const actions = sourceActions(rich);
assert(actions.indexOf('href="https://example.com/a"') >= 0, "open link");
assert(actions.indexOf("data-copy-url") >= 0, "copy control");
assert(actions.indexOf("source-save") >= 0 && actions.indexOf("source-save") < actions.indexOf("data-copy-url"), "star before copy");
assert(actions.indexOf("data-copy-url") < actions.indexOf('class="source-open"'), "copy before open");
assert(actions.indexOf("publisher.example") < 0, "publisher url stays out");
copyOn = false;
const noCopy = sourceActions(rich);
assert(noCopy.indexOf("source-open") >= 0, "open survives without copy");
assert(noCopy.indexOf("data-copy-url") < 0, "copy can be turned off");
assert(readingBody(rich).indexOf("原文") >= 0, "body survives without copy");
assert(sourceActions({ sourceUrl: "" }) === "", "missing link hides both");
assert(usableSourceUrl("javascript:alert(1)") === "", "non-http rejected");
state.goal = "";
const shared = itemView({
  title_zh: "标题", summary_zh: "摘要", brief_grade: "body", body_text: "",
  source_url: "https://example.com/b", country_code: "US", country_name: "美国",
  topics: [], score: null
});
assert(shared.scoreText === "", "no single goal means no score");
assert(shared.topics.length === 0, "no topics without a single goal");
assert(shared.brief.indexOf("要点：") === 0, "brief grade remains");
const head = detailHead(shared);
assert(head.indexOf("美国") < 0, "place leaves the head line");
assert(head.indexOf("detail-score") < 0, "head does not invent a score");
const meta = detailMeta(Object.assign({}, shared, { metaTopics: [{ id: "dock", name: "码头" }], sourceName: "源" }));
assert(meta.indexOf("美国") >= 0, "detail meta keeps the place");
assert(meta.indexOf("码头") >= 0, "detail meta keeps the topic");
assert(meta.indexOf("源") >= 0, "detail meta keeps the source");
console.log("ok");
'''
    path = tmp_path / "reading-body.js"
    path.write_text(prelude + body + checks, encoding="utf-8")
    result = subprocess.run([node, path], capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or "") + "\n" + (result.stdout or "")
        raise AssertionError(detail)
    assert "ok" in result.stdout


def test_display_layer_and_previous_window(tmp_path: Path):
    node = shutil.which("node")
    assert node, "node is required to check overview stats"
    script = _script_block()
    names = [
        "shift",
        "shiftMonths",
        "inclusiveDays",
        "exportStartDate",
        "currentWindow",
        "previousWindow",
        "eachDay",
        "displayLayer",
        "bandTopic",
        "itemBandTopics",
        "topicShares",
        "dailyCounts",
        "cumulativeCountries",
        "sharedDelta",
        "periodDelta",
    ]
    body = "\n".join(_extract_function(script, name) for name in names)
    assert 'goal === "pv"' not in body
    prelude = r'''
function tagLabel(tag) { return tag.name || tag.id; }
function t(key) { return { deltaNew: "—", deltaFlat: "—" }[key] || key; }
function unresolved(item) { return !item.country_code || item.country_code === "UN"; }
const WORLD = [{ code: "US" }, { code: "CN" }];
const snapshot = {
  today: "2026-12-12",
  recent_days: 7,
  export_days: 30,
  topics: [
    { id: "pv", name: "光储", parent_id: "" },
    { id: "pv_subsidy", name: "补贴激励", parent_id: "pv" },
    { id: "pv_product", name: "产品竞争", parent_id: "pv" },
    { id: "ai", name: "AI", parent_id: "" },
    { id: "ai_chip", name: "芯片", parent_id: "ai" },
    { id: "extreme_weather", name: "极端天气", parent_id: "" },
    { id: "outage", name: "停电", parent_id: "" },
    { id: "geopolitics", name: "地缘", parent_id: "" },
    { id: "supply_risk", name: "供电风险", parent_id: "" }
  ]
};
const state = { range: "recent", start: "", end: "", goals: [], goal: "" };
function assert(cond, msg) {
  if (!cond) { console.error("FAIL", msg); process.exit(1); }
}
'''
    checks = r'''
const pv = { id: "pv", topic_ids: ["pv", "pv_subsidy", "pv_product"] };
const pvLayer = displayLayer(pv);
assert(pvLayer.excluded === "pv", "pv root is excluded");
assert(pvLayer.band.map(row => row.id).indexOf("pv") < 0, "pv band hides the root");
assert(pvLayer.band.length === 2, "pv band is the children");
const ai = { id: "ai", topic_ids: ["ai", "ai_chip"] };
assert(displayLayer(ai).excluded === "ai", "ai root is excluded");
const disaster = { id: "disaster", topic_ids: ["extreme_weather", "outage", "geopolitics", "supply_risk"] };
const disasterLayer = displayLayer(disaster);
assert(disasterLayer.excluded === "", "parallel roots stay");
assert(disasterLayer.band.length === 4, "disaster keeps four topics");
const item = { readings: { pv: { topics: [{ id: "pv" }, { id: "pv_subsidy" }, { id: "pv_product" }] } } };
const shares = topicShares([item], pv);
const subsidy = shares.rows.find(row => row.id === "pv_subsidy");
const product = shares.rows.find(row => row.id === "pv_product");
assert(subsidy.count === 1 && product.count === 1, "one story counts in each child");
assert(subsidy.share + product.share > 100, "shares can pass 100");
const bare = topicShares([{ readings: { pv: { topics: [{ id: "pv" }] } } }, { readings: { pv: { topics: [] } } }], pv);
assert(bare.untagged === 2, "root-only and empty stories are untagged");
assert(shares.rows.every(row => row.id !== "pv"), "share rows omit the root");
state.range = "recent";
const recent = previousWindow();
assert(recent.complete && recent.start === "2026-11-29" && recent.end === "2026-12-05", "recent 7 has a full previous window");
state.range = "all";
const all = previousWindow();
assert(!all.complete, "all has no comparable previous window");
assert(periodDelta(10, 0, false).text === "", "incomplete previous hides the percent");
const added = periodDelta(4, 0, true);
assert(added.text === "—", "zero previous is an em dash, not a made-up jump");
const trend = dailyCounts([{ published_date: "2026-12-06" }, { published_date: "" }], "2026-12-06", "2026-12-08");
assert(JSON.stringify(trend) === "[1,0,0]", "undated stays out of the trend and empty days remain");
const curve = cumulativeCountries([
  { published_date: "2026-12-06", country_code: "US" },
  { published_date: "2026-12-07", country_code: "CN" },
  { published_date: "2026-12-07", country_code: "UN" },
  { published_date: "2026-12-08", country_code: "US" }
], "2026-12-06", "2026-12-08");
assert(curve[0] <= curve[1] && curve[1] <= curve[2], "country curve does not fall");
assert(curve[2] === 2, "unresolved places are not countries");
console.log("ok");
'''
    path = tmp_path / "overview-stats.js"
    path.write_text(prelude + body + checks, encoding="utf-8")
    result = subprocess.run([node, path], capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or "") + "\n" + (result.stdout or "")
        raise AssertionError(detail)
    assert "ok" in result.stdout
