import { confirmDialog } from "/vendor/oh-admin-kit/confirm-dialog.js";
import { openSideDrawer, closeSideDrawer } from "/vendor/oh-admin-kit/side-drawer.js";
import { showToast } from "/vendor/oh-admin-kit/toast.js";
import { statusBadge } from "/vendor/oh-admin-kit/status-badge.js";
import { renderRowActions } from "/vendor/oh-admin-kit/table.js";
import { el } from "/vendor/oh-admin-kit/dom.js";
import { userError } from "./api.js";
import { t } from "./i18n.js";

function taskName(task, locale) {
  if (locale === "en" && task && task.id === "daily") return t("dailyPoll");
  return (task && (task.name_en || task.name)) || "";
}

function taskNextText(task, locale) {
  const schedule = (task && task.schedule) || {};
  if (locale !== "en") return (task && task.next_text) || "";
  if (schedule.freq === "daily") return t("everyDay", { time: schedule.time || "" });
  if (schedule.freq === "weekdays") return t("everyWeekday", { time: schedule.time || "" });
  if (schedule.freq === "hourly") return t("hourlyAt", { minute: schedule.minute || "" });
  return (task && task.next_text) || "";
}

function feedLabel(feeds, ids) {
  const selected = (ids || []).map((id) => {
    const feed = (feeds || []).find((item) => item.id === id);
    return feed ? feed.name : "";
  }).filter(Boolean);
  return selected.length ? selected.join("、") : t("feedsHint");
}

async function openGoal(ctx, goal) {
  let dirty = false;
  let providers = [];
  try {
    const listed = await ctx.api("/api/platform/providers");
    providers = listed.items || [];
  } catch (error) {
    providers = [];
  }
  const name = el("input", { id: "goal-name", value: goal ? goal.name : "" });
  const nameEn = el("input", { id: "goal-name-en", value: goal ? goal.name_en || "" : "" });
  const selected = new Set(goal ? goal.feed_ids || [] : []);
  const feedBox = el("div", { className: "oh-ak-check-list" });
  ((ctx.state.data && ctx.state.data.feeds) || []).forEach((feed) => {
    const box = el("input", { type: "checkbox", value: feed.id, checked: selected.has(feed.id) });
    box.addEventListener("change", () => {
      dirty = true;
      if (box.checked) selected.add(feed.id);
      else selected.delete(feed.id);
    });
    feedBox.appendChild(el("label", { className: "check" }, [box, " ", feed.name]));
  });
  const provider = el("select", {}, [
    el("option", { value: "", text: t("unboundProvider") }),
    ...providers.map((item) => el("option", { value: item.id, text: item.name })),
  ]);
  const scoreModel = el("select", {}, [el("option", { value: "", text: t("pickModel") })]);
  const fillModels = () => {
    const current = providers.find((item) => item.id === provider.value);
    scoreModel.replaceChildren(el("option", { value: "", text: t("pickModel") }));
    ((current && current.models) || []).forEach((model) => {
      scoreModel.appendChild(el("option", { value: model, text: model }));
    });
    if (goal && goal.score_model) scoreModel.value = goal.score_model;
  };
  provider.onchange = () => {
    dirty = true;
    fillModels();
  };
  fillModels();
  if (!providers.length && goal && goal.score_model) {
    scoreModel.replaceChildren(el("option", { value: goal.score_model, text: goal.score_model }));
    scoreModel.value = goal.score_model;
  }
  const scorePrompt = el("textarea");
  scorePrompt.value = goal ? goal.score_prompt || "" : ((ctx.state.data.factory_prompts || {}).score || "");
  const terms = el("input", { value: goal ? (goal.qualify_terms || []).join(" ") : "" });
  [name, nameEn, scoreModel, scorePrompt, terms].forEach((node) => node.addEventListener("input", () => { dirty = true; }));
  const note = el("p", { className: "muted", text: t("goalHint") });
  const save = el("button", {
    type: "button",
    className: "oh-btn primary",
    text: t("save"),
    onClick: async () => {
      if (!String(name.value || "").trim() && !String(nameEn.value || "").trim()) {
        note.textContent = t("nameRequired");
        return;
      }
      const feedIds = [...selected];
      const payload = {
        id: goal ? goal.id : "",
        name: name.value,
        name_en: nameEn.value,
        enabled: goal ? goal.enabled : true,
        feed_ids: feedIds,
        provider_id: provider.value,
        score_model: scoreModel.value,
        translate_model: scoreModel.value,
        brief_model: scoreModel.value,
        score_prompt: scorePrompt.value,
        qualify_terms: terms.value.split(/\s+/).filter(Boolean),
        read_with_model: true,
      };
      if (!feedIds.length) {
        const ok = await confirmDialog({
          message: t("confirmAllFeeds"),
          confirmLabel: t("confirm"),
          cancelLabel: t("cancel"),
        });
        if (!ok) return;
        payload.confirm_all_feeds = true;
      }
      save.disabled = true;
      try {
        await ctx.api(goal ? "/api/goals/update" : "/api/goals", payload);
        dirty = false;
        await closeSideDrawer({ force: true });
        showToast(t("goalSaved"));
        await ctx.refresh();
      } catch (error) {
        note.textContent = userError(error);
        save.disabled = false;
      }
    },
  });
  const remove = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("remove"),
    hidden: !goal,
    onClick: async () => {
      const ok = await confirmDialog({
        message: t("deleteGoal"),
        danger: true,
        confirmLabel: t("confirmDelete"),
        cancelLabel: t("cancel"),
      });
      if (!ok) return;
      remove.disabled = true;
      try {
        await ctx.api("/api/goals/delete", { id: goal.id });
        dirty = false;
        await closeSideDrawer({ force: true });
        showToast(t("goalDeleted"));
        await ctx.refresh();
      } catch (error) {
        note.textContent = userError(error);
        remove.disabled = false;
      }
    },
  });
  const cancel = el("button", {
    type: "button",
    className: "oh-btn",
    text: t("cancel"),
    onClick: () => closeSideDrawer(),
  });
  openSideDrawer({
    title: goal ? t("editGoal") : t("newGoal"),
    body: [
      el("label", { className: "field" }, [t("name"), name]),
      el("label", { className: "field" }, [t("nameEn"), nameEn]),
      el("div", { className: "field" }, [t("feedsField"), feedBox, el("p", { className: "muted", text: t("feedsHint") })]),
      el("label", { className: "field" }, [t("provider"), provider]),
      el("label", { className: "field" }, [t("model"), scoreModel]),
      el("label", { className: "field" }, [t("prompt"), scorePrompt]),
      el("label", { className: "field" }, [t("terms"), terms]),
      note,
      el("p", { className: "muted", text: t("fallbackHint") }),
    ],
    footer: [remove, cancel, save],
    isDirty: () => dirty,
    closeLabel: t("cancel"),
  });
}

export function renderTasks(ctx) {
  const data = ctx.state.data || {};
  const locale = ctx.locale;
  const taskHost = document.getElementById("tasks-list");
  taskHost.replaceChildren();
  (data.tasks || []).forEach((task) => {
    const row = document.createElement("p");
    row.append(
      document.createTextNode(`${taskName(task, locale)} · ${taskNextText(task, locale)} · `),
      statusBadge(task.enabled ? "ok" : "deferred", { locale })
    );
    if (!task.enabled) {
      const hint = document.createElement("span");
      hint.className = "muted";
      hint.textContent = " · " + t("deferredHint");
      row.appendChild(hint);
    }
    taskHost.appendChild(row);
  });
  const launch = document.getElementById("launch-at-login");
  const unsupported = document.getElementById("launch-unsupported");
  launch.checked = !!data.launch_at_login;
  unsupported.hidden = !!data.login_launch_supported;
  launch.disabled = !data.login_launch_supported;
  launch.onchange = async () => {
    launch.disabled = true;
    try {
      await ctx.api("/api/launch", { enabled: launch.checked });
      showToast(t("launchSaved"));
    } catch (error) {
      showToast(userError(error));
    } finally {
      launch.disabled = !data.login_launch_supported;
    }
  };
  document.getElementById("new-goal").onclick = () => openGoal(ctx, null);
  const goals = document.getElementById("goals-list");
  goals.replaceChildren();
  const table = document.createElement("table");
  table.className = "oh-ak-table";
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  [t("name"), t("model"), t("feedsField"), t("colStatus"), t("colActions")].forEach((label) => {
    const th = document.createElement("th");
    th.textContent = label;
    headRow.appendChild(th);
  });
  head.appendChild(headRow);
  table.appendChild(head);
  const body = document.createElement("tbody");
  (data.goals || []).forEach((goal) => {
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = locale === "en" ? (goal.name_en || goal.name) : (goal.name || goal.name_en);
    const model = document.createElement("td");
    model.textContent = goal.score_model || t("unbound");
    if (!goal.score_model) model.title = t("unboundHint");
    const feeds = document.createElement("td");
    feeds.textContent = feedLabel(data.feeds, goal.feed_ids);
    const status = document.createElement("td");
    status.appendChild(statusBadge(goal.enabled ? "ok" : "deferred", { locale }));
    if (!goal.enabled) status.title = t("deferredHint");
    const action = document.createElement("td");
    action.appendChild(renderRowActions({
      editLabel: t("edit"),
      moreLabel: t("more"),
      deleteLabel: t("remove"),
      onEdit: () => openGoal(ctx, goal),
      onDelete: async () => {
        const ok = await confirmDialog({
          message: t("deleteGoal"),
          danger: true,
          confirmLabel: t("confirmDelete"),
          cancelLabel: t("cancel"),
        });
        if (!ok) return;
        try {
          await ctx.api("/api/goals/delete", { id: goal.id });
          showToast(t("goalDeleted"));
          await ctx.refresh();
        } catch (error) {
          showToast(userError(error));
        }
      },
    }));
    tr.append(name, model, feeds, status, action);
    body.appendChild(tr);
  });
  table.appendChild(body);
  goals.append(table);
}
