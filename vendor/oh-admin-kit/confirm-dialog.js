import { el } from "./dom.js";

export function confirmDialog({
  title = "",
  message = "",
  confirmLabel = "确定",
  cancelLabel = "取消",
  danger = false,
} = {}) {
  return new Promise((resolve) => {
    const overlay = el("div", { className: "oh-confirm-overlay" });
    const panel = el("div", {
      className: "oh-confirm-panel",
      role: "alertdialog",
      "aria-modal": "true",
      "aria-label": title || message || "确认",
    });
    if (danger) panel.classList.add("is-danger");
    const finish = (ok) => {
      document.removeEventListener("keydown", onKey);
      overlay.remove();
      resolve(ok);
    };
    const onKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        finish(false);
      }
    };
    panel.append(
      ...[
        title ? el("strong", { text: title }) : null,
        el("p", { text: message }),
        el("div", { className: "actions" }, [
          el("button", { type: "button", className: "oh-btn", text: cancelLabel, onClick: () => finish(false) }),
          el("button", {
            type: "button",
            className: danger ? "oh-btn danger" : "oh-btn primary",
            text: confirmLabel,
            onClick: () => finish(true),
          }),
        ]),
      ].filter(Boolean)
    );
    overlay.appendChild(panel);
    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) finish(false);
    });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(overlay);
    const first = panel.querySelector("button");
    if (first) first.focus();
  });
}
