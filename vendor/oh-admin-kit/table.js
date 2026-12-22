import { el } from "./dom.js";

const TABLE_COPY = {
  zh: { selectAll: "全选", selectRow: (n) => "选择第 " + n + " 行", selected: (n) => "已选 " + n + " 项" },
  en: { selectAll: "Select all", selectRow: (n) => "Select row " + n, selected: (n) => n + " selected" },
};

function tablePack(locale) {
  return locale === "en" ? TABLE_COPY.en : TABLE_COPY.zh;
}

export function bindTableSelection(table, { onChange, locale = "zh" } = {}) {
  if (!table) return { selected: () => [], sync: () => {} };
  const copy = tablePack(locale);
  const head = table.querySelector("thead input[type=checkbox]");
  const rows = () => [...table.querySelectorAll("tbody input[type=checkbox]")];
  const selected = () => rows().filter((node) => node.checked).map((node) => node.value || node.dataset.id || "");
  const sync = () => {
    const boxes = rows();
    const count = boxes.filter((node) => node.checked).length;
    if (head) {
      head.checked = boxes.length > 0 && count === boxes.length;
      head.indeterminate = count > 0 && count < boxes.length;
      if (!head.getAttribute("aria-label")) head.setAttribute("aria-label", copy.selectAll);
    }
    boxes.forEach((node, index) => {
      if (!node.getAttribute("aria-label")) node.setAttribute("aria-label", copy.selectRow(index + 1));
    });
    if (typeof onChange === "function") onChange(selected());
  };
  if (head) {
    head.addEventListener("change", () => {
      rows().forEach((node) => {
        node.checked = head.checked;
      });
      sync();
    });
  }
  table.addEventListener("change", (event) => {
    if (event.target && event.target.matches("tbody input[type=checkbox]")) sync();
  });
  sync();
  return { selected, sync };
}

export function syncBatchBar(bar, buttons, count, locale = "zh") {
  const copy = tablePack(locale);
  const n = Number(count) || 0;
  if (bar) {
    bar.hidden = n <= 0;
    bar.textContent = n > 0 ? copy.selected(n) : "";
  }
  [].concat(buttons || []).forEach((button) => {
    if (button) button.disabled = n <= 0;
  });
}

export function renderRowActions({ editLabel = "编辑", moreLabel = "更多", deleteLabel = "删除", onEdit, onDelete, items = [] } = {}) {
  const wrap = el("div", { className: "oh-ak-row-actions" });
  if (typeof onEdit === "function") {
    wrap.appendChild(el("button", { type: "button", className: "oh-btn oh-ak-btn", text: editLabel, onClick: onEdit }));
  }
  const menu = el("div", { className: "oh-ak-menu" });
  const panel = el("div", { className: "oh-ak-menu-panel", hidden: true });
  items.forEach((item) => {
    panel.appendChild(el("button", {
      type: "button",
      className: "oh-btn oh-ak-btn",
      text: item.label,
      onClick: item.onClick,
    }));
  });
  if (typeof onDelete === "function") {
    panel.appendChild(el("button", {
      type: "button",
      className: "oh-btn oh-ak-btn danger",
      text: deleteLabel,
      onClick: onDelete,
    }));
  }
  const more = el("button", {
    type: "button",
    className: "oh-btn oh-ak-btn",
    text: moreLabel,
    "aria-haspopup": "menu",
    onClick: (event) => {
      event.stopPropagation();
      panel.hidden = !panel.hidden;
    },
  });
  menu.append(more, panel);
  wrap.appendChild(menu);
  return wrap;
}
