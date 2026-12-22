import { clear, el } from "./dom.js";

export function renderStateBanner(root, { status, message, onRetry, retryLabel } = {}) {
  clear(root);
  if (!status || status === "ready") {
    root.hidden = true;
    return;
  }
  root.hidden = false;
  const cls = status === "error" ? "state-banner error" : status === "empty" ? "state-banner empty" : "state-banner loading";
  const row = el("div", { className: cls }, [
    el("span", { text: message || (status === "loading" ? "加载中…" : status === "empty" ? "暂无数据" : "加载失败") }),
  ]);
  if (status === "error" && onRetry) {
    row.appendChild(el("button", { type: "button", className: "btn wide", onClick: onRetry, text: retryLabel || "重试" }));
  }
  root.appendChild(row);
}
