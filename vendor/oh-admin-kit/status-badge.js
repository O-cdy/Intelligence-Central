import { el } from "./dom.js";

const LABELS = {
  zh: {
    ok: "成功",
    success: "成功",
    succeeded: "成功",
    done: "成功",
    failed: "失败",
    fail: "失败",
    error: "失败",
    running: "进行中",
    pending: "进行中",
    queued: "进行中",
    cancelled: "已取消",
    canceled: "已取消",
    deferred: "延后",
    delayed: "延后",
    skipped: "延后",
    partial: "部分成功",
    interrupted: "已中断",
  },
  en: {
    ok: "Success",
    success: "Success",
    succeeded: "Success",
    done: "Success",
    failed: "Failed",
    fail: "Failed",
    error: "Failed",
    running: "Running",
    pending: "Running",
    queued: "Running",
    cancelled: "Cancelled",
    canceled: "Cancelled",
    deferred: "Deferred",
    delayed: "Deferred",
    skipped: "Deferred",
    partial: "Partial",
    interrupted: "Interrupted",
  },
};

const TONE = {
  ok: "ok",
  success: "ok",
  succeeded: "ok",
  done: "ok",
  failed: "bad",
  fail: "bad",
  error: "bad",
  running: "run",
  pending: "run",
  queued: "run",
  cancelled: "muted",
  canceled: "muted",
  deferred: "warn",
  delayed: "warn",
  skipped: "warn",
  partial: "warn",
  interrupted: "muted",
};

function statusPack(locale) {
  return locale === "en" ? LABELS.en : LABELS.zh;
}

export function statusLabel(status, locale = "zh") {
  const key = String(status || "").trim();
  if (!key) return "";
  const labels = statusPack(locale);
  return labels[key] || labels[key.toLowerCase()] || key;
}

export function statusBadge(status, { label, locale = "zh" } = {}) {
  const key = String(status || "").trim().toLowerCase();
  const text = label || statusLabel(status, locale);
  const tone = TONE[key] || "muted";
  return el("span", {
    className: "oh-ak-badge is-" + tone,
    text,
    dataset: { status: String(status || "") },
  });
}
