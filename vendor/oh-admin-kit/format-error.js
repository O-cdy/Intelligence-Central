const STATUS_TEXT = {
  zh: {
    400: "提交内容不完整或格式不对。",
    401: "没有权限，请重新确认本机凭证。",
    403: "当前操作被拒绝。",
    404: "没有找到对应记录。",
    409: "当前状态不允许这次修改。",
    500: "服务暂时失败，请稍后重试。",
    network: "连不上本机服务。",
    generic: "操作失败，请稍后重试。",
  },
  en: {
    400: "The submitted content is incomplete or invalid.",
    401: "Not authorized. Check the local credential.",
    403: "This action was refused.",
    404: "The record was not found.",
    409: "The current state does not allow this change.",
    500: "The service failed. Try again later.",
    network: "Cannot reach the local service.",
    generic: "The action failed. Try again later.",
  },
};

function errorPack(locale) {
  return locale === "en" ? STATUS_TEXT.en : STATUS_TEXT.zh;
}

function looksInternal(text) {
  return /urlopen error|Traceback|sqlite3\.|channel_id|File \"|WinError|ECONNREFUSED/i.test(text);
}

export function formatUserError(error, { locale = "zh" } = {}) {
  const copy = errorPack(locale);
  const status = Number(error && error.status);
  const raw = String((error && (error.message || error.detail)) || error || "").trim();
  if (status && copy[status]) return copy[status];
  if (/Failed to fetch|NetworkError|Load failed|not listening/i.test(raw)) return copy.network;
  if (!raw || looksInternal(raw)) return copy.generic;
  return raw;
}
