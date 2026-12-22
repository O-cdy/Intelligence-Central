/** Generic query-string helpers. No board-specific sort mapping. */

export function readQuery(search = location.search) {
  const raw = String(search || "");
  return new URLSearchParams(raw.startsWith("?") ? raw.slice(1) : raw);
}

export function pick(search, keys) {
  const sp = readQuery(search);
  const out = {};
  for (const k of keys || []) {
    const v = sp.get(k);
    out[k] = v == null ? "" : v;
  }
  return out;
}

export function writeQuery(whitelist, values = {}, { replace = true, keep = [] } = {}) {
  const sp = new URLSearchParams(location.search);
  const allow = new Set(whitelist || []);
  for (const k of allow) {
    if (keep.includes(k)) continue;
    sp.delete(k);
  }
  for (const k of allow) {
    if (keep.includes(k)) continue;
    const v = values[k];
    if (v == null || v === "" || v === false) continue;
    sp.set(k, String(v));
  }
  const qs = sp.toString();
  const url = qs ? `${location.pathname}?${qs}` : location.pathname;
  if (replace) history.replaceState(null, "", url);
  else history.pushState(null, "", url);
  return url;
}
