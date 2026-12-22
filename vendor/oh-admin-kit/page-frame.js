import { el } from "./dom.js";

/**
 * Business-agnostic page frame.
 * Default is no scrolling. contentScroll=inner declares one inner scroller via scrollRoot;
 * it does not make .oh-page-content scroll.
 */
export function bindScrollRoot(node) {
  if (!node) return node;
  node.classList.add("oh-page-scroll");
  return node;
}

export function createPageFrame({ toolbar = [], contentScroll = "none", scrollRoot = null } = {}) {
  const mode = contentScroll === "inner" ? "inner" : "none";
  const frame = el("div", { className: "oh-page-frame" });
  frame.dataset.contentScroll = mode;
  const bar = el("div", { className: "oh-page-toolbar" });
  const content = el("div", { className: "oh-page-content" });
  for (const node of [].concat(toolbar).filter(Boolean)) bar.appendChild(node);
  frame.append(bar, content);

  function setScrollRoot(node) {
    if (mode !== "inner") return node;
    return bindScrollRoot(node);
  }

  if (scrollRoot) setScrollRoot(scrollRoot);
  return { frame, toolbar: bar, content, setScrollRoot };
}
