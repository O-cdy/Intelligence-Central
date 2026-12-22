import { el } from "./dom.js";
import { confirmDialog } from "./confirm-dialog.js";

let active = null;

function focusables(panel) {
  return [...panel.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(
    (node) => !node.disabled && node.offsetParent !== null
  );
}

function teardown() {
  if (!active) return;
  const { overlay, onKey, prevFocus } = active;
  document.removeEventListener("keydown", onKey);
  overlay.remove();
  active = null;
  if (prevFocus && prevFocus.focus) {
    try {
      prevFocus.focus();
    } catch {
      /* ignore */
    }
  }
}

export async function closeSideDrawer({ force = false } = {}) {
  if (!active) return true;
  if (!force && typeof active.isDirty === "function" && active.isDirty()) {
    const ok = await confirmDialog({
      title: active.leaveTitle || "未保存的修改",
      message: active.leaveMessage || "有未保存的修改，确定离开？",
      confirmLabel: "离开",
      cancelLabel: "继续编辑",
      danger: true,
    });
    if (!ok) return false;
  }
  const onClose = active.onClose;
  teardown();
  if (onClose) onClose();
  return true;
}

export function openSideDrawer({
  title = "",
  body = [],
  footer = null,
  onClose,
  closeLabel = "关闭",
  isDirty,
  leaveTitle,
  leaveMessage,
} = {}) {
  if (active) teardown();
  const prevFocus = document.activeElement;
  const overlay = el("div", { className: "oh-ak-drawer-overlay" });
  const panel = el("aside", {
    className: "oh-ak-drawer",
    role: "dialog",
    "aria-modal": "true",
    "aria-label": title || "侧栏",
  });
  const requestClose = () => {
    closeSideDrawer();
  };
  const closeBtn = el("button", {
    type: "button",
    className: "oh-ak-btn oh-btn",
    text: closeLabel,
    onClick: requestClose,
  });
  const bodyWrap = el("div", { className: "oh-ak-drawer-body" }, [].concat(body).filter(Boolean));
  const footNodes = [].concat(footer || []).filter(Boolean);
  panel.append(
    el("div", { className: "oh-ak-drawer-head" }, [el("strong", { text: title }), closeBtn]),
    bodyWrap
  );
  if (footNodes.length) {
    panel.append(el("div", { className: "oh-ak-drawer-foot" }, footNodes));
  }
  overlay.appendChild(panel);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) requestClose();
  });
  const onKey = (e) => {
    if (e.key === "Escape") {
      requestClose();
      return;
    }
    if (e.key !== "Tab") return;
    const nodes = focusables(panel);
    if (!nodes.length) {
      e.preventDefault();
      return;
    }
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };
  document.addEventListener("keydown", onKey);
  document.body.appendChild(overlay);
  active = { overlay, onKey, prevFocus, onClose, isDirty, leaveTitle, leaveMessage };
  const firstField = bodyWrap.querySelector("input, select, textarea, button");
  (firstField || closeBtn).focus();
  return { close: closeSideDrawer, panel };
}

export function bindDrawerValidation(panel, rules = []) {
  const note = panel.querySelector("[data-drawer-error]") || el("p", { className: "muted", dataset: { drawerError: "1" } });
  if (!note.parentNode) panel.querySelector(".oh-ak-drawer-body")?.appendChild(note);
  const check = () => {
    for (const rule of rules) {
      const field = typeof rule.field === "string" ? panel.querySelector(rule.field) : rule.field;
      const value = field ? String(field.value || "").trim() : "";
      if (rule.required && !value) {
        note.textContent = rule.message || "请填写必填项";
        return false;
      }
      if (rule.pattern && value && !rule.pattern.test(value)) {
        note.textContent = rule.message || "格式不正确";
        return false;
      }
    }
    note.textContent = "";
    return true;
  };
  rules.forEach((rule) => {
    const field = typeof rule.field === "string" ? panel.querySelector(rule.field) : rule.field;
    if (field) field.addEventListener("input", check);
  });
  return check;
}
