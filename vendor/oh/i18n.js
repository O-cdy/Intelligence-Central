/** Platform chrome copy. Products keep their own business strings. */

export const OH_I18N = {
  zh: {
    loading: "加载中",
    retry: "重试",
    empty: "暂无数据",
    about: "关于",
    theme: "主题",
    language: "语言",
    admin: "管理后台",
    save: "保存",
    cancel: "取消",
    error: "出了问题",
    board: "看板",
    more: "更多",
    refresh: "刷新最新数据",
    exportView: "外发视图",
    account: "账户",
    project: "项目",
    system: "跟随系统",
    light: "浅色",
    dark: "深色",
    accountPending: "账号体系暂未接入",
    accountPendingLong: "账号体系暂未接入。",
    prefsSaved: "主题与界面语言会保存到本机。",
    openedAs: "打开方式：",
    standalone: "独立页",
    shell: "底座内容区",
    exportOpen: "外发视图",
    changelog: "更新日志",
    changelogEmpty: "还没有更新记录",
    updatedPrefix: "更新",
    updatedEmpty: "更新 —",
  },
  en: {
    loading: "Loading",
    retry: "Retry",
    empty: "No data",
    about: "About",
    theme: "Theme",
    language: "Language",
    admin: "Admin",
    save: "Save",
    cancel: "Cancel",
    error: "Something went wrong",
    board: "Board",
    more: "More",
    refresh: "Reload latest data",
    exportView: "Export view",
    account: "Account",
    project: "Project",
    system: "System",
    light: "Light",
    dark: "Dark",
    accountPending: "Account system not connected yet",
    accountPendingLong: "Account system is not connected yet.",
    prefsSaved: "Theme and language are saved on this device.",
    openedAs: "Opened as: ",
    standalone: "standalone page",
    shell: "product content area",
    exportOpen: "export view",
    changelog: "Changelog",
    changelogEmpty: "No changelog entries yet",
    updatedPrefix: "Updated",
    updatedEmpty: "Updated —",
  },
};

export function ohReadLocale() {
  try {
    const stored = localStorage.getItem("platform-locale") || localStorage.getItem("news-board-ui-lang");
    return stored === "en" ? "en" : "zh";
  } catch {
    return "zh";
  }
}

export function ohT(key, locale) {
  const lang = locale === "en" || locale === "zh" ? locale : ohReadLocale();
  const table = OH_I18N[lang] || OH_I18N.zh;
  return table[key] || OH_I18N.zh[key] || key;
}
