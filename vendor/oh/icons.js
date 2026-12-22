/** Linear SVG icon dictionary — stroke-width 1.7, viewBox 0 0 24 24. */

const ICON_STROKE = "1.7";

function svgIcon(paths, attrs = "") {
  return `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${ICON_STROKE}" stroke-linecap="round" stroke-linejoin="round" ${attrs}>${paths}</svg>`;
}

const ABOUT_ICON = svgIcon(
  '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 8h.01"/>'
);

const ADMIN_ICON = svgIcon(
  '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/><path d="M8 13h3M8 16h8"/>'
);

export const ICONS = {
  theme: svgIcon('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  themeLight: svgIcon('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  themeDark: svgIcon('<path d="M21 14.5A8.5 8.5 0 0 1 9.5 3 7 7 0 1 0 21 14.5z"/>'),
  themeSystem: svgIcon('<rect x="3" y="4" width="18" height="14" rx="2"/><path d="M8 21h8M12 18v3"/>'),
  locale: svgIcon('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.8 3.8 5.9 3.8 9s-1.3 6.2-3.8 9c-2.5-2.8-3.8-5.9-3.8-9S9.5 5.8 12 3z"/>'),
  about: ABOUT_ICON,
  settings: ABOUT_ICON,
  admin: ADMIN_ICON,
  user: svgIcon('<circle cx="12" cy="8" r="3.5"/><path d="M5 20c1.5-3.5 4-5 7-5s5.5 1.5 7 5"/>'),
  refresh: svgIcon('<path d="M21 12a9 9 0 1 1-2.6-6.2"/><path d="M21 3v6h-6"/>'),
  export: svgIcon('<path d="M14 3h7v7"/><path d="M10 14 21 3"/><path d="M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/>'),
  densityCompact: svgIcon('<path d="M4 7h16M4 12h16M4 17h16"/>'),
  densityComfort: svgIcon('<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>'),
  sortAsc: svgIcon('<path d="M8 14l4-4 4 4"/>'),
  sortDesc: svgIcon('<path d="M8 10l4 4 4-4"/>'),
  sortNeutral: svgIcon('<path d="M8 9l4-4 4 4M8 15l4 4 4-4"/>'),
  search: svgIcon('<circle cx="11" cy="11" r="6.5"/><path d="M16.5 16.5 21 21"/>'),
  bell: svgIcon('<path d="M6 9a6 6 0 0 1 12 0c0 7 3 7 3 7H3s3 0 3-7"/><path d="M10 19a2 2 0 0 0 4 0"/>'),
  board: svgIcon('<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>'),
  more: svgIcon('<circle cx="5" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.5" fill="currentColor" stroke="none"/>'),
  copy: svgIcon('<rect x="8" y="8" width="12" height="12" rx="1"/><path d="M4 16V4h12"/>'),
  close: svgIcon('<path d="M6 6l12 12M18 6 6 18"/>'),
  chevronDown: svgIcon('<path d="M6 9l6 6 6-6"/>'),
  back: svgIcon('<path d="M15 6l-6 6 6 6"/>'),
  changelog: svgIcon('<path d="M8 6h11M8 12h11M8 18h11"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>'),
  news: svgIcon('<path d="M7 3h8l4 4v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M15 3v4h4"/><path d="M8 12h8M8 16h5"/>'),
  "shop-intel": svgIcon('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/><path d="M16.5 4.5 19 3l-.5 3"/><path d="M7.5 4.5 5 3l.5 3"/>'),
};

export function iconHtml(name) {
  return ICONS[name] || ICONS.more;
}
