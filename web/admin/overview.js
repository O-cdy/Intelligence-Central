import { formatBeijingTime } from "/vendor/oh-admin-kit/format-time.js";
import { statusBadge, statusLabel } from "/vendor/oh-admin-kit/status-badge.js";
import { el } from "/vendor/oh-admin-kit/dom.js";
import { explainFeedError, userError } from "./api.js";
import { t } from "./i18n.js";

function triggerLabel(value) {
  const key = String(value || "").trim().toLowerCase();
  if (key === "schedule") return t("triggerSchedule");
  if (key === "manual") return t("triggerManual");
  if (key === "eval") return t("triggerEval");
  if (key === "smoke") return t("triggerSmoke");
  return String(value || "").trim();
}

function latestFeedMap(runs) {
  const map = new Map();
  (runs || []).forEach((run) => {
    (run.feeds || []).forEach((feed) => {
      if (!map.has(feed.feed_id)) map.set(feed.feed_id, feed);
    });
  });
  return map;
}

function feedCounts(run) {
  const feeds = run.feeds || [];
  return {
    ok: feeds.filter((feed) => feed.status === "ok").length,
    failed: feeds.filter((feed) => feed.status === "failed").length,
    total: feeds.length,
  };
}

function feedName(state, feedId) {
  const feed = ((state.data && state.data.feeds) || []).find((item) => item.id === feedId);
  return (feed && feed.name) || feedId;
}

export function renderOverview({ state, refresh, api, locale }) {
  const kpis = document.getElementById("overview-kpis");
  const failedBox = document.getElementById("failed-feeds");
  const box = document.getElementById("runs-list");
  if (!state.data) {
    kpis.replaceChildren();
    [t("kpiEnabled"), t("kpiFailed"), t("kpiGoals"), t("kpiLatest")].forEach((label) => {
      const card = document.createElement("div");
      card.className = "kpi";
      const strong = document.createElement("strong");
      strong.textContent = t("loading");
      const span = document.createElement("span");
      span.className = "muted";
      span.textContent = label;
      card.append(strong, span);
      kpis.appendChild(card);
    });
    failedBox.replaceChildren();
    failedBox.textContent = t("loading");
    box.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "muted";
    loading.textContent = t("loading");
    box.appendChild(loading);
    return;
  }
  const data = state.data;
  const feeds = data.feeds || [];
  const runs = data.runs || [];
  const health = latestFeedMap(runs);
  const failed = feeds.filter((feed) => (health.get(feed.id) || {}).status === "failed");
  kpis.replaceChildren();
  [
    [t("kpiEnabled"), feeds.filter((feed) => feed.enabled).length],
    [t("kpiFailed"), failed.length],
    [t("kpiGoals"), (data.goals || []).filter((goal) => goal.enabled).length],
    [t("kpiLatest"), (runs[0] && (statusLabel(runs[0].status, locale) || runs[0].status)) || t("noneYet")],
  ].forEach(([label, value]) => {
    const card = document.createElement("div");
    card.className = "kpi";
    const strong = document.createElement("strong");
    strong.textContent = String(value);
    const span = document.createElement("span");
    span.className = "muted";
    span.textContent = label;
    card.append(strong, span);
    kpis.appendChild(card);
  });

  failedBox.replaceChildren();
  failed.slice(0, 8).forEach((feed) => {
    const row = health.get(feed.id) || {};
    const line = document.createElement("p");
    const summary = explainFeedError(row.error);
    line.textContent = `${feed.name} · ${summary}`;
    line.title = row.error || "";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "oh-btn";
    edit.textContent = t("handleFeed");
    edit.onclick = () => {
      location.hash = "#feeds";
    };
    line.append(" ", edit);
    failedBox.appendChild(line);
  });
  if (!failed.length) failedBox.textContent = t("noFailed");

  const query = state.runQuery.trim();
  box.replaceChildren();
  const table = el("table", { className: "oh-ak-table" });
  const head = el("thead", {}, [
    el("tr", {}, [
      el("th", { text: t("colStart") }),
      el("th", { text: t("colStatus") }),
      el("th", { text: t("colTrigger") }),
      el("th", { text: t("colTask") }),
      el("th", { text: t("colFeeds") }),
    ]),
  ]);
  const body = el("tbody");
  runs.forEach((run) => {
    const feedsInRun = (run.feeds || []).filter((feed) => {
      if (!query) return true;
      const name = feedName(state, feed.feed_id);
      return String(feed.feed_id).includes(query) || name.includes(query);
    });
    if (query && !feedsInRun.length) return;
    const counts = feedCounts({ feeds: feedsInRun.length ? feedsInRun : run.feeds });
    const row = el("tr");
    const statusCell = el("td");
    statusCell.appendChild(statusBadge(run.status, { locale }));
    const failedFeeds = feedsInRun.filter((feed) => feed.status === "failed");
    const detail = el("td", {
      text: t("runOk", counts) + (counts.failed ? t("runFailed", { n: counts.failed }) : ""),
    });
    if (failedFeeds.length) {
      detail.title = failedFeeds
        .map((feed) => `${feedName(state, feed.feed_id)} · ${explainFeedError(feed.error) || feed.status}`)
        .join("\n");
    }
    row.append(
      el("td", { text: formatBeijingTime(run.started_at) }),
      statusCell,
      el("td", { text: triggerLabel(run.trigger) }),
      el("td", { text: run.task_id || t("manualTask") }),
      detail
    );
    body.appendChild(row);
  });
  table.append(head, body);
  box.appendChild(table);
  if (!body.children.length) {
    box.appendChild(el("p", { className: "muted", text: query ? t("noRunsMatch") : t("noRuns") }));
  }

  const poll = document.getElementById("poll");
  const stop = document.getElementById("poll-stop");
  poll.onclick = async () => {
    poll.disabled = true;
    try {
      await api("/api/poll", {});
      await refresh();
    } catch (error) {
      document.getElementById("poll-note").textContent = userError(error);
    } finally {
      poll.disabled = false;
    }
  };
  stop.onclick = async () => {
    stop.disabled = true;
    try {
      await api("/api/poll/stop", {});
      await refresh();
    } catch (error) {
      document.getElementById("poll-note").textContent = userError(error);
    } finally {
      stop.disabled = false;
    }
  };
  const runQuery = document.getElementById("run-query");
  runQuery.value = state.runQuery;
  runQuery.oninput = () => {
    state.runQuery = runQuery.value;
    renderOverview({ state, refresh, api, locale });
  };
  const status = data.poll_status || {};
  document.getElementById("poll-note").textContent = status.running ? t("polling") : "";
}
