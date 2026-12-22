/** Delta formatter. Zero-build ESM. No 新增/持平 and no +0.0 / -0.0. */

function dbAsNumber(dbValue) {
  const dbNum = Number(dbValue);
  return Number.isFinite(dbNum) ? dbNum : 0;
}

function dbToneFor(dbDelta, dbPolarity) {
  if (Math.abs(dbDelta) < 0.1) return "flat";
  if (dbDelta > 0) return dbPolarity === "good-down" ? "down-alert" : "up";
  if (dbPolarity === "neutral-down") return "down-muted";
  if (dbPolarity === "good-down") return "up";
  return "down-alert";
}

function dbFormatMagnitude(dbDelta, dbFormat) {
  const dbAbs = Math.abs(dbDelta);
  if (dbFormat === "count") return String(Math.round(dbAbs));
  return dbAbs.toFixed(1);
}

function dbSuffixFor(dbFormat) {
  if (dbFormat === "pp") return "pp";
  if (dbFormat === "percent") return "%";
  return "";
}

export function formatDeltaBadge(dbInput) {
  const dbOpts = dbInput || {};
  const dbFormat = dbOpts.format === "percent" || dbOpts.format === "count" ? dbOpts.format : "pp";
  const dbPolarity = dbOpts.polarity === "good-up" || dbOpts.polarity === "good-down" ? dbOpts.polarity : "neutral-down";
  const dbHasPrior = dbOpts.hasPrior !== false && dbOpts.previous != null && dbOpts.previous !== "";
  const dbDenom = dbOpts.denom == null ? null : dbAsNumber(dbOpts.denom);
  const dbPrevDenom = dbOpts.prevDenom == null ? null : dbAsNumber(dbOpts.prevDenom);
  const dbCurrent = dbAsNumber(dbOpts.current);
  const dbPrevious = dbAsNumber(dbOpts.previous);
  let dbReason = "";
  if (!dbHasPrior) dbReason = "no-prior";
  else if ((dbDenom != null && dbDenom < 10) || (dbPrevDenom != null && dbPrevDenom < 10)) dbReason = "small-denom";

  let dbDelta = 0;
  if (!dbReason) {
    if (dbFormat === "pp") dbDelta = dbCurrent - dbPrevious;
    else if (dbFormat === "percent") dbDelta = dbPrevious === 0 ? 0 : ((dbCurrent - dbPrevious) / Math.abs(dbPrevious)) * 100;
    else dbDelta = dbCurrent - dbPrevious;
    if (dbFormat === "percent" && dbPrevious === 0) dbReason = "no-prior";
    else if (Math.abs(dbDelta) < 0.1) dbReason = "flat";
  }

  const dbDetail = dbOpts.detail || dbOpts.title || "";
  if (dbReason) {
    return { text: "—", tone: "flat", title: dbDetail, reason: dbReason, delta: 0 };
  }
  const dbSign = dbDelta > 0 ? "+" : "-";
  const dbText = dbSign + dbFormatMagnitude(dbDelta, dbFormat) + dbSuffixFor(dbFormat);
  return { text: dbText, tone: dbToneFor(dbDelta, dbPolarity), title: dbDetail, reason: "", delta: dbDelta };
}

export function renderDeltaBadge(dbHost, dbInput) {
  if (!dbHost) return formatDeltaBadge(dbInput);
  const dbSpec = formatDeltaBadge(dbInput);
  dbHost.className = "oh-delta-badge is-" + dbSpec.tone;
  dbHost.textContent = dbSpec.text;
  if (dbSpec.title) dbHost.title = dbSpec.title;
  else dbHost.removeAttribute("title");
  return dbSpec;
}

if (typeof globalThis !== "undefined") {
  globalThis.OHShared = Object.assign({}, globalThis.OHShared || {}, {
    formatDeltaBadge: formatDeltaBadge,
    renderDeltaBadge: renderDeltaBadge,
  });
}
