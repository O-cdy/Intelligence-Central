import { clear, el } from "./dom.js";

const PAGER_COPY = {
  zh: {
    perPage: "每页 ",
    pageSize: "每页条数",
    prev: "上一页",
    next: "下一页",
    info: (page, pages, total) => `${page}/${pages} · 共 ${total}`,
  },
  en: {
    perPage: "Per page ",
    pageSize: "Rows per page",
    prev: "Previous",
    next: "Next",
    info: (page, pages, total) => `${page}/${pages} · ${total} total`,
  },
};

export function renderPagination(root, { total = 0, limit = 50, offset = 0, sizes, onChange, locale = "zh" } = {}) {
  clear(root);
  if (!total) {
    root.hidden = true;
    return;
  }
  root.hidden = false;
  const copy = locale === "en" ? PAGER_COPY.en : PAGER_COPY.zh;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.max(1, Math.ceil(total / limit));
  const wrap = el("div", { className: "pager board-pager-inner" });
  const choices = Array.isArray(sizes) && sizes.length ? sizes : [50, 100, 200];

  const left = el("div", { className: "pager-left" });
  const size = el(
    "select",
    {
      "aria-label": copy.pageSize,
      onChange: (e) => onChange({ limit: Number(e.target.value), offset: 0 }),
    },
    choices.map((n) => el("option", { value: String(n), selected: limit === n, text: String(n) }))
  );
  left.append(el("label", {}, [el("span", { text: copy.perPage }), size]));

  const right = el("div", { className: "pager-right" }, [
    el("button", {
      type: "button",
      className: "oh-btn oh-ak-btn",
      disabled: offset <= 0,
      text: copy.prev,
      onClick: () => onChange({ offset: Math.max(0, offset - limit) }),
    }),
    el("span", { id: "page-info", text: copy.info(page, pages, total) }),
    el("button", {
      type: "button",
      className: "oh-btn oh-ak-btn",
      disabled: offset + limit >= total,
      text: copy.next,
      onClick: () => onChange({ offset: offset + limit }),
    }),
  ]);

  wrap.append(left, right);
  root.appendChild(wrap);
}
