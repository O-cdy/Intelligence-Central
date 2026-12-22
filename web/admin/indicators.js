import { confirmDialog } from "/vendor/oh-admin-kit/confirm-dialog.js";
import { openSideDrawer, closeSideDrawer } from "/vendor/oh-admin-kit/side-drawer.js";
import "/vendor/oh/pagination-bar.js";
import { renderPagination } from "/vendor/oh-admin-kit/pagination.js";
import { showToast } from "/vendor/oh-admin-kit/toast.js";
import { el } from "/vendor/oh-admin-kit/dom.js";
import { userError } from "./api.js";
import { t } from "./i18n.js";

function newIndicatorId(vocabulary) {
  return `${vocabulary || "item"}-${Date.now().toString(36)}`;
}

function vocabLabel(value) {
  if (value === "place") return t("vocabPlace");
  if (value === "topic") return t("vocabTopic");
  return value;
}

function indicatorLabel(item, locale) {
  if (!item) return "";
  if (locale !== "en") return item.name || item.name_en || "";
  if (item.name_en) return item.name_en;
  if (item.vocabulary === "place" && item.kind === "country" && /^[A-Za-z]{2}$/.test(item.id || "")) {
    try {
      return new Intl.DisplayNames(["en"], { type: "region" }).of(String(item.id).toUpperCase()) || item.name;
    } catch (error) {
      return item.name || "";
    }
  }
  return item.name || "";
}

function openIndicator(ctx, item) {
  let dirty = false;
  const name = el("input", { value: item ? item.name : "" });
  const definition = el("textarea");
  definition.value = item ? item.definition || "" : "";
  const vocabulary = el("select", {}, [
    el("option", { value: "place", text: t("vocabPlace") }),
    el("option", { value: "topic", text: t("vocabTopic") }),
  ]);
  vocabulary.value = item ? item.vocabulary : (ctx.state.indicatorVocab || "place");
  [name, definition, vocabulary].forEach((node) => node.addEventListener("input", () => { dirty = true; }));
  const note = el("p", { className: "muted" });
  const save = el("button", {
    type: "button",
    className: "oh-btn primary",
    text: t("save"),
    onClick: async () => {
      if (!String(name.value || "").trim()) {
        note.textContent = t("nameRequired");
        return;
      }
      save.disabled = true;
      try {
        await ctx.api("/api/indicators", {
          id: item ? item.id : newIndicatorId(vocabulary.value),
          name: name.value,
          definition: definition.value,
          vocabulary: vocabulary.value,
          kind: item ? item.kind || "" : "",
          parent_id: item ? item.parent_id || "" : "",
        });
        dirty = false;
        await closeSideDrawer({ force: true });
        showToast(t("indicatorSaved"));
        await ctx.refresh();
      } catch (error) {
        note.textContent = userError(error);
        save.disabled = false;
      }
    },
  });
  const remove = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("remove"),
    hidden: !item,
    onClick: async () => {
      const ok = await confirmDialog({
        message: t("deleteIndicator"),
        danger: true,
        confirmLabel: t("confirmDelete"),
        cancelLabel: t("cancel"),
      });
      if (!ok) return;
      remove.disabled = true;
      try {
        await ctx.api("/api/indicators/delete", { id: item.id });
        dirty = false;
        await closeSideDrawer({ force: true });
        showToast(t("indicatorDeleted"));
        await ctx.refresh();
      } catch (error) {
        note.textContent = userError(error);
        remove.disabled = false;
      }
    },
  });
  const cancel = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("cancel"),
    onClick: () => closeSideDrawer(),
  });
  openSideDrawer({
    title: item ? t("editIndicator") : t("newIndicator"),
    body: [
      el("label", { className: "field" }, [t("name"), name]),
      el("label", { className: "field" }, [t("colVocab"), vocabulary]),
      el("label", { className: "field" }, [t("definition"), definition]),
      note,
    ],
    footer: [remove, cancel, save],
    isDirty: () => dirty,
    closeLabel: t("cancel"),
  });
}

export function renderIndicators(ctx) {
  const { state, locale } = ctx;
  const filters = document.getElementById("indicator-filters");
  filters.replaceChildren();
  [["", t("vocabAll")], ["place", t("vocabPlace")], ["topic", t("vocabTopic")]].forEach(([value, label]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "oh-btn";
    button.textContent = label;
    button.setAttribute("aria-pressed", state.indicatorVocab === value ? "true" : "false");
    button.onclick = () => {
      state.indicatorVocab = value;
      state.indicatorOffset = 0;
      renderIndicators(ctx);
    };
    filters.appendChild(button);
  });
  const query = document.getElementById("indicator-query");
  query.value = state.indicatorQuery;
  query.oninput = () => {
    state.indicatorQuery = query.value;
    state.indicatorOffset = 0;
    renderIndicators(ctx);
  };
  document.getElementById("new-indicator").onclick = () => openIndicator(ctx, null);
  const text = state.indicatorQuery.trim();
  const rows = (state.data.indicators || []).filter((item) => {
    if (state.indicatorVocab && item.vocabulary !== state.indicatorVocab) return false;
    if (text && !(`${item.name} ${item.name_en || ""} ${indicatorLabel(item, locale)} ${item.definition || ""}`.includes(text))) return false;
    return item.status !== "retired";
  });
  const limit = state.indicatorLimit || 25;
  let offset = state.indicatorOffset || 0;
  if (offset >= rows.length) offset = Math.max(0, rows.length - limit);
  if (offset < 0) offset = 0;
  state.indicatorOffset = offset;
  const pageRows = rows.slice(offset, offset + limit);
  const host = document.getElementById("indicators-list");
  host.replaceChildren();
  const table = el("table", { className: "oh-ak-table" });
  table.appendChild(el("thead", {}, [
    el("tr", {}, [
      el("th", { text: t("name") }),
      el("th", { text: t("colVocab") }),
      el("th", { text: t("colHits") }),
      el("th", { text: t("colRefs") }),
      el("th", { text: t("colActions") }),
    ]),
  ]));
  const body = el("tbody");
  pageRows.forEach((item) => {
    const edit = el("button", {
      type: "button",
      className: "oh-btn",
      text: t("edit"),
      onClick: () => openIndicator(ctx, item),
    });
    body.appendChild(el("tr", {}, [
      el("td", { text: indicatorLabel(item, locale) }),
      el("td", { text: vocabLabel(item.vocabulary) }),
      el("td", { text: String(item.hit_count ?? 0) }),
      el("td", { text: String(item.task_count ?? 0) }),
      el("td", {}, [edit]),
    ]));
  });
  table.appendChild(body);
  host.appendChild(table);
  if (!pageRows.length) {
    host.appendChild(el("p", { className: "muted", text: t("noIndicators") }));
  }
  const pager = document.getElementById("indicators-pager");
  if (pager) {
    if (!rows.length) {
      pager.replaceChildren();
      pager.hidden = true;
    } else {
      pager.hidden = false;
      renderPagination(pager, {
        total: rows.length,
        limit,
        offset,
        sizes: [25, 50],
        locale,
        onChange: ({ limit: nextLimit, offset: nextOffset }) => {
          state.indicatorLimit = nextLimit;
          state.indicatorOffset = nextOffset;
          renderIndicators(ctx);
        },
      });
    }
  }
}
