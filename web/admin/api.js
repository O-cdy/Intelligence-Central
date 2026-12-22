import { formatUserError } from "/vendor/oh-admin-kit/format-error.js";
import { adminLocale, t } from "./i18n.js";

export async function api(path, payload) {
  const opts = payload === undefined
    ? { method: "GET" }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
  const response = await fetch(path, opts);
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.ok === false) {
    const error = new Error(data.error || data.detail || `HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

export function explainFeedError(raw) {
  const text = String(raw || "");
  if (!text) return "";
  if (text.includes("getaddrinfo failed") || text.includes("Errno 11001")) return t("dnsFail");
  if (text.includes("HTTP 403") || text.includes("403")) return t("forbidden");
  if (text.includes("HTTP 404") || text.includes("404")) return t("missing");
  if (text.toLowerCase().includes("timed out") || text.includes("超时")) return t("timeout");
  if (text.includes("HTTP 401")) return t("authNeeded");
  return t("fetchFailed");
}

export function userError(error) {
  return formatUserError(error, { locale: adminLocale() });
}
