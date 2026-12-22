(function (global) {
"use strict";
/* icons.js */
/** Linear SVG icon dictionary — stroke-width 1.7, viewBox 0 0 24 24. */

const ICON_STROKE = "1.7";

function svgIcon(paths, attrs = "") {
  return `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${ICON_STROKE}" stroke-linecap="round" stroke-linejoin="round" ${attrs}>${paths}</svg>`;
}

const ABOUT_ICON = svgIcon(
  '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 8h.01"/>'
);

const ADMIN_ICON = svgIcon(
  '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/><path d="M8 13h3M8 16h8"/>'
);

const ICONS = {
  theme: svgIcon('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  themeLight: svgIcon('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  themeDark: svgIcon('<path d="M21 14.5A8.5 8.5 0 0 1 9.5 3 7 7 0 1 0 21 14.5z"/>'),
  themeSystem: svgIcon('<rect x="3" y="4" width="18" height="14" rx="2"/><path d="M8 21h8M12 18v3"/>'),
  locale: svgIcon('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.8 3.8 5.9 3.8 9s-1.3 6.2-3.8 9c-2.5-2.8-3.8-5.9-3.8-9S9.5 5.8 12 3z"/>'),
  about: ABOUT_ICON,
  settings: ABOUT_ICON,
  admin: ADMIN_ICON,
  user: svgIcon('<circle cx="12" cy="8" r="3.5"/><path d="M5 20c1.5-3.5 4-5 7-5s5.5 1.5 7 5"/>'),
  refresh: svgIcon('<path d="M21 12a9 9 0 1 1-2.6-6.2"/><path d="M21 3v6h-6"/>'),
  export: svgIcon('<path d="M14 3h7v7"/><path d="M10 14 21 3"/><path d="M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/>'),
  densityCompact: svgIcon('<path d="M4 7h16M4 12h16M4 17h16"/>'),
  densityComfort: svgIcon('<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>'),
  sortAsc: svgIcon('<path d="M8 14l4-4 4 4"/>'),
  sortDesc: svgIcon('<path d="M8 10l4 4 4-4"/>'),
  sortNeutral: svgIcon('<path d="M8 9l4-4 4 4M8 15l4 4 4-4"/>'),
  search: svgIcon('<circle cx="11" cy="11" r="6.5"/><path d="M16.5 16.5 21 21"/>'),
  bell: svgIcon('<path d="M6 9a6 6 0 0 1 12 0c0 7 3 7 3 7H3s3 0 3-7"/><path d="M10 19a2 2 0 0 0 4 0"/>'),
  board: svgIcon('<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>'),
  more: svgIcon('<circle cx="5" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.5" fill="currentColor" stroke="none"/>'),
  copy: svgIcon('<rect x="8" y="8" width="12" height="12" rx="1"/><path d="M4 16V4h12"/>'),
  close: svgIcon('<path d="M6 6l12 12M18 6 6 18"/>'),
  chevronDown: svgIcon('<path d="M6 9l6 6 6-6"/>'),
  back: svgIcon('<path d="M15 6l-6 6 6 6"/>'),
  changelog: svgIcon('<path d="M8 6h11M8 12h11M8 18h11"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>'),
  news: svgIcon('<path d="M7 3h8l4 4v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M15 3v4h4"/><path d="M8 12h8M8 16h5"/>'),
  "shop-intel": svgIcon('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/><path d="M16.5 4.5 19 3l-.5 3"/><path d="M7.5 4.5 5 3l.5 3"/>'),
};

function iconHtml(name) {
  return ICONS[name] || ICONS.more;
}

/* i18n.js */
/** Platform chrome copy. Products keep their own business strings. */

const OH_I18N = {
  zh: {
    loading: "加载中",
    retry: "重试",
    empty: "暂无数据",
    about: "关于",
    theme: "主题",
    language: "语言",
    admin: "管理后台",
    save: "保存",
    cancel: "取消",
    error: "出了问题",
    board: "看板",
    more: "更多",
    refresh: "刷新最新数据",
    exportView: "外发视图",
    account: "账户",
    project: "项目",
    system: "跟随系统",
    light: "浅色",
    dark: "深色",
    accountPending: "账号体系暂未接入",
    accountPendingLong: "账号体系暂未接入。",
    prefsSaved: "主题与界面语言会保存到本机。",
    openedAs: "打开方式：",
    standalone: "独立页",
    shell: "底座内容区",
    exportOpen: "外发视图",
    changelog: "更新日志",
    changelogEmpty: "还没有更新记录",
    updatedPrefix: "更新",
    updatedEmpty: "更新 —",
  },
  en: {
    loading: "Loading",
    retry: "Retry",
    empty: "No data",
    about: "About",
    theme: "Theme",
    language: "Language",
    admin: "Admin",
    save: "Save",
    cancel: "Cancel",
    error: "Something went wrong",
    board: "Board",
    more: "More",
    refresh: "Reload latest data",
    exportView: "Export view",
    account: "Account",
    project: "Project",
    system: "System",
    light: "Light",
    dark: "Dark",
    accountPending: "Account system not connected yet",
    accountPendingLong: "Account system is not connected yet.",
    prefsSaved: "Theme and language are saved on this device.",
    openedAs: "Opened as: ",
    standalone: "standalone page",
    shell: "product content area",
    exportOpen: "export view",
    changelog: "Changelog",
    changelogEmpty: "No changelog entries yet",
    updatedPrefix: "Updated",
    updatedEmpty: "Updated —",
  },
};

function ohReadLocale() {
  try {
    const stored = localStorage.getItem("platform-locale") || localStorage.getItem("news-board-ui-lang");
    return stored === "en" ? "en" : "zh";
  } catch {
    return "zh";
  }
}

function ohT(key, locale) {
  const lang = locale === "en" || locale === "zh" ? locale : ohReadLocale();
  const table = OH_I18N[lang] || OH_I18N.zh;
  return table[key] || OH_I18N.zh[key] || key;
}

/* topbar.js */
/**
 * Shared product topbar (48px). Zero-build ESM.
 * Modes: standalone | export. Embedded detection only for preference sync (not a gate).
 */

const THEME_KEY = "platform-theme";
const LOCALE_KEY = "platform-locale";
const LEGACY_THEME = "news-board-theme";
const LEGACY_LOCALE = "news-board-ui-lang";
const PROJECT_BTN_MAX = 767;
const NAV_ADMIN = "oh:navigate-admin";

function readTheme() {
  return localStorage.getItem(THEME_KEY) || localStorage.getItem(LEGACY_THEME) || "system";
}

function readLocale() {
  return localStorage.getItem(LOCALE_KEY) || localStorage.getItem(LEGACY_LOCALE) || "zh";
}

function applyTheme(theme, { notify = true } = {}) {
  const t = ["light", "dark", "system"].includes(theme) ? theme : "system";
  document.documentElement.dataset.theme = t;
  localStorage.setItem(THEME_KEY, t);
  if (notify) notifyParent(THEME_KEY, t);
  return t;
}

function applyLocale(locale, { notify = true } = {}) {
  const l = locale === "en" ? "en" : "zh";
  document.documentElement.lang = l === "zh" ? "zh-CN" : "en";
  localStorage.setItem(LOCALE_KEY, l);
  if (notify) notifyParent(LOCALE_KEY, l);
  return l;
}

function notifyParent(key, value) {
  if (window.parent === window) return;
  try {
    window.parent.postMessage({ source: "platform-preference", key, value }, "*");
  } catch {
    /* ignore */
  }
}

function isEmbedded() {
  try {
    return window.parent !== window;
  } catch {
    return true;
  }
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "className") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k === "html") node.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "disabled") node.disabled = Boolean(v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of [].concat(children).filter(Boolean)) {
    node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return node;
}

function muteNode(node, muted) {
  if (!node) return;
  node.classList.toggle("is-muted", muted);
  if (muted) {
    node.setAttribute("aria-hidden", "true");
    node.querySelectorAll("a, button, select, input, textarea").forEach((n) => {
      if (!n.dataset.prevTabindex) n.dataset.prevTabindex = n.getAttribute("tabindex") || "";
      n.setAttribute("tabindex", "-1");
    });
    if (node.matches?.("a, button, select, input")) node.setAttribute("tabindex", "-1");
  } else {
    node.removeAttribute("aria-hidden");
    node.querySelectorAll("[data-prev-tabindex]").forEach((n) => {
      const prev = n.dataset.prevTabindex;
      if (prev) n.setAttribute("tabindex", prev);
      else n.removeAttribute("tabindex");
      delete n.dataset.prevTabindex;
    });
  }
}

function openAsText(opts, mode) {
  const as = opts.openAs || (mode === "export" ? "export" : "standalone");
  if (as === "export") return ohT("exportOpen");
  if (as === "shell") return ohT("shell");
  return ohT("standalone");
}

function closeBodyMenus() {
  document.querySelectorAll(".oh-project-menu, .oh-overflow-menu").forEach((n) => n.remove());
}

function navigateAdmin(opts) {
  const productId = opts.productId || "";
  if (isEmbedded()) {
    try {
      window.parent.postMessage({ source: NAV_ADMIN, productId }, "*");
      return;
    } catch {
      /* fall through */
    }
  }
  const href = opts.adminHref || opts.admin_entry;
  if (href) location.href = href;
}

function projectEntry(item) {
  if (typeof item === "string") return { id: item, name: item };
  return { id: String(item?.id || ""), name: String(item?.name || item?.id || "") };
}

function buildProjectSelect(projects, current, nid) {
  const wrap = el("label", { className: "oh-topbar__pill oh-topbar__project-native" });
  const sel = el("select", { id: (nid || ((n) => n))("oh-project-select") });
  projects.forEach((item) => {
    const row = projectEntry(item);
    const opt = el("option", { value: row.id, text: row.name });
    if (current && current === row.id) opt.selected = true;
    sel.appendChild(opt);
  });
  wrap.appendChild(sel);
  return wrap;
}

function emptyUpdatedText() {
  return ohT("updatedEmpty");
}

function normalizeUpdatedAt(value) {
  if (value == null) return { text: emptyUpdatedText(), title: emptyUpdatedText() };
  if (typeof value === "string") {
    const text = value.trim() || emptyUpdatedText();
    return { text, title: text };
  }
  const text = String(value.text || "").trim() || emptyUpdatedText();
  const title = String(value.title || text).trim() || text;
  return { text, title };
}

/**
 * @param {HTMLElement} root
 * @param {object} opts
 */
function mountOhTopbar(root, opts = {}) {
  if (root && root._ohTopbarApi && typeof root._ohTopbarApi.destroy === "function") {
    try {
      root._ohTopbarApi.destroy();
    } catch {
      /* ignore */
    }
  }
  const liveOpts = { ...opts };
  const mode = liveOpts.mode === "export" ? "export" : "standalone";
  const t = (key) => ohT(key);
  const idPrefix = liveOpts.idPrefix == null ? "" : String(liveOpts.idPrefix);
  const nid = (name) => idPrefix + name;

  applyTheme(readTheme(), { notify: false });
  applyLocale(readLocale(), { notify: false });

  closeBodyMenus();
  root.innerHTML = "";
  root.className = "oh-topbar";
  root.dataset.mode = mode;
  root.dataset.embedded = String(isEmbedded());
  root.dataset.openAs = liveOpts.openAs || (mode === "export" ? "export" : "standalone");
  const hasProjects =
    Boolean(liveOpts.projectSelect) || (Array.isArray(liveOpts.projects) && liveOpts.projects.length);
  const noProject = liveOpts.projects === null || !hasProjects;
  root.classList.toggle("is-no-project", noProject);

  const left = el("div", { className: "oh-topbar__left" });
  const mid = el("div", { className: "oh-topbar__mid oh-topbar__secondary" });
  const right = el("div", { className: "oh-topbar__right" });

  const brand = mode === "export" ? liveOpts.exportBrand || liveOpts.brandText : liveOpts.brandText;
  if (brand !== false) {
    left.appendChild(el("strong", { className: "oh-topbar__brand", text: brand || "" }));
  }
  let subtitleNode = null;
  if (liveOpts.subtitle) {
    subtitleNode = el("span", { className: "oh-topbar__sub", text: liveOpts.subtitle });
    left.appendChild(subtitleNode);
  }

  let projectSelect = null;
  let projectBadge = null;
  if (liveOpts.projects !== null) {
    if (liveOpts.projectSelect) projectSelect = liveOpts.projectSelect;
    else if (Array.isArray(liveOpts.projects) && liveOpts.projects.length > 1) {
      projectSelect = buildProjectSelect(liveOpts.projects, liveOpts.projectId, nid);
    } else if (Array.isArray(liveOpts.projects) && liveOpts.projects.length === 1) {
      const only = projectEntry(liveOpts.projects[0]);
      projectBadge = el("span", {
        className: "oh-topbar__pill oh-topbar__project-badge",
        id: nid("oh-project-badge"),
        text: only.name,
        title: only.name,
      });
    }
  }
  // Keep opts alias so the rest of the mount path can mutate live config.
  opts = liveOpts;

  let projectBtn = null;
  if (projectSelect) {
    projectSelect.classList.add("oh-topbar__project-native");
    left.appendChild(projectSelect);
    projectBtn = el("button", {
      type: "button",
      className: "oh-topbar__project-btn oh-project-btn",
      id: nid("oh-project-btn"),
      "aria-haspopup": "listbox",
      "aria-expanded": "false",
    });
    left.appendChild(projectBtn);
  } else if (projectBadge) {
    left.appendChild(projectBadge);
  }

  if (mode !== "export" && opts.showViewSeg !== false) {
    const viewBoard = opts.forceViewLabels ? "看板" : t("board");
    const viewAdmin = opts.forceViewLabels ? "管理" : t("admin");
    const seg = el("div", { className: "oh-topbar__seg oh-segmented oh-view-seg", id: nid("oh-view-seg") }, [
      el("button", {
        type: "button",
        "data-view": "board",
        "aria-pressed": String((opts.view || "board") === "board"),
        text: viewBoard,
        onClick: () => opts.onViewChange && opts.onViewChange("board"),
      }),
      el("button", {
        type: "button",
        "data-view": "admin",
        "aria-pressed": String(opts.view === "admin"),
        text: viewAdmin,
        onClick: () => {
          if (opts.onViewChange) opts.onViewChange("admin");
          if (opts.navigateAdmin !== false) navigateAdmin(opts);
        },
      }),
    ]);
    left.appendChild(seg);
  }
  if (opts.leftExtra) left.appendChild(opts.leftExtra);
  if (Array.isArray(opts.actions)) {
    opts.actions.forEach((node) => {
      if (node) mid.appendChild(node);
    });
  }

  if (opts.fxBadge) {
    const fxNode = opts.fxBadge;
    if (fxNode && !fxNode.querySelector?.(".oh-topbar__online")) {
      if (fxNode.classList && fxNode.classList.contains("oh-topbar__fx")) {
        const text = fxNode.textContent || "";
        fxNode.textContent = "";
        fxNode.appendChild(el("span", { className: "oh-topbar__online", "aria-hidden": "true" }));
        fxNode.appendChild(el("span", { className: "oh-topbar__fx-text", text }));
      }
    }
    mid.appendChild(fxNode);
  }
  if (opts.displaySeg) mid.appendChild(opts.displaySeg);
  let updatedNode = null;
  if (opts.updatedAt !== undefined && opts.updatedAt !== false) {
    const initial = normalizeUpdatedAt(opts.updatedAt === true ? null : opts.updatedAt);
    updatedNode = el("span", {
      className: "oh-topbar__updated",
      id: nid("oh-updated"),
      text: initial.text,
      title: initial.title,
    });
    mid.appendChild(updatedNode);
  }
  if (opts.onRefresh) {
    mid.appendChild(
      el("button", {
        type: "button",
        className: "oh-icon-btn oh-refresh",
        id: nid("oh-refresh"),
        title: t("refresh"),
        "aria-label": t("refresh"),
        html: iconHtml("refresh"),
        onClick: opts.onRefresh,
      })
    );
  }
  if (mode !== "export" && opts.exportHref) {
    mid.appendChild(
      el("a", {
        className: "oh-icon-btn oh-export",
        id: nid("oh-export"),
        href: opts.exportHref,
        target: "_blank",
        rel: "noopener noreferrer",
        title: t("exportView"),
        "aria-label": t("exportView"),
        html: iconHtml("export"),
      })
    );
  }
  if (opts.midExtra) mid.appendChild(opts.midExtra);
  const overflowItems = Array.isArray(opts.overflowItems) ? opts.overflowItems.filter((item) => item && item.node) : [];
  overflowItems.forEach((item) => {
    if (item.node && !mid.contains(item.node) && !left.contains(item.node)) mid.appendChild(item.node);
  });

  const overflowBtn = el("button", {
    type: "button",
    className: "oh-icon-btn oh-topbar__overflow oh-overflow",
    id: nid("oh-overflow"),
    title: t("more"),
    "aria-label": t("more"),
    "aria-expanded": "false",
    html: iconHtml("more"),
  });

  right.appendChild(el("span", { className: "oh-topbar__divider", "aria-hidden": "true" }));

  const themeCycle = ["system", "light", "dark"];
  const themeBtn = el("button", {
    type: "button",
    className: "oh-icon-btn oh-theme",
    id: nid("oh-theme"),
    title: t(readTheme() === "light" || readTheme() === "dark" ? readTheme() : "system"),
    "aria-label": t(readTheme() === "light" || readTheme() === "dark" ? readTheme() : "system"),
    html: iconHtml(readTheme() === "dark" ? "themeDark" : readTheme() === "light" ? "themeLight" : "themeSystem"),
    onClick: () => {
      const cur = readTheme();
      const next = themeCycle[(themeCycle.indexOf(cur) + 1) % themeCycle.length];
      applyTheme(next);
      themeBtn.title = t(next);
      themeBtn.setAttribute("aria-label", t(next));
      themeBtn.innerHTML = iconHtml(next === "dark" ? "themeDark" : next === "light" ? "themeLight" : "themeSystem");
      if (opts.onThemeChange) opts.onThemeChange(next);
    },
  });
  right.appendChild(themeBtn);

  const changelogCfg = opts.changelog && typeof opts.changelog === "object" ? opts.changelog : null;
  const changelogEntries = changelogCfg && Array.isArray(changelogCfg.entries) ? changelogCfg.entries : [];
  const changelogSeenKey = (changelogCfg && changelogCfg.seenKey) || "oh-changelog-seen";
  const changelogVersion = String(
    (changelogCfg && changelogCfg.version) ||
      (changelogEntries[0] && (changelogEntries[0].version || changelogEntries[0].date || changelogEntries[0].title)) ||
      ""
  );
  function changelogSeen() {
    try {
      return localStorage.getItem(changelogSeenKey) || "";
    } catch {
      return "";
    }
  }
  function markChangelogSeen() {
    if (!changelogVersion) return;
    try {
      localStorage.setItem(changelogSeenKey, changelogVersion);
    } catch {
      /* ignore */
    }
  }
  const changelogPanel = el("div", {
    className: "oh-changelog-panel",
    id: nid("oh-changelog-panel"),
    hidden: true,
    role: "dialog",
    "aria-labelledby": nid("oh-changelog-title"),
  });
  function fillChangelog() {
    changelogPanel.replaceChildren(el("h3", { id: nid("oh-changelog-title"), text: t("changelog") }));
    if (!changelogEntries.length) {
      changelogPanel.appendChild(el("p", { text: t("changelogEmpty") }));
      return;
    }
    changelogEntries.forEach((item) => {
      const block = el("article", { className: "oh-changelog-item" });
      const heading = [item.date || item.version, item.title].filter(Boolean).join(" · ");
      block.appendChild(el("strong", { text: heading || t("changelog") }));
      [].concat(item.body || []).forEach((line) => {
        const text = String(line || "");
        if (text && text !== String(item.title || "")) block.appendChild(el("p", { text }));
      });
      changelogPanel.appendChild(block);
    });
  }
  fillChangelog();
  const changelogDot = el("span", { className: "oh-changelog-dot", hidden: true, "aria-hidden": "true" });
  const changelogBtn = el("button", {
    type: "button",
    className: "oh-icon-btn oh-changelog-btn oh-changelog",
    id: nid("oh-changelog"),
    title: t("changelog"),
    "aria-label": t("changelog"),
    "aria-expanded": "false",
    "aria-controls": nid("oh-changelog-panel"),
    html: iconHtml("changelog"),
    hidden: !changelogCfg,
    onClick: (ev) => {
      ev.stopPropagation();
      markChangelogSeen();
      changelogDot.hidden = true;
      if (changelogCfg && typeof changelogCfg.onOpen === "function") {
        changelogCfg.onOpen();
        return;
      }
      const open = changelogPanel.hidden;
      changelogPanel.hidden = !open;
      changelogBtn.setAttribute("aria-expanded", String(open));
      changelogBtn.classList.toggle("on", open);
    },
  });
  changelogBtn.appendChild(changelogDot);
  if (changelogCfg) {
    changelogDot.hidden = !changelogVersion || changelogSeen() === changelogVersion;
    right.appendChild(changelogBtn);
  }

  const localeBtn = el("button", {
    type: "button",
    className: "oh-icon-btn oh-locale",
    id: nid("oh-locale"),
    title: readLocale() === "en" ? "中文" : "English",
    "aria-label": readLocale() === "en" ? "中文" : "English",
    html: iconHtml("locale"),
    onClick: () => {
      const next = readLocale() === "en" ? "zh" : "en";
      applyLocale(next);
      localeBtn.title = next === "en" ? "中文" : "English";
      localeBtn.setAttribute("aria-label", next === "en" ? "中文" : "English");
      api.applyLabels();
      if (opts.onLocaleChange) opts.onLocaleChange(next);
      if (opts.remountOnLocale) mountOhTopbar(root, { ...opts, view: opts.view });
    },
  });
  right.appendChild(localeBtn);

  const prefs = el("div", {
    className: "oh-prefs-panel",
    id: nid("oh-prefs"),
    hidden: true,
    role: "dialog",
    "aria-labelledby": nid("oh-prefs-title"),
  });

  const settingsBtn = el("button", {
    type: "button",
    className: "oh-icon-btn oh-settings",
    id: nid("oh-settings"),
    title: t("about"),
    "aria-label": t("about"),
    "aria-expanded": "false",
    "aria-controls": nid("oh-prefs"),
    html: iconHtml("about"),
    onClick: (ev) => {
      ev.stopPropagation();
      setPrefsOpen(prefs.hidden);
    },
  });
  right.appendChild(settingsBtn);

  const userBtn = el("button", {
    type: "button",
    className: "oh-icon-btn oh-user",
    id: nid("oh-user"),
    title: t("account"),
    "aria-label": t("account"),
    html: iconHtml("user"),
    onClick: () => {
      let toast = document.getElementById("oh-toast") || document.getElementById("si-toast");
      if (!toast) {
        toast = el("div", { id: "oh-toast", className: "oh-toast si-toast", hidden: true });
        document.body.appendChild(toast);
      }
      toast.textContent = t("accountPending");
      toast.hidden = false;
      toast.style.zIndex = "90";
      clearTimeout(toast._timer);
      toast._timer = setTimeout(() => {
        toast.hidden = true;
      }, 2800);
    },
  });
  right.appendChild(userBtn);

  root.append(left, overflowBtn, mid, right, prefs, changelogPanel);

  function currentProjectName() {
    const sel = projectSelect && projectSelect.querySelector("select");
    if (!sel) return "";
    const opt = sel.selectedOptions && sel.selectedOptions[0];
    return (opt && opt.textContent) || sel.value || "";
  }

  function syncProjectButton() {
    if (!projectBtn) return;
    const name = currentProjectName();
    projectBtn.textContent = name || t("project");
    projectBtn.title = name || t("project");
    projectBtn.setAttribute("aria-label", `${t("project")} ${name}`.trim());
  }

  function setProjectMenuOpen(open) {
    closeBodyMenus();
    if (projectBtn) projectBtn.setAttribute("aria-expanded", "false");
    overflowBtn.setAttribute("aria-expanded", "false");
    if (!open || !projectSelect) return;
    const sel = projectSelect.querySelector("select");
    if (!sel) return;
    const menu = el("div", { className: "oh-project-menu", role: "listbox", id: nid("oh-project-menu") });
    [...sel.options].forEach((opt) => {
      const item = el("button", {
        type: "button",
        className: "oh-project-menu__item",
        role: "option",
        "aria-selected": String(opt.selected),
        text: opt.textContent,
        onClick: () => {
          if (sel.value !== opt.value) {
            sel.value = opt.value;
            sel.dispatchEvent(new Event("change", { bubbles: true }));
          }
          syncProjectButton();
          setProjectMenuOpen(false);
          projectBtn.focus();
        },
      });
      menu.appendChild(item);
    });
    document.body.appendChild(menu);
    const box = projectBtn.getBoundingClientRect();
    menu.style.top = `${Math.round(box.bottom + 6)}px`;
    menu.style.left = `${Math.round(Math.min(box.left, window.innerWidth - menu.offsetWidth - 8))}px`;
    projectBtn.setAttribute("aria-expanded", "true");
  }

  if (projectBtn) {
    projectBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const open = projectBtn.getAttribute("aria-expanded") !== "true";
      setProjectMenuOpen(open);
    });
    const sel = projectSelect.querySelector("select");
    if (sel) {
      sel.addEventListener("change", () => {
        syncProjectButton();
        if (opts.onProjectChange) opts.onProjectChange(sel.value);
      });
    }
    syncProjectButton();
  }

  function fillPrefs() {
    prefs.innerHTML = "";
    prefs.append(
      el("h3", { id: nid("oh-prefs-title"), text: t("about") }),
      el("p", { text: t("prefsSaved") }),
      el("p", { text: t("openedAs") + openAsText(opts, mode) }),
      el("p", { text: t("accountPendingLong") })
    );
  }

  function setPrefsOpen(open) {
    prefs.hidden = !open;
    settingsBtn.setAttribute("aria-expanded", String(open));
    if (open) {
      fillPrefs();
      const closeBtn = prefs.querySelector("button, [href]");
      if (closeBtn) closeBtn.focus();
    } else {
      settingsBtn.focus();
    }
  }

  fillPrefs();

  function overflowedRight() {
    return [
      userBtn,
      settingsBtn,
      changelogCfg ? changelogBtn : null,
      themeBtn,
      localeBtn,
      mid.querySelector(".oh-refresh"),
    ].filter(Boolean);
  }

  function foldTextNodes(folded) {
    [subtitleNode, updatedNode].forEach((node) => {
      if (!node) return;
      node.classList.toggle("is-folded", folded);
      muteNode(node, folded);
    });
  }

  function restoreTextNodes() {
    [subtitleNode, updatedNode].forEach((node) => {
      if (!node) return;
      node.classList.remove("is-folded");
      muteNode(node, false);
    });
  }

  function visibleBox(node) {
    if (!node || node.hidden || node.classList.contains("is-collapsed")) return null;
    const cs = getComputedStyle(node);
    if (cs.display === "none" || cs.visibility === "hidden") return null;
    const r = node.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return null;
    return r;
  }

  function boxesOverlap(a, b) {
    return !(a.right <= b.left + 0.5 || b.right <= a.left + 0.5 || a.bottom <= b.top + 0.5 || b.bottom <= a.top + 0.5);
  }

  function projectControl() {
    if (projectBtn && !projectBtn.hidden) return projectBtn;
    if (projectBadge && !projectBadge.hidden) return projectBadge;
    return null;
  }

  function projectTruncated() {
    const node = projectControl();
    if (!node) return false;
    const style = getComputedStyle(node);
    if (style.display === "none" || style.visibility === "hidden") return false;
    const maxW = parseFloat(style.maxWidth);
    // At the CSS max-width cap, ellipsis is the intended stop for long names.
    if (Number.isFinite(maxW) && node.clientWidth + 1 >= maxW) return false;
    return node.scrollWidth > node.clientWidth + 1;
  }

  function topbarCrowded() {
    if (root.scrollWidth > root.clientWidth + 1) return true;
    // Only leaf controls — segment wrappers contain their buttons and would
    // false-positive as "overlap" against those children.
    const nodes = [
      ...left.querySelectorAll("button, a, .oh-topbar__project-btn"),
      overflowBtn,
      ...mid.querySelectorAll("button, a, .oh-topbar__fx"),
      ...right.querySelectorAll("button"),
    ];
    const boxes = [];
    for (const node of nodes) {
      const box = visibleBox(node);
      if (box) boxes.push(box);
    }
    for (let i = 0; i < boxes.length; i += 1) {
      for (let j = i + 1; j < boxes.length; j += 1) {
        if (boxesOverlap(boxes[i], boxes[j])) return true;
      }
    }
    return false;
  }

  function layoutProject() {
    const useBtn = window.innerWidth <= PROJECT_BTN_MAX && !!projectBtn;
    root.classList.toggle("is-project-btn", useBtn);
    if (projectSelect) muteNode(projectSelect, useBtn);
    if (projectBtn) {
      projectBtn.hidden = !useBtn;
      muteNode(projectBtn, !useBtn);
    }
    if (!useBtn) setProjectMenuOpen(false);
    syncProjectButton();
  }

  function overflowProductNodes() {
    return overflowItems.map((item) => item.node).filter(Boolean);
  }

  function restoreOverflowNodes() {
    restoreTextNodes();
    overflowedRight().forEach((n) => {
      muteNode(n, false);
      n.classList.remove("is-collapsed");
    });
    overflowProductNodes().forEach((node) => {
      node.classList.remove("is-collapsed");
      muteNode(node, false);
    });
  }

  function collectOverflowMenuItems() {
    const extras = [];
    const refresh = mid.querySelector(".oh-refresh");
    if (refresh && refresh.classList.contains("is-collapsed")) extras.push({ node: refresh, label: t("refresh") });
    const exp = mid.querySelector(".oh-export");
    if (exp && (exp.classList.contains("is-collapsed") || getComputedStyle(exp).display === "none")) {
      extras.push({ node: exp, label: t("exportView") });
    }
    [".oh-topbar__fx", "#display-seg"].forEach((sel) => {
      const node = mid.querySelector(sel);
      if (node && !node.hidden && getComputedStyle(node).display === "none") {
        extras.push({ node, label: node.title || node.getAttribute("aria-label") || t("more") });
      }
    });
    overflowItems.forEach((item) => {
      const node = item.node;
      if (!node || node.hidden) return;
      if (node.classList.contains("is-collapsed") || getComputedStyle(node).display === "none") {
        extras.push({ node, label: item.label || node.title || node.getAttribute("aria-label") || node.textContent || t("more") });
      }
    });
    if (localeBtn.classList.contains("is-collapsed")) extras.push({ node: localeBtn, label: localeBtn.title });
    if (themeBtn.classList.contains("is-collapsed")) extras.push({ node: themeBtn, label: themeBtn.title });
    if (settingsBtn && settingsBtn.classList.contains("is-collapsed")) extras.push({ node: settingsBtn, label: settingsBtn.title });
    if (userBtn.classList.contains("is-collapsed")) extras.push({ node: userBtn, label: userBtn.title });
    if (changelogCfg && changelogBtn.classList.contains("is-collapsed")) extras.push({ node: changelogBtn, label: changelogBtn.title });
    return extras.filter((item) => item.node);
  }

  function layoutOverflow() {
    restoreOverflowNodes();
    root.classList.remove("has-overflow-items");
    overflowBtn.hidden = true;
    muteNode(overflowBtn, true);
    overflowBtn.setAttribute("aria-expanded", "false");
    root._overflowMenuItems = [];
    root._overflowHidden = [];

    const fits = () => !topbarCrowded() && !projectTruncated();
    // Prefer hiding non-interactive text before collapsing usable buttons.
    if (!fits() && subtitleNode) {
      subtitleNode.classList.add("is-folded");
      muteNode(subtitleNode, true);
    }
    if (!fits() && updatedNode) {
      updatedNode.classList.add("is-folded");
      muteNode(updatedNode, true);
    }

    const narrow = window.innerWidth <= 767;
    if (!narrow) return;

    overflowItems.forEach((item) => {
      if (!item.node || item.node.hidden) return;
      item.node.classList.add("is-collapsed");
      muteNode(item.node, true);
    });

    const refresh = mid.querySelector(".oh-refresh");
    const order = [userBtn, settingsBtn, changelogCfg ? changelogBtn : null, themeBtn, localeBtn, refresh].filter(
      Boolean
    );
    const hidden = [];
    if (!fits()) {
      for (const node of order) {
        if (fits()) break;
        if (node.classList.contains("is-collapsed")) continue;
        node.classList.add("is-collapsed");
        muteNode(node, true);
        hidden.push(node);
      }
    }
    // All collapsible icons are already in …; stop even if a capped long name still ellipsizes.
    const menuItems = collectOverflowMenuItems();
    root._overflowHidden = hidden;
    root._overflowMenuItems = menuItems;
    if (menuItems.length) {
      root.classList.add("has-overflow-items");
      overflowBtn.hidden = false;
      muteNode(overflowBtn, false);
    }
  }

  function openOverflowMenu() {
    const extras = root._overflowMenuItems || collectOverflowMenuItems();
    if (!extras.length) return;
    closeBodyMenus();
    overflowBtn.setAttribute("aria-expanded", "true");
    const menu = el("div", { className: "oh-overflow-menu", id: nid("oh-overflow-menu"), role: "menu" });
    extras.forEach((item) => {
      menu.appendChild(
        el("button", {
          type: "button",
          className: "oh-overflow-menu__item",
          role: "menuitem",
          text: item.label,
          onClick: () => {
            item.node.click();
            overflowBtn.setAttribute("aria-expanded", "false");
            closeBodyMenus();
          },
        })
      );
    });
    document.body.appendChild(menu);
    const box = overflowBtn.getBoundingClientRect();
    menu.style.top = `${Math.round(box.bottom + 6)}px`;
    menu.style.left = `${Math.round(Math.max(8, box.right - menu.offsetWidth))}px`;
  }

  overflowBtn.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const open = overflowBtn.getAttribute("aria-expanded") !== "true";
    if (open) openOverflowMenu();
    else {
      overflowBtn.setAttribute("aria-expanded", "false");
      closeBodyMenus();
    }
  });

  const onDoc = (ev) => {
    if (!prefs.hidden && !root.contains(ev.target) && !prefs.contains(ev.target)) setPrefsOpen(false);
    if (!changelogPanel.hidden && !root.contains(ev.target) && !changelogPanel.contains(ev.target)) {
      changelogPanel.hidden = true;
      changelogBtn.setAttribute("aria-expanded", "false");
      changelogBtn.classList.remove("on");
    }
    if (!ev.target.closest?.(".oh-project-menu, .oh-project-btn, .oh-overflow-menu, .oh-overflow")) {
      closeBodyMenus();
      if (projectBtn) projectBtn.setAttribute("aria-expanded", "false");
      overflowBtn.setAttribute("aria-expanded", "false");
    }
  };
  const onKey = (ev) => {
    if (ev.key !== "Escape") return;
    if (!prefs.hidden) {
      setPrefsOpen(false);
      ev.preventDefault();
      return;
    }
    if (!changelogPanel.hidden) {
      changelogPanel.hidden = true;
      changelogBtn.setAttribute("aria-expanded", "false");
      changelogBtn.classList.remove("on");
      ev.preventDefault();
      return;
    }
    if (document.getElementById(nid("oh-project-menu")) || document.getElementById(nid("oh-overflow-menu"))) {
      closeBodyMenus();
      if (projectBtn) {
        projectBtn.setAttribute("aria-expanded", "false");
        projectBtn.focus();
      }
      overflowBtn.setAttribute("aria-expanded", "false");
    }
  };
  const onResize = () => {
    layoutProject();
    layoutOverflow();
  };
  document.addEventListener("click", onDoc);
  document.addEventListener("keydown", onKey);
  window.addEventListener("resize", onResize);

  const onMsg = (ev) => {
    if (ev.source !== window.parent) return;
    const data = ev.data || {};
    if (data.source !== "platform-preference") return;
    if (data.key === THEME_KEY) applyTheme(data.value, { notify: false });
    if (data.key === LOCALE_KEY) {
      const next = data.value === "en" ? "en" : "zh";
      const prev = readLocale();
      applyLocale(next, { notify: false });
      api.applyLabels();
      if (next === prev) return;
      if (opts.onLocaleChange) opts.onLocaleChange(next);
      if (opts.remountOnLocale) mountOhTopbar(root, { ...opts, view: opts.view });
    }
  };
  window.addEventListener("message", onMsg);

  const api = {
    root,
    applyLabels() {
      const viewBoard = opts.forceViewLabels ? "看板" : t("board");
      const viewAdmin = opts.forceViewLabels ? "管理" : t("admin");
      root.querySelectorAll(".oh-view-seg button").forEach((b) => {
        b.textContent = b.dataset.view === "admin" ? viewAdmin : viewBoard;
      });
      const refresh = mid.querySelector(".oh-refresh");
      if (refresh) {
        refresh.title = t("refresh");
        refresh.setAttribute("aria-label", t("refresh"));
      }
      const exp = mid.querySelector(".oh-export");
      if (exp) {
        exp.title = t("exportView");
        exp.setAttribute("aria-label", t("exportView"));
      }
      overflowBtn.title = t("more");
      overflowBtn.setAttribute("aria-label", t("more"));
      settingsBtn.title = t("about");
      settingsBtn.setAttribute("aria-label", t("about"));
      userBtn.title = t("account");
      userBtn.setAttribute("aria-label", t("account"));
      if (changelogCfg) {
        changelogBtn.title = t("changelog");
        changelogBtn.setAttribute("aria-label", t("changelog"));
        fillChangelog();
      }
      localeBtn.title = readLocale() === "en" ? "中文" : "English";
      localeBtn.setAttribute("aria-label", localeBtn.title);
      themeBtn.title = t(readTheme() === "light" || readTheme() === "dark" ? readTheme() : "system");
      themeBtn.setAttribute("aria-label", themeBtn.title);
      fillPrefs();
      if (updatedNode) {
        const empty = emptyUpdatedText();
        if (!updatedNode.textContent || updatedNode.textContent === "更新 —" || updatedNode.textContent === "Updated —") {
          updatedNode.textContent = empty;
          updatedNode.title = empty;
        } else if (updatedNode.textContent.startsWith("更新 ") || updatedNode.textContent.startsWith("Updated ")) {
          const rest = updatedNode.textContent.replace(/^(更新|Updated)\s+/, "");
          updatedNode.textContent = `${t("updatedPrefix")} ${rest}`;
        }
      }
      syncProjectButton();
      layoutProject();
      layoutOverflow();
    },
    setView(view) {
      root.querySelectorAll(".oh-view-seg button").forEach((b) => {
        b.setAttribute("aria-pressed", String(b.dataset.view === view));
      });
    },
    setFxText(text, meta = {}) {
      let badge = mid.querySelector(".oh-topbar__fx");
      if (!badge) {
        badge = el("span", { className: "oh-topbar__fx" }, [
          el("span", { className: "oh-topbar__online", "aria-hidden": "true" }),
          el("span", { className: "oh-topbar__fx-text", text: text || "" }),
        ]);
        const anchor = updatedNode || mid.querySelector(".oh-refresh") || mid.firstChild;
        if (anchor) mid.insertBefore(badge, anchor);
        else mid.appendChild(badge);
      } else {
        let label = badge.querySelector(".oh-topbar__fx-text");
        if (!label) {
          if (!badge.querySelector(".oh-topbar__online")) {
            badge.insertBefore(
              el("span", { className: "oh-topbar__online", "aria-hidden": "true" }),
              badge.firstChild
            );
          }
          label = el("span", { className: "oh-topbar__fx-text" });
          badge.appendChild(label);
        }
        label.textContent = text || "";
      }
      if (meta && meta.title) {
        badge.title = meta.title;
        badge.setAttribute("aria-label", meta.title);
      }
    },
    setUpdatedAt(text, title) {
      const next =
        arguments.length === 0
          ? normalizeUpdatedAt(null)
          : normalizeUpdatedAt({
              text: text == null || text === "" ? emptyUpdatedText() : String(text),
              title: title == null || title === "" ? String(text || emptyUpdatedText()) : String(title),
            });
      liveOpts.updatedAt = next;
      if (!updatedNode) {
        updatedNode = el("span", {
          className: "oh-topbar__updated",
          id: nid("oh-updated"),
          text: next.text,
          title: next.title,
        });
        const refresh = mid.querySelector(".oh-refresh");
        if (refresh) mid.insertBefore(updatedNode, refresh);
        else mid.appendChild(updatedNode);
      } else {
        updatedNode.textContent = next.text;
        updatedNode.title = next.title;
      }
      layoutOverflow();
    },
    setSubtitle(text) {
      const value = text == null ? "" : String(text);
      liveOpts.subtitle = value;
      if (!value) {
        if (subtitleNode) {
          subtitleNode.remove();
          subtitleNode = null;
        }
        layoutOverflow();
        return;
      }
      if (!subtitleNode) {
        subtitleNode = el("span", { className: "oh-topbar__sub", text: value });
        const brandNode = left.querySelector(".oh-topbar__brand");
        if (brandNode && brandNode.nextSibling) left.insertBefore(subtitleNode, brandNode.nextSibling);
        else if (brandNode) brandNode.after(subtitleNode);
        else left.insertBefore(subtitleNode, left.firstChild);
      } else {
        subtitleNode.textContent = value;
      }
      layoutOverflow();
    },
    setProjects(projects, projectId) {
      const rows = Array.isArray(projects) ? projects.map(projectEntry).filter((row) => row.id) : [];
      const nextId = projectId == null ? liveOpts.projectId : projectId;
      liveOpts.projects = rows;
      liveOpts.projectId = nextId;
      liveOpts.projectSelect = undefined;
      const remounted = mountOhTopbar(root, liveOpts);
      return remounted;
    },
    setBoardChromeVisible(visible) {
      const show = visible !== false;
      mid.querySelectorAll(".oh-topbar__fx, #display-seg, .oh-topbar__seg[data-role=display]").forEach((n) => {
        n.hidden = !show;
      });
      if (opts.displaySeg) opts.displaySeg.hidden = !show;
      if (opts.fxBadge) opts.fxBadge.hidden = !show;
      root.dataset.boardChrome = show ? "1" : "0";
      layoutOverflow();
    },
    destroy() {
      document.removeEventListener("click", onDoc);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("message", onMsg);
      closeBodyMenus();
      if (root._ohTopbarApi === api) root._ohTopbarApi = null;
    },
  };

  root._ohTopbarApi = api;
  layoutProject();
  layoutOverflow();
  requestAnimationFrame(() => {
    layoutProject();
    layoutOverflow();
  });
  return api;
}

/* delta-badge.js */
/** Delta formatter. Zero-build ESM. No 新增/持平 and no +0.0 / -0.0. */

function dbAsNumber(dbValue) {
  const dbNum = Number(dbValue);
  return Number.isFinite(dbNum) ? dbNum : 0;
}

function dbToneFor(dbDelta, dbPolarity) {
  if (Math.abs(dbDelta) < 0.1) return "flat";
  if (dbDelta > 0) return dbPolarity === "good-down" ? "down-alert" : "up";
  if (dbPolarity === "neutral-down") return "down-muted";
  if (dbPolarity === "good-down") return "up";
  return "down-alert";
}

function dbFormatMagnitude(dbDelta, dbFormat) {
  const dbAbs = Math.abs(dbDelta);
  if (dbFormat === "count") return String(Math.round(dbAbs));
  return dbAbs.toFixed(1);
}

function dbSuffixFor(dbFormat) {
  if (dbFormat === "pp") return "pp";
  if (dbFormat === "percent") return "%";
  return "";
}

function formatDeltaBadge(dbInput) {
  const dbOpts = dbInput || {};
  const dbFormat = dbOpts.format === "percent" || dbOpts.format === "count" ? dbOpts.format : "pp";
  const dbPolarity = dbOpts.polarity === "good-up" || dbOpts.polarity === "good-down" ? dbOpts.polarity : "neutral-down";
  const dbHasPrior = dbOpts.hasPrior !== false && dbOpts.previous != null && dbOpts.previous !== "";
  const dbDenom = dbOpts.denom == null ? null : dbAsNumber(dbOpts.denom);
  const dbPrevDenom = dbOpts.prevDenom == null ? null : dbAsNumber(dbOpts.prevDenom);
  const dbCurrent = dbAsNumber(dbOpts.current);
  const dbPrevious = dbAsNumber(dbOpts.previous);
  let dbReason = "";
  if (!dbHasPrior) dbReason = "no-prior";
  else if ((dbDenom != null && dbDenom < 10) || (dbPrevDenom != null && dbPrevDenom < 10)) dbReason = "small-denom";

  let dbDelta = 0;
  if (!dbReason) {
    if (dbFormat === "pp") dbDelta = dbCurrent - dbPrevious;
    else if (dbFormat === "percent") dbDelta = dbPrevious === 0 ? 0 : ((dbCurrent - dbPrevious) / Math.abs(dbPrevious)) * 100;
    else dbDelta = dbCurrent - dbPrevious;
    if (dbFormat === "percent" && dbPrevious === 0) dbReason = "no-prior";
    else if (Math.abs(dbDelta) < 0.1) dbReason = "flat";
  }

  const dbDetail = dbOpts.detail || dbOpts.title || "";
  if (dbReason) {
    return { text: "—", tone: "flat", title: dbDetail, reason: dbReason, delta: 0 };
  }
  const dbSign = dbDelta > 0 ? "+" : "-";
  const dbText = dbSign + dbFormatMagnitude(dbDelta, dbFormat) + dbSuffixFor(dbFormat);
  return { text: dbText, tone: dbToneFor(dbDelta, dbPolarity), title: dbDetail, reason: "", delta: dbDelta };
}

function renderDeltaBadge(dbHost, dbInput) {
  if (!dbHost) return formatDeltaBadge(dbInput);
  const dbSpec = formatDeltaBadge(dbInput);
  dbHost.className = "oh-delta-badge is-" + dbSpec.tone;
  dbHost.textContent = dbSpec.text;
  if (dbSpec.title) dbHost.title = dbSpec.title;
  else dbHost.removeAttribute("title");
  return dbSpec;
}

if (typeof globalThis !== "undefined") {
  globalThis.OHShared = Object.assign({}, globalThis.OHShared || {}, {
    formatDeltaBadge: formatDeltaBadge,
    renderDeltaBadge: renderDeltaBadge,
  });
}

/* info-tip.js */
/** Info tip. Desktop hover, touch click, Esc closes. */

let itSeq = 0;
const IT_OPEN = new Set();

function itCloseTip(itTip) {
  if (!itTip) return;
  const itPanel = itTip.querySelector(".oh-infotip-panel");
  const itBtn = itTip.querySelector(".oh-infotip-btn");
  if (itPanel) itPanel.hidden = true;
  if (itBtn) itBtn.setAttribute("aria-expanded", "false");
  itTip.classList.remove("is-open", "is-flip-x", "is-flip-y");
  IT_OPEN.delete(itTip);
}

function itCloseAll(itExcept) {
  [...IT_OPEN].forEach((itItem) => {
    if (itItem !== itExcept) itCloseTip(itItem);
  });
}

function itPlaceTip(itTip) {
  const itPanel = itTip.querySelector(".oh-infotip-panel");
  const itBtn = itTip.querySelector(".oh-infotip-btn");
  if (!itPanel || itPanel.hidden || !itBtn) return;
  const itPad = 8;
  const itBtnRect = itBtn.getBoundingClientRect();
  itPanel.style.position = "fixed";
  itPanel.style.right = "auto";
  itPanel.style.bottom = "auto";
  itPanel.style.left = Math.max(itPad, itBtnRect.left) + "px";
  itPanel.style.top = (itBtnRect.bottom + 6) + "px";
  const itRect = itPanel.getBoundingClientRect();
  let itLeft = itRect.left;
  let itTop = itRect.top;
  if (itRect.right > window.innerWidth - itPad) {
    itLeft = Math.max(itPad, window.innerWidth - itPad - itRect.width);
  }
  if (itLeft < itPad) itLeft = itPad;
  if (itRect.bottom > window.innerHeight - itPad) {
    itTop = Math.max(itPad, itBtnRect.top - 6 - itRect.height);
  }
  itPanel.style.left = itLeft + "px";
  itPanel.style.top = itTop + "px";
}

function itOpenTip(itTip) {
  const itPanel = itTip.querySelector(".oh-infotip-panel");
  const itBtn = itTip.querySelector(".oh-infotip-btn");
  if (!itPanel || !itBtn) return;
  itCloseAll(itTip);
  itPanel.hidden = false;
  itBtn.setAttribute("aria-expanded", "true");
  itTip.classList.add("is-open");
  IT_OPEN.add(itTip);
  itPlaceTip(itTip);
}

function itBindGlobal() {
  if (itBindGlobal.done) return;
  itBindGlobal.done = true;
  document.addEventListener("keydown", (itEvent) => {
    if (itEvent.key === "Escape") itCloseAll();
  });
  document.addEventListener("click", (itEvent) => {
    const itTip = itEvent.target && itEvent.target.closest ? itEvent.target.closest(".oh-infotip") : null;
    if (!itTip) itCloseAll();
  });
}

function mountInfoTip(itHost, itOptions) {
  if (!itHost) return null;
  const itOpts = itOptions || {};
  const itCopy = itOpts.text == null ? "" : String(itOpts.text);
  const itAria = itOpts.label || "说明";
  itSeq += 1;
  const itPanelId = itOpts.id || ("oh-infotip-" + itSeq);
  itHost.classList.add("oh-infotip");
  itHost.innerHTML = "";
  const itTrigger = document.createElement("button");
  itTrigger.type = "button";
  itTrigger.className = "oh-infotip-btn";
  itTrigger.setAttribute("aria-label", itAria);
  itTrigger.setAttribute("aria-describedby", itPanelId);
  itTrigger.setAttribute("aria-expanded", "false");
  itTrigger.textContent = "ⓘ";
  const itBubble = document.createElement("div");
  itBubble.className = "oh-infotip-panel";
  itBubble.id = itPanelId;
  itBubble.setAttribute("role", "tooltip");
  itBubble.hidden = true;
  itBubble.textContent = itCopy;
  itHost.append(itTrigger, itBubble);
  itBindGlobal();

  const itFineHover = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  itTrigger.addEventListener("click", (itEvent) => {
    itEvent.preventDefault();
    itEvent.stopPropagation();
    if (itBubble.hidden) itOpenTip(itHost);
    else itCloseTip(itHost);
  });
  if (itFineHover) {
    itHost.addEventListener("mouseenter", () => itOpenTip(itHost));
    itHost.addEventListener("mouseleave", () => itCloseTip(itHost));
  }
  return {
    setText(itNext) {
      itBubble.textContent = itNext == null ? "" : String(itNext);
    },
    close() {
      itCloseTip(itHost);
    },
  };
}

function setInfoTipText(itHost, itCopy) {
  const itBubble = itHost && itHost.querySelector(".oh-infotip-panel");
  if (itBubble) itBubble.textContent = itCopy == null ? "" : String(itCopy);
}

if (typeof globalThis !== "undefined") {
  globalThis.OHShared = Object.assign({}, globalThis.OHShared || {}, {
    mountInfoTip: mountInfoTip,
    setInfoTipText: setInfoTipText,
  });
}

/* pagination-bar.js */
/** Shared pagination bar. Unique pager source for board and admin. */

const PB_COPY = {
  zh: {
    perPage: "每页 ",
    pageSize: "每页条数",
    prev: "上一页",
    next: "下一页",
    page: (pbPage, pbPages) => "第 " + pbPage + "/" + pbPages + " 页",
  },
  en: {
    perPage: "Per page ",
    pageSize: "Rows per page",
    prev: "Previous",
    next: "Next",
    page: (pbPage, pbPages) => "Page " + pbPage + "/" + pbPages,
  },
};

function pbPageTokens(pbPage, pbPages) {
  const pbTotalPages = Math.max(1, pbPages);
  if (pbTotalPages <= 7) return Array.from({ length: pbTotalPages }, (_, pbIndex) => pbIndex + 1);
  const pbTokens = [1];
  const pbStart = Math.max(2, pbPage - 1);
  const pbEnd = Math.min(pbTotalPages - 1, pbPage + 1);
  if (pbStart > 2) pbTokens.push("…");
  for (let pbNum = pbStart; pbNum <= pbEnd; pbNum += 1) pbTokens.push(pbNum);
  if (pbEnd < pbTotalPages - 1) pbTokens.push("…");
  pbTokens.push(pbTotalPages);
  return pbTokens;
}

function pbClearNode(pbRoot) {
  while (pbRoot.firstChild) pbRoot.removeChild(pbRoot.firstChild);
}

function renderPaginationBar(pbRoot, pbOptions) {
  if (!pbRoot) return;
  const pbOpts = pbOptions || {};
  const pbTotal = Math.max(0, Number(pbOpts.total) || 0);
  const pbLimit = Math.max(1, Number(pbOpts.limit) || 50);
  const pbOffset = Math.max(0, Number(pbOpts.offset) || 0);
  if (pbOpts.leftSlot && pbOpts.leftSlot.parentNode) {
    pbOpts.leftSlot.parentNode.removeChild(pbOpts.leftSlot);
  }
  pbClearNode(pbRoot);
  pbRoot.classList.add("oh-pagination-bar");
  if (!pbTotal) {
    pbRoot.hidden = true;
    return;
  }
  pbRoot.hidden = false;
  const pbCopy = pbOpts.locale === "en" ? PB_COPY.en : PB_COPY.zh;
  const pbPage = Math.floor(pbOffset / pbLimit) + 1;
  const pbPages = Math.max(1, Math.ceil(pbTotal / pbLimit));
  const pbCompact = pbOpts.mode === "compact" || (pbOpts.mode !== "numbered" && window.innerWidth < 600);
  pbRoot.classList.toggle("is-compact", pbCompact);
  pbRoot.classList.toggle("is-numbered", !pbCompact);

  const pbWrap = document.createElement("div");
  pbWrap.className = "oh-pager-inner pager board-pager-inner";

  const pbLeft = document.createElement("div");
  pbLeft.className = "oh-pager-left pager-left";
  if (pbOpts.leftSlot) {
    const pbSlot = document.createElement("div");
    pbSlot.className = "oh-pager-slot";
    if (typeof pbOpts.leftSlot === "string") pbSlot.textContent = pbOpts.leftSlot;
    else pbSlot.appendChild(pbOpts.leftSlot);
    pbLeft.appendChild(pbSlot);
  }

  const pbRight = document.createElement("div");
  pbRight.className = "oh-pager-right pager-right";
  const pbChoices = Array.isArray(pbOpts.sizes) && pbOpts.sizes.length ? pbOpts.sizes : [50, 100, 200];
  const pbSizeLabel = document.createElement("label");
  pbSizeLabel.className = "oh-pager-size pager-size";
  const pbSizeText = document.createElement("span");
  pbSizeText.textContent = pbCopy.perPage;
  const pbSize = document.createElement("select");
  if (pbOpts.pageSizeId) pbSize.id = pbOpts.pageSizeId;
  pbSize.setAttribute("aria-label", pbCopy.pageSize);
  pbChoices.forEach((pbChoice) => {
    const pbOption = document.createElement("option");
    pbOption.value = String(pbChoice);
    pbOption.textContent = String(pbChoice);
    pbOption.selected = Number(pbChoice) === pbLimit;
    pbSize.appendChild(pbOption);
  });
  pbSize.addEventListener("change", () => {
    if (typeof pbOpts.onChange === "function") pbOpts.onChange({ limit: Number(pbSize.value), offset: 0 });
  });
  pbSizeLabel.append(pbSizeText, pbSize);

  const pbPrev = document.createElement("button");
  pbPrev.type = "button";
  pbPrev.className = "oh-btn oh-ak-btn";
  if (pbOpts.prevId) pbPrev.id = pbOpts.prevId;
  pbPrev.disabled = pbOffset <= 0;
  pbPrev.textContent = pbCopy.prev;
  pbPrev.addEventListener("click", () => {
    if (typeof pbOpts.onChange === "function") pbOpts.onChange({ offset: Math.max(0, pbOffset - pbLimit), limit: pbLimit });
  });

  const pbStatus = document.createElement("span");
  pbStatus.className = "oh-pager-status pager-status";
  pbStatus.id = "page-info";
  pbStatus.textContent = pbCopy.page(pbPage, pbPages);

  const pbPagesHost = document.createElement("span");
  pbPagesHost.className = "oh-pager-pages page-nums";
  if (!pbCompact) {
    pbPageTokens(pbPage, pbPages).forEach((pbToken) => {
      if (pbToken === "…") {
        const pbEllipsis = document.createElement("span");
        pbEllipsis.className = "oh-pager-ellipsis page-ellipsis";
        pbEllipsis.setAttribute("aria-hidden", "true");
        pbEllipsis.textContent = "…";
        pbPagesHost.appendChild(pbEllipsis);
        return;
      }
      const pbPageBtn = document.createElement("button");
      pbPageBtn.type = "button";
      pbPageBtn.className = "oh-pager-page page-num" + (pbToken === pbPage ? " on" : "");
      pbPageBtn.dataset.page = String(pbToken);
      pbPageBtn.textContent = String(pbToken);
      if (pbToken === pbPage) pbPageBtn.setAttribute("aria-current", "page");
      pbPageBtn.addEventListener("click", () => {
        if (pbToken === pbPage || typeof pbOpts.onChange !== "function") return;
        pbOpts.onChange({ offset: (pbToken - 1) * pbLimit, limit: pbLimit });
      });
      pbPagesHost.appendChild(pbPageBtn);
    });
  }

  const pbNext = document.createElement("button");
  pbNext.type = "button";
  pbNext.className = "oh-btn oh-ak-btn";
  if (pbOpts.nextId) pbNext.id = pbOpts.nextId;
  pbNext.disabled = pbOffset + pbLimit >= pbTotal;
  pbNext.textContent = pbCopy.next;
  pbNext.addEventListener("click", () => {
    if (typeof pbOpts.onChange === "function") pbOpts.onChange({ offset: pbOffset + pbLimit, limit: pbLimit });
  });

  pbRight.append(pbSizeLabel, pbPrev, pbStatus, pbPagesHost, pbNext);
  pbWrap.append(pbLeft, pbRight);
  pbRoot.appendChild(pbWrap);
}

if (typeof globalThis !== "undefined") {
  globalThis.OHShared = Object.assign({}, globalThis.OHShared || {}, {
    renderPaginationBar: renderPaginationBar,
  });
}

  global.OHShared = {
    ICONS: ICONS,
    iconHtml: iconHtml,
    OH_I18N: OH_I18N,
    ohReadLocale: ohReadLocale,
    ohT: ohT,
    mountOhTopbar: mountOhTopbar,
    applyTheme: applyTheme,
    applyLocale: applyLocale,
    readTheme: readTheme,
    readLocale: readLocale,
    isEmbedded: isEmbedded,
    formatDeltaBadge: formatDeltaBadge,
    renderDeltaBadge: renderDeltaBadge,
    mountInfoTip: mountInfoTip,
    setInfoTipText: setInfoTipText,
    renderPaginationBar: renderPaginationBar
  };
})(typeof window !== "undefined" ? window : globalThis);
