/** AbortController channels, timeout fetch, optional Bearer. */

const controllers = new Map();

function errorMessage(data, statusText, status) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  return statusText || `HTTP ${status}`;
}

function withAuth(opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (opts.body && !headers["Content-Type"] && !(opts.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (opts.token) headers.Authorization = "Bearer " + opts.token;
  return headers;
}

export async function apiFetch(key, path, opts = {}) {
  const prev = controllers.get(key);
  if (prev) prev.abort();
  const ac = new AbortController();
  controllers.set(key, ac);
  const headers = withAuth(opts);
  try {
    const r = await fetch(path, { ...opts, headers, signal: ac.signal });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      const err = new Error(errorMessage(data, r.statusText, r.status));
      err.status = r.status;
      throw err;
    }
    return data;
  } finally {
    if (controllers.get(key) === ac) controllers.delete(key);
  }
}

export function abortAll() {
  for (const ac of controllers.values()) ac.abort();
  controllers.clear();
}

export async function fetchJsonTimeout(path, ms = 8000, opts = {}) {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), ms);
  const headers = withAuth(opts);
  try {
    const r = await fetch(path, { ...opts, headers, signal: ac.signal });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      const err = new Error(errorMessage(data, r.statusText, r.status));
      err.status = r.status;
      throw err;
    }
    return data;
  } catch (e) {
    if (e && e.name === "AbortError") {
      const err = new Error("timeout");
      err.name = "TimeoutError";
      throw err;
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}
