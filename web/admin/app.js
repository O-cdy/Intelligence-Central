import { mountOhTopbar } from "/vendor/oh/topbar.js";
import { CHANGELOG_ENTRIES } from "./changelog-data.js";
import { closeSideDrawer } from "/vendor/oh-admin-kit/side-drawer.js";
import { formatUserError } from "/vendor/oh-admin-kit/format-error.js";
import { api } from "./api.js";
import { adminLocale, applyAdminI18n, t } from "./i18n.js";
import { renderOverview } from "./overview.js";
import { renderTasks } from "./tasks.js";
import { renderFeeds } from "./feeds.js";
import { renderIndicators } from "./indicators.js";
import { renderModels } from "./models.js";

const VIEWS = {
  overview: ["kickerRun", "overview"],
  tasks: ["kickerRun", "tasks"],
  indicators: ["kickerContent", "indicators"],
  feeds: ["kickerContent", "feeds"],
  models: ["kickerAccess", "models"],
};

const state = {
  data: null,
  view: "overview",
  feedQuery: "",
  feedFilter: "failed",
  feedOffset: 0,
  feedLimit: 25,
  selectedFeeds: new Set(),
  indicatorQuery: "",
  indicatorVocab: "",
  indicatorOffset: 0,
  indicatorLimit: 25,
  runQuery: "",
};

let refreshSeq = 0;

function setRefreshUi(on) {
  const canvas = document.querySelector(".oh-admin-canvas");
  const progress = canvas && canvas.querySelector(".oh-progress-bar");
  if (canvas) canvas.classList.toggle("is-refreshing", on);
  if (progress) progress.hidden = !on;
}

async function withRefreshUi(task) {
  const seq = ++refreshSeq;
  let delayTimer = null;
  if (state.data) {
    delayTimer = setTimeout(() => {
      if (seq === refreshSeq) setRefreshUi(true);
    }, 150);
  } else {
    setRefreshUi(true);
  }
  try {
    return await task();
  } finally {
    if (delayTimer) clearTimeout(delayTimer);
    if (seq === refreshSeq) setRefreshUi(false);
  }
}

function embedded() {
  return document.documentElement.dataset.embed === "admin";
}

async function refresh() {
  await withRefreshUi(async () => {
    state.data = await api("/api/state");
    paint();
  });
}

function paint() {
  applyNewsAdminLocale();
  const meta = VIEWS[state.view] || VIEWS.overview;
  document.getElementById("view-kicker").textContent = t(meta[0]);
  document.getElementById("view-title").textContent = t(meta[1]);
  document.querySelectorAll("[data-panel]").forEach((panel) => {
    panel.hidden = panel.dataset.panel !== state.view;
  });
  document.querySelectorAll("#admin-tabs [data-view]").forEach((button) => {
    if (button.dataset.view === state.view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const banner = document.getElementById("platform-banner");
  if (!state.data) {
    banner.hidden = true;
    banner.textContent = "";
  } else if (state.data.platform && state.data.platform.online === false) {
    banner.hidden = false;
    banner.textContent = t("controlOffline");
  } else {
    banner.hidden = true;
  }
  const note = document.getElementById("route-note");
  const routeNote = (state.data && state.data.model_route_note) || "";
  note.hidden = !routeNote;
  note.textContent = routeNote;
  const ctx = { state, refresh, api, locale: adminLocale() };
  if (!state.data) {
    if (state.view === "overview") renderOverview(ctx);
    return;
  }
  if (state.view === "overview") renderOverview(ctx);
  if (state.view === "tasks") renderTasks(ctx);
  if (state.view === "feeds") renderFeeds(ctx);
  if (state.view === "indicators") renderIndicators(ctx);
  if (state.view === "models") {
    withRefreshUi(() => renderModels(ctx)).catch((error) => {
      document.getElementById("poll-note").textContent = formatUserError(error, { locale: adminLocale() });
    });
  }
}

async function showViewSafe(name) {
  const closed = await closeSideDrawer();
  if (!closed) return;
  await showView(name);
}

async function showView(name) {
  if (!VIEWS[name]) name = "overview";
  state.view = name;
  if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  paint();
}

document.getElementById("admin-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button) showViewSafe(button.dataset.view);
});
window.addEventListener("hashchange", async () => {
  const next = location.hash.slice(1) || "overview";
  const closed = await closeSideDrawer();
  if (!closed) {
    history.replaceState(null, "", "#" + state.view);
    return;
  }
  await showView(next);
});

function applyNewsAdminLocale() {
  document.documentElement.lang = adminLocale() === "en" ? "en" : "zh-CN";
  document.title = t("productName");
  applyAdminI18n();
  const brand = document.querySelector(".oh-topbar__brand");
  if (brand) brand.textContent = t("productName");
  const sub = document.querySelector(".oh-topbar__sub");
  if (sub) sub.textContent = t("subtitle");
}

window.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.source !== "platform-preference") return;
  if (data.key === "platform-theme") document.documentElement.dataset.theme = data.value;
  if (data.key === "platform-locale") {
    applyNewsAdminLocale();
    if (state.data) paint();
  }
});

if (!embedded()) {
  mountOhTopbar(document.getElementById("oh-topbar-root"), {
    brandText: t("productName"),
    subtitle: t("subtitle"),
    projects: null,
    showViewSeg: false,
    changelog: {
      entries: CHANGELOG_ENTRIES,
      seenKey: "oh-changelog-seen:news",
      version: (CHANGELOG_ENTRIES[0] && (CHANGELOG_ENTRIES[0].date || CHANGELOG_ENTRIES[0].title)) || "",
    },
    onLocaleChange: () => {
      applyNewsAdminLocale();
      if (state.data) paint();
    },
  });
  applyNewsAdminLocale();
}

showView(location.hash.slice(1) || "overview");
refresh().catch((error) => {
  document.getElementById("poll-note").textContent = formatUserError(error, { locale: adminLocale() });
});
setInterval(() => {
  if (state.view === "overview") refresh().catch(() => {});
}, 4000);

export { state, refresh };
