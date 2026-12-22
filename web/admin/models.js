import { el } from "/vendor/oh-admin-kit/dom.js";
import { userError } from "./api.js";
import { t } from "./i18n.js";

export async function renderModels(ctx) {
  const host = document.getElementById("models-list");
  host.replaceChildren();
  let listed;
  try {
    listed = await ctx.api("/api/platform/providers");
  } catch (error) {
    host.textContent = userError(error);
    return;
  }
  if (!listed.online) {
    host.textContent = listed.detail || t("controlDown");
    return;
  }
  const table = el("table", { className: "oh-ak-table" });
  table.appendChild(el("thead", {}, [
    el("tr", {}, [
      el("th", { text: t("name") }),
      el("th", { text: t("models") }),
      el("th", { text: t("colStatus") }),
    ]),
  ]));
  const body = el("tbody");
  (listed.items || []).forEach((item) => {
    body.appendChild(el("tr", {}, [
      el("td", { text: item.name }),
      el("td", { text: (item.models || []).join("、") || t("noModels") }),
      el("td", {
        text: `${t("defaultModel", { name: item.default_model || t("unset") })} · ${item.has_key ? item.key_tail : t("noKey")}`,
      }),
    ]));
  });
  table.appendChild(body);
  host.appendChild(table);
  if (!(listed.items || []).length) host.appendChild(el("p", { className: "muted", text: t("noProviders") }));
}
