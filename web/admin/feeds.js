import { confirmDialog } from "/vendor/oh-admin-kit/confirm-dialog.js";
import { openSideDrawer, closeSideDrawer } from "/vendor/oh-admin-kit/side-drawer.js";
import "/vendor/oh/pagination-bar.js";
import { renderPagination } from "/vendor/oh-admin-kit/pagination.js";
import { showToast } from "/vendor/oh-admin-kit/toast.js";
import { statusBadge } from "/vendor/oh-admin-kit/status-badge.js";
import { bindTableSelection, syncBatchBar, renderRowActions } from "/vendor/oh-admin-kit/table.js";
import { el } from "/vendor/oh-admin-kit/dom.js";
import { explainFeedError, userError } from "./api.js";
import { t } from "./i18n.js";

function healthMap(runs) {
  const map = new Map();
  (runs || []).forEach((run) => {
    (run.feeds || []).forEach((feed) => {
      if (!map.has(feed.feed_id)) map.set(feed.feed_id, feed);
    });
  });
  return map;
}

function filtered(state) {
  const health = healthMap(state.data.runs);
  const query = state.feedQuery.trim().toLowerCase();
  const rows = (state.data.feeds || []).map((feed) => ({ feed, health: health.get(feed.id) || {} }));
  const matched = rows.filter(({ feed, health: row }) => {
    if (query && !(`${feed.name} ${feed.url}`.toLowerCase().includes(query))) return false;
    if (state.feedFilter === "failed") return row.status === "failed";
    if (state.feedFilter === "ok") return row.status === "ok";
    if (state.feedFilter === "on") return feed.enabled;
    if (state.feedFilter === "off") return !feed.enabled;
    return true;
  });
  matched.sort((a, b) => Number(b.health.status === "failed") - Number(a.health.status === "failed"));
  return matched;
}

function batchButtons() {
  return ["feed-batch-delete", "feed-batch-disable", "feed-batch-enable"].map((id) => document.getElementById(id));
}

function syncFeedBatch(state, locale) {
  syncBatchBar(document.getElementById("feed-batch-bar"), batchButtons(), state.selectedFeeds.size, locale);
}

function openFeedDrawer(ctx, feed) {
  let dirty = false;
  const name = el("input", { value: feed ? feed.name : "" });
  const url = el("input", { value: feed ? feed.url : "" });
  const kind = el("select", {}, (ctx.state.data.source_types || []).map((item) => el("option", { value: item.kind, text: item.label })));
  if (feed && feed.kind) kind.value = feed.kind;
  const enabled = el("input", { type: "checkbox", checked: feed ? !!feed.enabled : true });
  const note = el("p", { className: "muted", text: feed ? "" : t("probeFirst") });
  [name, url, kind].forEach((node) => node.addEventListener("input", () => { dirty = true; }));
  let probed = "";
  const probe = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("probe"),
    onClick: async () => {
      probe.disabled = true;
      try {
        const data = await ctx.api("/api/feeds/probe", { kind: kind.value, url: url.value });
        note.textContent = data.message || "";
        probed = data.accepted ? url.value.trim() : "";
      } catch (error) {
        note.textContent = userError(error);
      } finally {
        probe.disabled = false;
      }
    },
  });
  const save = el("button", {
    type: "button",
    className: "oh-btn primary",
    text: t("save"),
    onClick: async () => {
      if (!String(name.value || "").trim() || !String(url.value || "").trim()) {
        note.textContent = t("feedRequired");
        return;
      }
      if (!feed && probed !== url.value.trim()) {
        note.textContent = t("probeFirst");
        return;
      }
      save.disabled = true;
      try {
        const payload = {
          name: name.value,
          url: url.value,
          kind: kind.value,
          enabled: enabled.checked,
        };
        if (feed) {
          payload.id = feed.id;
          await ctx.api("/api/feeds/update", payload);
        } else {
          await ctx.api("/api/feeds", payload);
        }
        dirty = false;
        await closeSideDrawer({ force: true });
        showToast(t("feedSaved"));
        await ctx.refresh();
      } catch (error) {
        note.textContent = userError(error);
        save.disabled = false;
      }
    },
  });
  const cancel = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("cancel"),
    onClick: () => closeSideDrawer(),
  });
  const remove = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("remove"),
    hidden: !feed,
    onClick: async () => {
      if (!feed) return;
      await removeFeed(ctx, feed);
      dirty = false;
      await closeSideDrawer({ force: true });
    },
  });
  openSideDrawer({
    title: feed ? t("editFeed") : t("newFeed"),
    body: [
      el("label", { className: "field" }, [t("name"), name]),
      el("label", { className: "field" }, [t("url"), url]),
      el("label", { className: "field" }, [t("kind"), kind]),
      el("label", {}, [enabled, " ", t("enabled")]),
      probe,
      note,
    ],
    footer: [remove, cancel, save],
    isDirty: () => dirty,
    closeLabel: t("cancel"),
  });
}

async function removeFeed(ctx, feed) {
  const ok = await confirmDialog({
    message: t("deleteFeed"),
    danger: true,
    confirmLabel: t("confirmDelete"),
    cancelLabel: t("cancel"),
  });
  if (!ok) return;
  try {
    await ctx.api("/api/feeds/delete", { id: feed.id });
    showToast(t("feedDeleted"));
    await ctx.refresh();
  } catch (error) {
    showToast(userError(error));
  }
}

export function renderFeeds(ctx) {
  const { state, locale } = ctx;
  const filters = document.getElementById("feed-filters");
  filters.replaceChildren();
  [["failed", t("filterFailed")], ["", t("filterAll")], ["ok", t("filterOk")], ["on", t("filterOn")], ["off", t("filterOff")]].forEach(([value, label]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "oh-btn";
    button.textContent = label;
    button.setAttribute("aria-pressed", String(state.feedFilter === value));
    button.onclick = () => {
      state.feedFilter = value;
      state.feedOffset = 0;
      renderFeeds(ctx);
    };
    filters.appendChild(button);
  });
  const query = document.getElementById("feed-query");
  query.value = state.feedQuery;
  query.oninput = () => {
    state.feedQuery = query.value;
    state.feedOffset = 0;
    renderFeeds(ctx);
  };
  document.getElementById("new-feed").onclick = () => openFeedDrawer(ctx, null);

  const rows = filtered(state);
  const page = rows.slice(state.feedOffset, state.feedOffset + state.feedLimit);
  const host = document.getElementById("feeds-list");
  host.replaceChildren();
  const table = el("table", { className: "oh-ak-table" });
  const headCheck = el("input", { type: "checkbox", "aria-label": t("selectAll") });
  table.appendChild(el("thead", {}, [
    el("tr", {}, [
      el("th", {}, [headCheck]),
      el("th", { text: t("colName") }),
      el("th", { text: t("colStatus") }),
      el("th", { text: t("colHealth") }),
      el("th", { text: t("colActions") }),
    ]),
  ]));
  const body = el("tbody");
  page.forEach(({ feed, health }) => {
    const summary = explainFeedError(health.error);
    const check = el("input", {
      type: "checkbox",
      value: feed.id,
      checked: state.selectedFeeds.has(feed.id),
      "aria-label": t("selectFeed", { name: feed.name }),
    });
    const healthCell = el("td");
    healthCell.appendChild(statusBadge(health.status === "failed" ? "failed" : health.status === "ok" ? "ok" : "deferred", { locale }));
    if (summary) {
      const hint = document.createElement("span");
      hint.textContent = " " + summary;
      hint.title = health.error || "";
      healthCell.appendChild(hint);
    }
    body.appendChild(el("tr", {}, [
      el("td", {}, [check]),
      el("td", { text: feed.name, title: feed.url }),
      el("td", { text: feed.enabled ? t("enabled") : t("disabled") }),
      healthCell,
      el("td", {}, [
        renderRowActions({
          editLabel: t("edit"),
          moreLabel: t("more"),
          deleteLabel: t("remove"),
          onEdit: () => openFeedDrawer(ctx, feed),
          onDelete: () => removeFeed(ctx, feed),
        }),
      ]),
    ]));
  });
  table.appendChild(body);
  host.appendChild(table);
  bindTableSelection(table, {
    locale,
    onChange: (ids) => {
      const pageIds = new Set(page.map(({ feed }) => feed.id));
      pageIds.forEach((id) => state.selectedFeeds.delete(id));
      ids.forEach((id) => {
        if (id) state.selectedFeeds.add(id);
      });
      syncFeedBatch(state, locale);
    },
  });
  const pager = document.getElementById("feeds-pager");
  if (!rows.length) {
    pager.replaceChildren();
    pager.hidden = true;
  } else {
    renderPagination(pager, {
      total: rows.length,
      limit: state.feedLimit,
      offset: state.feedOffset,
      sizes: [25, 50],
      locale,
      onChange: ({ limit, offset }) => {
        state.feedLimit = limit;
        state.feedOffset = offset;
        renderFeeds(ctx);
      },
    });
  }
  syncFeedBatch(state, locale);

  async function batch(kind) {
    const ids = [...state.selectedFeeds];
    if (!ids.length) return;
    if (kind === "delete") {
      const ok = await confirmDialog({
        message: t("deleteFeeds"),
        danger: true,
        confirmLabel: t("confirmDelete"),
        cancelLabel: t("cancel"),
      });
      if (!ok) return;
    }
    const buttons = batchButtons();
    buttons.forEach((button) => { button.disabled = true; });
    try {
      for (const id of ids) {
        const feed = (state.data.feeds || []).find((item) => item.id === id) || {};
        if (kind === "delete") await ctx.api("/api/feeds/delete", { id });
        if (kind === "disable") await ctx.api("/api/feeds/disable", { id });
        if (kind === "enable") {
          await ctx.api("/api/feeds/update", {
            id,
            enabled: true,
            name: feed.name,
            url: feed.url,
            kind: feed.kind || "rss",
          });
        }
      }
      state.selectedFeeds.clear();
      showToast(t("batchDone"));
      await ctx.refresh();
    } catch (error) {
      showToast(userError(error));
    } finally {
      syncFeedBatch(state, locale);
    }
  }
  document.getElementById("feed-batch-delete").onclick = () => batch("delete");
  document.getElementById("feed-batch-disable").onclick = () => batch("disable");
  document.getElementById("feed-batch-enable").onclick = () => batch("enable");
}
