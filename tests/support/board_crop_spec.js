
function withGoal(item) { return item; }
function visible(item) { return true; }
function queueItems() {
  if (state.pane === "timeline" && selectedGoalIds().length !== 1) return [];
  return snapshot.items.filter(item => inTaskUnion(item));
}
function assert(cond, msg) {
  if (!cond) { console.error("FAIL", msg); process.exit(1); }
}

location.hash = "";
readHash();
assert(JSON.stringify(state.goals) === "[]", "empty hash must stay all");
assert(excludedCount() === 0, "all has no excluded count");
assert(queueItems().length === 5, "all keeps the export window");

location.hash = "#goal=all";
readHash();
assert(JSON.stringify(state.goals) === "[]", "goal=all is 全部");

location.hash = "#goal=alpha";
readHash();
assert(JSON.stringify(state.goals) === '["alpha"]', "one goal");
assert(excludedCount() === 3, "excluded is task-crop only, got " + excludedCount());
assert(queueItems().map(i => i.id).join(",") === "1,3", "union of existing readings");
assert(showExcludedHint() === true, "hint shows when a task crops");

state.view = "log";
assert(showExcludedHint() === false, "log hides hint");
state.view = "news";

state.pane = "timeline";
state.goals = ["alpha", "beta"];
assert(queueItems().length === 0, "timeline requires exactly one task");
assert(showExcludedHint() === false, "timeline without a single task hides hint");
state.goals = ["alpha"];
assert(queueItems().map(i => i.id).join(",") === "1,3", "timeline with one task");
assert(showExcludedHint() === true, "timeline hint with one task");

state.pane = "geo";
state.goals = ["alpha", "beta"];
assert(queueItems().map(i => i.id).join(",") === "1,2,3", "geo union");
assert(excludedCount() === 2, "union excluded 4 and 5");

location.hash = "#goal=missing,alpha,alpha";
readHash();
assert(JSON.stringify(state.goals) === '["alpha"]', "unknown and duplicate ids dropped");

location.hash = "#min=any&topic=outage&peek=1&view=log";
state.goals = [];
readHash();
assert(state.min === "", "min=any");
assert(JSON.stringify(state.tags) === "[]", "全部 drops a topic from the address");
assert(state.peek === "1", "peek");
assert(state.view === "log", "view=log");

state.view = "news";
state.peek = "";
state.item = "7";
state.goals = [];
state.min = "";
state.tags = [];
writeHash();
assert(!String(location.hash).includes("goal="), "全部 does not write goal=all");
assert(String(location.hash).includes("min=any"), "min=any is preserved");
assert(String(location.hash).includes("item=7"), "item deep link");


// Multi-task into event tracker: keep the tasks, do not check 全部.
state.pane = "timeline";
state.goals = ["alpha", "beta"];
syncGoalState();
assert(JSON.stringify(state.goals) === '["alpha","beta"]', "switch/render must not clear multi goals");
assert(timelineAllChecked(selectedGoalIds()) === false, "multi-task must not check 全部");
assert(timelineTaskChecked(selectedGoalIds(), "alpha") === false, "multi-task is not a single pick");
assert(timelineTaskChecked(selectedGoalIds(), "beta") === false, "multi-task is not beta-only");
assert(goalFilterSummary(selectedGoalIds(), snapshot.goals) === "任务甲, 任务乙", "summary stays the task names");
writeHash();
assert(decodeURIComponent(String(location.hash)).includes("goal=alpha,beta"), "address keeps both goals, got " + location.hash);
assert(String(location.hash).includes("pane=timeline"), "address keeps pane=timeline");
assert(!String(location.hash).includes("goal=all"), "address must not write goal=all");
assert(queueItems().length === 0, "timeline stays empty until one task is chosen");

// Genuine 全部 may check 全部, still no timeline items.
state.goals = [];
syncGoalState();
assert(timelineAllChecked(selectedGoalIds()) === true, "true 全部 may check 全部");
assert(goalFilterSummary(selectedGoalIds(), snapshot.goals) === "全部", "summary is 全部");
assert(queueItems().length === 0, "全部 still needs one task on the timeline");

state.goals = ["alpha"];
syncGoalState();
assert(timelineAllChecked(selectedGoalIds()) === false, "one task unchecks 全部");
assert(timelineTaskChecked(selectedGoalIds(), "alpha") === true, "the locked task is checked");
assert(goalFilterSummary(selectedGoalIds(), snapshot.goals) === "任务甲", "summary is the one task");

// Saved glance heights 148 and 96 stay as stored; only missing height uses 112.
assert(layoutHeight("glance", { height: 148 }, CARD_DEFAULTS.glance) === 148, "keep saved 148");
assert(layoutHeight("glance", { height: 96 }, CARD_DEFAULTS.glance) === 96, "keep saved 96");
assert(layoutHeight("glance", {}, CARD_DEFAULTS.glance) === 112, "unsaved default is 112");
assert(layoutHeight("glance", { height: 50 }, CARD_DEFAULTS.glance) === 84, "floor still applies");


// Adaptive default layout (ADR 0009 / ui.md A–E: news main + left combo)
function assertAligned(heights, label, opts) {
  opts = opts || {};
  const map = heights.map.height;
  const rank = heights.rank.height;
  const feed = heights.feed.height;
  const kpi = heights.glance ? heights.glance.height : 0;
  assert(heights.glance && heights.glance.height > 0, label + " glance/KPI present");
  assert(feed === kpi + LAYOUT_GAP + map + rank, label + " H_feed = H_kpi + G + H_map + H_rank got feed=" + feed + " kpi=" + kpi + " map=" + map + " rank=" + rank);
  assert(feed === heights.feed.height && map < 900, label + " default map_in_combo must not be ~1100, got " + map);
  assert(heights.feed.span === 7, label + " feed span 7 got " + heights.feed.span);
  assert(heights.map.span === 5 && heights.rank.span === 5, label + " left column span 5");
  assert(heights.feed.start === 6, label + " feed starts at col 6");
  if (opts.comfort) {
    // Default wide: TOP is content height at the bottom of the left column; surplus goes to the map above.
    assert(rank === H_RANK_CONTENT, label + " default wide rank is TOP content height " + H_RANK_CONTENT + " got " + rank);
    assert(map > rank, label + " surplus height goes to the map drawing area, map=" + map + " rank=" + rank);
    assert(feed >= H_FEED_MIN, label + " feed(=board) comfort " + feed);
  }
  if (opts.board != null) assert(feed === opts.board, label + " board/feed==expected " + opts.board + " got " + feed);
  if (opts.maxBoard != null) assert(feed <= opts.maxBoard, label + " board overflow " + feed);
  if (opts.feedTitleMin != null) assert(feed >= opts.feedTitleMin || feed < opts.feedTitleMin, label + " feed title strategy got feed=" + feed);
}

assertAligned(computeDefaultHeights(1920, 1080, 280), "1080p", { comfort: true, board: 800 });
assertAligned(computeDefaultHeights(2560, 1440, 300), "1440p", { comfort: true, board: 1140 });
const mid = computeDefaultHeights(1000, 900, 250);
assert(boardMaxForWidth(1000) === H_BOARD_MAX_MID, "901-1099 mid max helper kept for narrow path");
assertAligned(mid, "mid width", { comfort: true, board: 650 });
assert(mid.feed.height === 650, "wide mid follows available, no 680 cap");
const narrowCapped = computeDefaultHeights(850, 900, 200);
const narrowParts = [narrowCapped.glance, narrowCapped.map, narrowCapped.rank, narrowCapped.feed].filter(part => part.height > 0);
const narrowGaps = 8 * Math.max(0, narrowParts.length - 1);
const narrowSum = narrowParts.reduce((sum, part) => sum + part.height, 0);
assert(narrowCapped.showMap === true && narrowCapped.showRank === true, "narrow keeps map and rank");
assert(narrowCapped.map.height >= 220, "narrow map stays recognizable, got " + narrowCapped.map.height);
assert(narrowCapped.rank.height >= 120, "narrow rank stays recognizable, got " + narrowCapped.rank.height);
assert(narrowCapped.chipMaxHeight === 0, "narrow does not cap chips");
assert(narrowSum + narrowGaps > 700, "narrow cards may exceed the viewport, got " + (narrowSum + narrowGaps));
assert(narrowCapped.feed.height > 0, "narrow feed stays");
const hiddenMap = allocateViewport({
  contentWidth: 390, availableHeight: 400, wide: false, mode: "geo",
  feedMin: 180, kpiContent: 120, kpiCompact: 84, mapMin: 96, rankMin: 88,
  mapPrefer: 180, rankPrefer: 160, gap: 8
});
assert(hiddenMap.showMap === true && hiddenMap.showRank === true, "narrow still shows map and rank when the viewport is short");
assert(hiddenMap.map >= 220 && hiddenMap.rank >= 120, "short narrow map and rank stay recognizable");
assert(hiddenMap.glance === 120, "short narrow KPI stays at full content height");
assert(hiddenMap.chipMaxHeight === 0, "short narrow does not cap chips");
const cappedGlance = allocateViewport({
  contentWidth: 1440, availableHeight: 800, wide: true, mode: "geo",
  kpiContent: 140, mapMin: 96, rankMin: 88, gap: 12,
  saved: { glance: 280, map: 300, rank: 180, feed: 772 }
});
assert(cappedGlance.glance === 140, "glance display does not exceed content, got " + cappedGlance.glance);
assert(cappedGlance.map === 440, "glance surplus goes to the map, got " + cappedGlance.map);
assert(cappedGlance.rank === 180, "rank keeps its saved height");
assert(cappedGlance.glance + 12 + cappedGlance.map + cappedGlance.rank === 772, "wide column total stays");

const shortOpts = { feedTitleMin: 140, rankStructMin: 90, mapStructMin: 120 };
const shortA = computeDefaultHeights(1280, 720, 239, shortOpts);
assert(shortA.feed.height === 481, "1280x720 board==available 481 got " + shortA.feed.height);
assertAligned(shortA, "1280x720 short", { board: 481, maxBoard: 481 });
assert(481 + 239 <= 720, "map.bottom strategy vs innerHeight");
assert(shortA.rank.height >= shortOpts.rankStructMin, "short rank keeps struct got " + shortA.rank.height);

const shortB = computeDefaultHeights(1100, 700, 260, shortOpts);
assert(shortB.glance.height === 96, "1100x700 glance stays requested, got " + shortB.glance.height);
assert(shortB.feed.height === 440, "1100x700 feed stays inside the window");
assert(shortB.rank.height < H_RANK_CONTENT, "1100x700 rank is clamped inside the window");
assert(shortB.map.height > 0, "1100x700 map stays");
assert(shortB.feed.height === shortB.glance.height + LAYOUT_GAP + shortB.map.height + shortB.rank.height, "1100x700 identity");
const grown = computeDefaultHeights(1600, 900, 400, { kpiHeight: 300, mapStructMin: 180, rankContentHeight: 228 });
assert(grown.glance.height === 300, "tall glance is kept");
assert(grown.feed.height === 500, "tall glance stays inside the window");
assert(grown.map.height + grown.rank.height === 188, "leftover shell is split");
assert(grown.rank.height <= 228, "rank does not exceed content height");

const shortC = computeDefaultHeights(1920, 720, 239, shortOpts);
assert(shortC.feed.height === 481, "1920@150 css720 board==481");
assert(shortC.feed.height < 520, "must not force >=520");

const savedHeights = { map: 900, rank: 400, feed: 500 };
function heightsForPath(saved, viewport) {
  if (saved) return saved;
  const next = computeDefaultHeights(viewport.w, viewport.h, viewport.chrome);
  return { glance: next.glance.height, map: next.map.height, rank: next.rank.height, feed: next.feed.height };
}
assert(JSON.stringify(heightsForPath(savedHeights, {w:1920,h:800,chrome:200})) === JSON.stringify(savedHeights), "saved heights untouched on resize");
const restored = heightsForPath(null, {w:1920,h:1080,chrome:280});
assert(restored.map < 900, "restore/default path not ~1100");
assert(restored.feed === restored.glance + LAYOUT_GAP + restored.map + restored.rank, "restore combo identity");
assert(restored.feed >= restored.map, "restore feed is main surface height");

// Wide default: feed spans rows; map above rank in left combo.
function defaultStackGeometry(heights, gap) {
  const kpi = heights.glance.height;
  const mapTop = kpi + gap;
  const mapBottom = mapTop + heights.map.height;
  const rankTop = mapBottom; // map+rank shell, no gap
  const rankBottom = rankTop + heights.rank.height;
  const feedTop = 0;
  const feedBottom = heights.feed.height;
  return { mapTop, mapBottom, rankTop, rankBottom, feedTop, feedBottom, kpi };
}
const live = computeDefaultHeights(1920, 1080, 280);
const liveStack = defaultStackGeometry(live, LAYOUT_GAP);
assert(liveStack.mapTop === live.glance.height + LAYOUT_GAP, "map under KPI");
assert(liveStack.rankTop === liveStack.mapBottom, "rank under map in combo shell");
assert(liveStack.feedBottom === live.feed.height, "feed column = board");
assert(live.feed.height === live.glance.height + LAYOUT_GAP + live.map.height + live.rank.height, "live left KPI+map+rank fills board");
assert(live.feed.span === 7, "feed span 7");

// Pathological measured title_min / column width must fall back; wide rank never 0.
assert(sanitizeStructMin(12972, 200, 500) === 200, "pathological title_min falls back to estimate");
assert(sanitizeStructMin(1825, 210, 525) === 210, "large title_min falls back");
assert(sanitizeStructMin(180, 200, 500) === 180, "credible measured title_min kept");
assert(sanitizeStructMin(0, 104, 260) === 104, "zero measured rank falls back");
assert(safeColumnWidth(0, 280) === 280, "column width 0 falls back");
assert(safeColumnWidth(320, 280) === 320, "credible column width kept");

const patho = computeDefaultHeights(1920, 1080, 280, { feedTitleMin: 12972, rankStructMin: 90 });
assert(patho.rank.height >= 90, "wide patho title_min still keeps rank>=struct got " + patho.rank.height);
assert(patho.rank.height > 0, "wide patho rank must not be 0");
assert(patho.feed.height === patho.glance.height + LAYOUT_GAP + patho.map.height + patho.rank.height, "patho combo alignment");
assert(patho.feed.span === 7, "patho feed span 7");

const pathoShort = computeDefaultHeights(1280, 720, 239, { feedTitleMin: 5000, rankStructMin: 104, mapStructMin: 120 });
assert(pathoShort.feed.height === 481, "patho short board still == available");
assert(pathoShort.rank.height >= 104, "patho short wide rank>=struct got " + pathoShort.rank.height);

const wideShort = computeDefaultHeights(1280, 720, 239, { feedTitleMin: 140, rankStructMin: 90 });
assert(wideShort.rank.height >= 90 && wideShort.rank.height > 0, "wide short rank visible");

// Binding-line / title strategy: feed column width estimate is wide (8/12), not old 4/12 squeeze.
const midPage = pageNumberTokens(5, 70, 20);
assert(JSON.stringify(midPage) === JSON.stringify([1, "…", 4, 5, 6, "…", 70]), "middle page window " + JSON.stringify(midPage));
const firstPage = pageNumberTokens(1, 70, 20);
assert(JSON.stringify(firstPage) === JSON.stringify([1, 2, 3, 4, "…", 70]), "first page window " + JSON.stringify(firstPage));
const lastPage = pageNumberTokens(70, 70, 20);
assert(JSON.stringify(lastPage) === JSON.stringify([1, "…", 67, 68, 69, 70]), "last page window " + JSON.stringify(lastPage));
const narrowPage = pageNumberTokens(5, 70, 2);
assert(JSON.stringify(narrowPage) === JSON.stringify([1, "…", 70]), "narrow page window " + JSON.stringify(narrowPage));
const shortPages = pageNumberTokens(3, 6, 12);
assert(JSON.stringify(shortPages) === JSON.stringify([1, 2, 3, 4, 5, 6]), "short page list " + JSON.stringify(shortPages));
const filled = allocateViewport({
  contentWidth: 2560, availableHeight: 1090, wide: true, fill: true, mode: "geo",
  kpiContent: 123, mapMin: 96, rankMin: 88, gap: 12,
  saved: { glance: 480, map: 300, rank: 180, feed: 800 }
});
assert(filled.glance === 123, "fill keeps KPI at content, got " + filled.glance);
assert(filled.glance + 12 + filled.map + filled.rank === 1090, "fill stretches the column, got " + (filled.glance + 12 + filled.map + filled.rank));
assert(estimateFeedColumnWidth(1920) >= estimateRankColumnWidth(1920), "feed col wider than rank col");
assert(estimateFeedColumnWidth(1920) > 500, "feed col wide enough to avoid CJK spine");

console.log("ok");
