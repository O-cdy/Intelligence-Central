export function showToast(message, { bad = false, ms = 1800 } = {}) {
  let toast = document.getElementById("oh-admin-toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "oh-admin-toast";
    toast.className = "oh-admin-toast";
    document.body.appendChild(toast);
  }
  toast.hidden = !message;
  toast.classList.toggle("is-bad", Boolean(bad));
  toast.textContent = message || "";
  clearTimeout(toast._timer);
  if (message) {
    toast._timer = setTimeout(() => {
      toast.hidden = true;
    }, ms);
  }
}
