/** Shared pagination bar. Unique pager source for board and admin. */

const PB_COPY = {
  zh: {
    perPage: "每页 ",
    pageSize: "每页条数",
    prev: "上一页",
    next: "下一页",
    page: (pbPage, pbPages) => "第 " + pbPage + "/" + pbPages + " 页",
  },
  en: {
    perPage: "Per page ",
    pageSize: "Rows per page",
    prev: "Previous",
    next: "Next",
    page: (pbPage, pbPages) => "Page " + pbPage + "/" + pbPages,
  },
};

function pbPageTokens(pbPage, pbPages) {
  const pbTotalPages = Math.max(1, pbPages);
  if (pbTotalPages <= 7) return Array.from({ length: pbTotalPages }, (_, pbIndex) => pbIndex + 1);
  const pbTokens = [1];
  const pbStart = Math.max(2, pbPage - 1);
  const pbEnd = Math.min(pbTotalPages - 1, pbPage + 1);
  if (pbStart > 2) pbTokens.push("…");
  for (let pbNum = pbStart; pbNum <= pbEnd; pbNum += 1) pbTokens.push(pbNum);
  if (pbEnd < pbTotalPages - 1) pbTokens.push("…");
  pbTokens.push(pbTotalPages);
  return pbTokens;
}

function pbClearNode(pbRoot) {
  while (pbRoot.firstChild) pbRoot.removeChild(pbRoot.firstChild);
}

export function renderPaginationBar(pbRoot, pbOptions) {
  if (!pbRoot) return;
  const pbOpts = pbOptions || {};
  const pbTotal = Math.max(0, Number(pbOpts.total) || 0);
  const pbLimit = Math.max(1, Number(pbOpts.limit) || 50);
  const pbOffset = Math.max(0, Number(pbOpts.offset) || 0);
  if (pbOpts.leftSlot && pbOpts.leftSlot.parentNode) {
    pbOpts.leftSlot.parentNode.removeChild(pbOpts.leftSlot);
  }
  pbClearNode(pbRoot);
  pbRoot.classList.add("oh-pagination-bar");
  if (!pbTotal) {
    pbRoot.hidden = true;
    return;
  }
  pbRoot.hidden = false;
  const pbCopy = pbOpts.locale === "en" ? PB_COPY.en : PB_COPY.zh;
  const pbPage = Math.floor(pbOffset / pbLimit) + 1;
  const pbPages = Math.max(1, Math.ceil(pbTotal / pbLimit));
  const pbCompact = pbOpts.mode === "compact" || (pbOpts.mode !== "numbered" && window.innerWidth < 600);
  pbRoot.classList.toggle("is-compact", pbCompact);
  pbRoot.classList.toggle("is-numbered", !pbCompact);

  const pbWrap = document.createElement("div");
  pbWrap.className = "oh-pager-inner pager board-pager-inner";

  const pbLeft = document.createElement("div");
  pbLeft.className = "oh-pager-left pager-left";
  if (pbOpts.leftSlot) {
    const pbSlot = document.createElement("div");
    pbSlot.className = "oh-pager-slot";
    if (typeof pbOpts.leftSlot === "string") pbSlot.textContent = pbOpts.leftSlot;
    else pbSlot.appendChild(pbOpts.leftSlot);
    pbLeft.appendChild(pbSlot);
  }

  const pbRight = document.createElement("div");
  pbRight.className = "oh-pager-right pager-right";
  const pbChoices = Array.isArray(pbOpts.sizes) && pbOpts.sizes.length ? pbOpts.sizes : [50, 100, 200];
  const pbSizeLabel = document.createElement("label");
  pbSizeLabel.className = "oh-pager-size pager-size";
  const pbSizeText = document.createElement("span");
  pbSizeText.textContent = pbCopy.perPage;
  const pbSize = document.createElement("select");
  if (pbOpts.pageSizeId) pbSize.id = pbOpts.pageSizeId;
  pbSize.setAttribute("aria-label", pbCopy.pageSize);
  pbChoices.forEach((pbChoice) => {
    const pbOption = document.createElement("option");
    pbOption.value = String(pbChoice);
    pbOption.textContent = String(pbChoice);
    pbOption.selected = Number(pbChoice) === pbLimit;
    pbSize.appendChild(pbOption);
  });
  pbSize.addEventListener("change", () => {
    if (typeof pbOpts.onChange === "function") pbOpts.onChange({ limit: Number(pbSize.value), offset: 0 });
  });
  pbSizeLabel.append(pbSizeText, pbSize);

  const pbPrev = document.createElement("button");
  pbPrev.type = "button";
  pbPrev.className = "oh-btn oh-ak-btn";
  if (pbOpts.prevId) pbPrev.id = pbOpts.prevId;
  pbPrev.disabled = pbOffset <= 0;
  pbPrev.textContent = pbCopy.prev;
  pbPrev.addEventListener("click", () => {
    if (typeof pbOpts.onChange === "function") pbOpts.onChange({ offset: Math.max(0, pbOffset - pbLimit), limit: pbLimit });
  });

  const pbStatus = document.createElement("span");
  pbStatus.className = "oh-pager-status pager-status";
  pbStatus.id = "page-info";
  pbStatus.textContent = pbCopy.page(pbPage, pbPages);

  const pbPagesHost = document.createElement("span");
  pbPagesHost.className = "oh-pager-pages page-nums";
  if (!pbCompact) {
    pbPageTokens(pbPage, pbPages).forEach((pbToken) => {
      if (pbToken === "…") {
        const pbEllipsis = document.createElement("span");
        pbEllipsis.className = "oh-pager-ellipsis page-ellipsis";
        pbEllipsis.setAttribute("aria-hidden", "true");
        pbEllipsis.textContent = "…";
        pbPagesHost.appendChild(pbEllipsis);
        return;
      }
      const pbPageBtn = document.createElement("button");
      pbPageBtn.type = "button";
      pbPageBtn.className = "oh-pager-page page-num" + (pbToken === pbPage ? " on" : "");
      pbPageBtn.dataset.page = String(pbToken);
      pbPageBtn.textContent = String(pbToken);
      if (pbToken === pbPage) pbPageBtn.setAttribute("aria-current", "page");
      pbPageBtn.addEventListener("click", () => {
        if (pbToken === pbPage || typeof pbOpts.onChange !== "function") return;
        pbOpts.onChange({ offset: (pbToken - 1) * pbLimit, limit: pbLimit });
      });
      pbPagesHost.appendChild(pbPageBtn);
    });
  }

  const pbNext = document.createElement("button");
  pbNext.type = "button";
  pbNext.className = "oh-btn oh-ak-btn";
  if (pbOpts.nextId) pbNext.id = pbOpts.nextId;
  pbNext.disabled = pbOffset + pbLimit >= pbTotal;
  pbNext.textContent = pbCopy.next;
  pbNext.addEventListener("click", () => {
    if (typeof pbOpts.onChange === "function") pbOpts.onChange({ offset: pbOffset + pbLimit, limit: pbLimit });
  });

  pbRight.append(pbSizeLabel, pbPrev, pbStatus, pbPagesHost, pbNext);
  pbWrap.append(pbLeft, pbRight);
  pbRoot.appendChild(pbWrap);
}

if (typeof globalThis !== "undefined") {
  globalThis.OHShared = Object.assign({}, globalThis.OHShared || {}, {
    renderPaginationBar: renderPaginationBar,
  });
}
