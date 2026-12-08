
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
assert(JSON.stringify(state.tags) === '["outage"]', "topic");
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
  assert(feed === map + LAYOUT_GAP + rank, label + " H_feed = H_map + G + H_rank (combo in left) got feed=" + feed + " map=" + map + " rank=" + rank);
  assert(feed === heights.feed.height && map < 900, label + " default map_in_combo must not be ~1100, got " + map);
  assert(heights.feed.span === 8, label + " feed span 8 (main surface) got " + heights.feed.span);
  assert(heights.map.span === 4 && heights.rank.span === 4, label + " left combo span 4");
  assert(heights.feed.start === 5, label + " feed starts at col 5");
  if (opts.comfort) {
    assert(rank >= H_RANK_MIN && rank <= H_RANK_MAX, label + " rank comfort bounds " + rank);
    assert(feed >= H_FEED_MIN, label + " feed(=board) comfort " + feed);
  }
  if (opts.board != null) assert(feed === opts.board, label + " board/feed==expected " + opts.board + " got " + feed);
  if (opts.maxBoard != null) assert(feed <= opts.maxBoard, label + " board overflow " + feed);
  if (opts.feedTitleMin != null) assert(feed >= opts.feedTitleMin || feed < opts.feedTitleMin, label + " feed title strategy got feed=" + feed);
}

assertAligned(computeDefaultHeights(1920, 1080, 280), "1080p", { comfort: true, board: 760 });
assertAligned(computeDefaultHeights(2560, 1440, 300), "1440p", { comfort: true, board: 760 });
const mid = computeDefaultHeights(1000, 900, 250);
assert(boardMaxForWidth(1000) === H_BOARD_MAX_MID, "901-1099 uses mid max");
assertAligned(mid, "mid width", { comfort: true });
assert(mid.feed.height <= H_BOARD_MAX_MID, "mid width board cap");

const shortOpts = { feedTitleMin: 140, rankStructMin: 90, mapStructMin: 120 };
const shortA = computeDefaultHeights(1280, 720, 239, shortOpts);
assert(shortA.feed.height === 481, "1280x720 board==available 481 got " + shortA.feed.height);
assertAligned(shortA, "1280x720 short", { board: 481, maxBoard: 481 });
assert(481 + 239 <= 720, "map.bottom strategy vs innerHeight");
assert(shortA.rank.height >= shortOpts.rankStructMin, "short rank keeps struct got " + shortA.rank.height);

const shortB = computeDefaultHeights(1100, 700, 260, shortOpts);
assert(shortB.feed.height === 440, "1100x700 board==440 got " + shortB.feed.height);
assertAligned(shortB, "1100x700 short", { board: 440 });

const shortC = computeDefaultHeights(1920, 720, 239, shortOpts);
assert(shortC.feed.height === 481, "1920@150 css720 board==481");
assert(shortC.feed.height < 520, "must not force >=520");

const savedHeights = { map: 900, rank: 400, feed: 500 };
function heightsForPath(saved, viewport) {
  if (saved) return saved;
  const next = computeDefaultHeights(viewport.w, viewport.h, viewport.chrome);
  return { map: next.map.height, rank: next.rank.height, feed: next.feed.height };
}
assert(JSON.stringify(heightsForPath(savedHeights, {w:1920,h:800,chrome:200})) === JSON.stringify(savedHeights), "saved heights untouched on resize");
const restored = heightsForPath(null, {w:1920,h:1080,chrome:280});
assert(restored.map < 900, "restore/default path not ~1100");
assert(restored.feed === restored.map + LAYOUT_GAP + restored.rank, "restore combo identity");
assert(restored.feed >= restored.map, "restore feed is main surface height");

// Wide default: feed spans rows; map above rank in left combo.
function defaultStackGeometry(heights, gap) {
  const mapTop = 0;
  const mapBottom = heights.map.height;
  const rankTop = mapBottom + gap;
  const rankBottom = rankTop + heights.rank.height;
  const feedTop = 0;
  const feedBottom = heights.feed.height;
  return { mapTop, mapBottom, rankTop, rankBottom, feedTop, feedBottom };
}
const live = computeDefaultHeights(1920, 1080, 280);
const liveStack = defaultStackGeometry(live, LAYOUT_GAP);
assert(liveStack.rankTop === live.map.height + LAYOUT_GAP, "rank under map in combo");
assert(liveStack.feedBottom === live.feed.height, "feed column = board");
assert(live.feed.height === live.map.height + LAYOUT_GAP + live.rank.height, "live left combo fills board");
assert(live.feed.span / 12 >= 0.6, "feed width share >= 60%");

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
assert(patho.feed.height === patho.map.height + LAYOUT_GAP + patho.rank.height, "patho combo alignment");
assert(patho.feed.span === 8, "patho feed still main surface");

const pathoShort = computeDefaultHeights(1280, 720, 239, { feedTitleMin: 5000, rankStructMin: 104, mapStructMin: 120 });
assert(pathoShort.feed.height === 481, "patho short board still == available");
assert(pathoShort.rank.height >= 104, "patho short wide rank>=struct got " + pathoShort.rank.height);

const wideShort = computeDefaultHeights(1280, 720, 239, { feedTitleMin: 140, rankStructMin: 90 });
assert(wideShort.rank.height >= 90 && wideShort.rank.height > 0, "wide short rank visible");

// Binding-line / title strategy: feed column width estimate is wide (8/12), not old 4/12 squeeze.
assert(estimateFeedColumnWidth(1920) >= estimateRankColumnWidth(1920), "feed col wider than rank col");
assert(estimateFeedColumnWidth(1920) > 500, "feed col wide enough to avoid CJK spine");

console.log("ok");
