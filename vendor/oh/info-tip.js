/** Info tip. Desktop hover, touch click, Esc closes. */

let itSeq = 0;
const IT_OPEN = new Set();

function itCloseTip(itTip) {
  if (!itTip) return;
  const itPanel = itTip.querySelector(".oh-infotip-panel");
  const itBtn = itTip.querySelector(".oh-infotip-btn");
  if (itPanel) itPanel.hidden = true;
  if (itBtn) itBtn.setAttribute("aria-expanded", "false");
  itTip.classList.remove("is-open", "is-flip-x", "is-flip-y");
  IT_OPEN.delete(itTip);
}

function itCloseAll(itExcept) {
  [...IT_OPEN].forEach((itItem) => {
    if (itItem !== itExcept) itCloseTip(itItem);
  });
}

function itPlaceTip(itTip) {
  const itPanel = itTip.querySelector(".oh-infotip-panel");
  const itBtn = itTip.querySelector(".oh-infotip-btn");
  if (!itPanel || itPanel.hidden || !itBtn) return;
  const itPad = 8;
  const itBtnRect = itBtn.getBoundingClientRect();
  itPanel.style.position = "fixed";
  itPanel.style.right = "auto";
  itPanel.style.bottom = "auto";
  itPanel.style.left = Math.max(itPad, itBtnRect.left) + "px";
  itPanel.style.top = (itBtnRect.bottom + 6) + "px";
  const itRect = itPanel.getBoundingClientRect();
  let itLeft = itRect.left;
  let itTop = itRect.top;
  if (itRect.right > window.innerWidth - itPad) {
    itLeft = Math.max(itPad, window.innerWidth - itPad - itRect.width);
  }
  if (itLeft < itPad) itLeft = itPad;
  if (itRect.bottom > window.innerHeight - itPad) {
    itTop = Math.max(itPad, itBtnRect.top - 6 - itRect.height);
  }
  itPanel.style.left = itLeft + "px";
  itPanel.style.top = itTop + "px";
}

function itOpenTip(itTip) {
  const itPanel = itTip.querySelector(".oh-infotip-panel");
  const itBtn = itTip.querySelector(".oh-infotip-btn");
  if (!itPanel || !itBtn) return;
  itCloseAll(itTip);
  itPanel.hidden = false;
  itBtn.setAttribute("aria-expanded", "true");
  itTip.classList.add("is-open");
  IT_OPEN.add(itTip);
  itPlaceTip(itTip);
}

function itBindGlobal() {
  if (itBindGlobal.done) return;
  itBindGlobal.done = true;
  document.addEventListener("keydown", (itEvent) => {
    if (itEvent.key === "Escape") itCloseAll();
  });
  document.addEventListener("click", (itEvent) => {
    const itTip = itEvent.target && itEvent.target.closest ? itEvent.target.closest(".oh-infotip") : null;
    if (!itTip) itCloseAll();
  });
}

export function mountInfoTip(itHost, itOptions) {
  if (!itHost) return null;
  const itOpts = itOptions || {};
  const itCopy = itOpts.text == null ? "" : String(itOpts.text);
  const itAria = itOpts.label || "说明";
  itSeq += 1;
  const itPanelId = itOpts.id || ("oh-infotip-" + itSeq);
  itHost.classList.add("oh-infotip");
  itHost.innerHTML = "";
  const itTrigger = document.createElement("button");
  itTrigger.type = "button";
  itTrigger.className = "oh-infotip-btn";
  itTrigger.setAttribute("aria-label", itAria);
  itTrigger.setAttribute("aria-describedby", itPanelId);
  itTrigger.setAttribute("aria-expanded", "false");
  itTrigger.textContent = "ⓘ";
  const itBubble = document.createElement("div");
  itBubble.className = "oh-infotip-panel";
  itBubble.id = itPanelId;
  itBubble.setAttribute("role", "tooltip");
  itBubble.hidden = true;
  itBubble.textContent = itCopy;
  itHost.append(itTrigger, itBubble);
  itBindGlobal();

  const itFineHover = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  itTrigger.addEventListener("click", (itEvent) => {
    itEvent.preventDefault();
    itEvent.stopPropagation();
    if (itBubble.hidden) itOpenTip(itHost);
    else itCloseTip(itHost);
  });
  if (itFineHover) {
    itHost.addEventListener("mouseenter", () => itOpenTip(itHost));
    itHost.addEventListener("mouseleave", () => itCloseTip(itHost));
  }
  return {
    setText(itNext) {
      itBubble.textContent = itNext == null ? "" : String(itNext);
    },
    close() {
      itCloseTip(itHost);
    },
  };
}

export function setInfoTipText(itHost, itCopy) {
  const itBubble = itHost && itHost.querySelector(".oh-infotip-panel");
  if (itBubble) itBubble.textContent = itCopy == null ? "" : String(itCopy);
}

if (typeof globalThis !== "undefined") {
  globalThis.OHShared = Object.assign({}, globalThis.OHShared || {}, {
    mountInfoTip: mountInfoTip,
    setInfoTipText: setInfoTipText,
  });
}
