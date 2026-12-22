export function renderPagination(root, opts = {}) {
  const render = globalThis.OHShared && globalThis.OHShared.renderPaginationBar;
  if (typeof render !== "function") {
    throw new Error("OHShared.renderPaginationBar is required");
  }
  const next = Object.assign({}, opts);
  if (!Array.isArray(next.sizes) || !next.sizes.length) next.sizes = [50, 100, 200];
  return render(root, next);
}
