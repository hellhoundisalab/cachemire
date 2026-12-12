"use strict";
// cache panel — client. No build step, no dependencies. Grown from the approved mockup
// (panel/mockup): the same tree, motion and detail pane, fed by /api/* and /api/events.

const ICONS = {
  upgrade: '<path d="M16 18v2H8v-2h8zM11 7.99V16h2V7.99h3L12 4 8 7.99h3z"/>',
  mop: '<path d="M16 11h-1V3c0-1.1-.9-2-2-2h-2c-1.1 0-2 .9-2 2v8H8c-2.76 0-5 2.24-5 5v7h18v-7c0-2.76-2.24-5-5-5zm3 10h-2v-3c0-.55-.45-1-1-1s-1 .45-1 1v3h-2v-3c0-.55-.45-1-1-1s-1 .45-1 1v3H9v-3c0-.55-.45-1-1-1s-1 .45-1 1v3H5v-5c0-1.65 1.35-3 3-3h8c1.65 0 3 1.35 3 3v5z"/>',
  history: '<path d="M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42A8.954 8.954 0 0 0 13 21a9 9 0 0 0 0-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z"/>',
  plus: '<path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>',
  edit_note: '<path d="M3 10h11v2H3zm0-4h11v2H3zm0 8h7v2H3zm17.59-2.07l.71-.71c.39-.39 1.02-.39 1.41 0l.71.71c.39.39.39 1.02 0 1.41l-.71.71zm-.71.71l-5.3 5.3V21h2.12l5.3-5.3z"/>',
  swap_vert: '<path d="M16 17.01V10h-2v7.01h-3L15 21l4-3.99h-3zM9 3L5 6.99h3V14h2V6.99h3L9 3z"/>',
  alt_route: '<path d="M9.78 11.16l-1.42 1.42c-.68-.69-1.34-1.58-1.79-2.94l1.94-.49c.32.89.77 1.5 1.27 2.01zM11 6L7 2 3 6h3.02c.02.81.08 1.54.19 2.17l1.94-.49C8.08 7.2 8.03 6.63 8.02 6H11zm10 0l-4-4-4 4h2.99c-.1 3.68-1.28 4.75-2.54 5.88-.5.44-1.01.92-1.45 1.55-.34-.49-.73-.88-1.13-1.24L9.46 13.6c.93.85 1.54 1.54 1.54 3.4v5h2v-5c0-2.02.71-2.66 1.79-3.63 1.38-1.24 3.08-2.78 3.2-7.37H21z"/>',
  del: '<path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/>',
  play: '<path d="M8 5v14l11-7z"/>',
  top: '<path d="M8 11h3v10h2V11h3l-4-4-4 4zM4 3v2h16V3H4z"/>',
  drag: '<path d="M11 18c0 1.1-.9 2-2 2s-2-.9-2-2 .9-2 2-2 2 .9 2 2zm-2-8c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm0-6c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm6 4c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zm0 2c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm0 6c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2z"/>',
  account_tree: '<path d="M22 11V3h-7v3H9V3H2v8h7V8h2v10h4v3h7v-8h-7v3h-2V8h2v3z"/>',
  key: '<path d="M12.65 10C11.83 7.67 9.61 6 7 6c-3.31 0-6 2.69-6 6s2.69 6 6 6c2.61 0 4.83-1.67 5.65-4H17v4h4v-4h2v-4H12.65zM7 14c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2z"/>',
  help: '<path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 17h-2v-2h2v2zm2.07-7.75l-.9.92C13.45 12.9 13 13.5 13 15h-2v-.5c0-1.1.45-2.1 1.17-2.83l1.24-1.26c.37-.36.59-.86.59-1.41 0-1.1-.9-2-2-2s-2 .9-2 2H8c0-2.21 1.79-4 4-4s4 1.79 4 4c0 .88-.36 1.68-.93 2.25z"/>',
  search: '<path d="M15.5 14h-.79l-.28-.27C15.41 12.59 16 11.11 16 9.5 16 5.91 13.09 3 9.5 3S3 5.91 3 9.5 5.91 16 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"/>',
  deployed_code: '<path d="M12 2 3 7v10l9 5 9-5V7l-9-5zm0 2.3 6.7 3.7L12 11.7 5.3 8 12 4.3zM5 9.7l6 3.3v6.6l-6-3.3V9.7zm8 9.9V13l6-3.3v6.6l-6 3.3z"/>',
  inventory_2: '<path d="M20 2H4c-1 0-2 .9-2 2v3.01c0 .72.43 1.34 1 1.69V20c0 1.1 1.1 2 2 2h14c.9 0 2-.9 2-2V8.7c.57-.35 1-.97 1-1.69V4c0-1.1-1-2-2-2zm-5 12H9v-2h6v2zm5-7H4V4l16-.02V7z"/>',
  data_object: '<path d="M4 7v2c0 .55-.45 1-1 1H2v4h1c.55 0 1 .45 1 1v2c0 1.65 1.35 3 3 3h3v-2H7c-.55 0-1-.45-1-1v-2c0-1.3-.84-2.42-2-2.83v-.34C5.16 11.42 6 10.3 6 9V7c0-.55.45-1 1-1h3V4H7C5.35 4 4 5.35 4 7zm17 3c-.55 0-1-.45-1-1V7c0-1.65-1.35-3-3-3h-3v2h3c.55 0 1 .45 1 1v2c0 1.3.84 2.42 2 2.83v.34c-1.16.41-2 1.52-2 2.83v2c0 .55-.45 1-1 1h-3v2h3c1.65 0 3-1.35 3-3v-2c0-.55.45-1 1-1h1v-4h-1z"/>',
  neurology: '<circle cx="5" cy="6" r="2.3"/><circle cx="5" cy="18" r="2.3"/><circle cx="12" cy="12" r="2.8"/><circle cx="19" cy="6" r="2.3"/><circle cx="19" cy="18" r="2.3"/><path d="M6.6 7.4l3.3 2.9M6.6 16.6l3.3-2.9M17.4 7.4l-3.3 2.9M17.4 16.6l-3.3-2.9M5 8.3v7.4M19 8.3v7.4" fill="none" stroke="currentColor" stroke-width="1.7"/>',
  package: '<path d="M21 8l-2-4H5L3 8v12h18V8zM5.62 6h12.76l1 2H4.62l1-2zM5 18v-8h14v8H5zm4-6h6v2H9z"/>',
  dns: '<path d="M20 13H4c-.55 0-1 .45-1 1v6c0 .55.45 1 1 1h16c.55 0 1-.45 1-1v-6c0-.55-.45-1-1-1zM7 19c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2zM20 3H4c-.55 0-1 .45-1 1v6c0 .55.45 1 1 1h16c.55 0 1-.45 1-1V4c0-.55-.45-1-1-1zM7 9c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2z"/>',
  apartment: '<path d="M17 11V3H7v4H3v14h8v-4h2v4h8V11h-4zM7 19H5v-2h2v2zm0-4H5v-2h2v2zm0-4H5V9h2v2zm4 4H9v-2h2v2zm0-4H9V9h2v2zm0-4H9V5h2v2zm4 8h-2v-2h2v2zm0-4h-2V9h2v2zm0-4h-2V5h2v2zm4 12h-2v-2h2v2zm0-4h-2v-2h2v2z"/>',
  sell: '<path d="M21.41 11.58l-9-9C12.05 2.22 11.55 2 11 2H4c-1.1 0-2 .9-2 2v7c0 .55.22 1.05.59 1.42l9 9c.36.36.86.58 1.41.58.55 0 1.05-.22 1.41-.59l7-7c.37-.36.59-.86.59-1.41 0-.55-.23-1.06-.59-1.42zM5.5 7C4.67 7 4 6.33 4 5.5S4.67 4 5.5 4 7 4.67 7 5.5 6.33 7 5.5 7z"/>',
  tag: '<path d="M20 10V8h-4V4h-2v4h-4V4H8v4H4v2h4v4H4v2h4v4h2v-4h4v4h2v-4h4v-2h-4v-4h4zm-6 4h-4v-4h4v4z"/>',
  commit: '<path d="M16.9 11a5 5 0 0 0-9.8 0H2v2h5.1a5 5 0 0 0 9.8 0H22v-2h-5.1zM12 15c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3z"/>',
  memory: '<path d="M15 9H9v6h6V9zm-2 4h-2v-2h2v2zm8-2V9h-2V7c0-1.1-.9-2-2-2h-2V3h-2v2h-2V3H9v2H7c-1.1 0-2 .9-2 2v2H3v2h2v2H3v2h2v2c0 1.1.9 2 2 2h2v2h2v-2h2v2h2v-2h2c1.1 0 2-.9 2-2v-2h2v-2h-2v-2h2zm-4 6H7V7h10v10z"/>',
  layers: '<path d="M11.99 18.54l-7.37-5.73L3 14.07l9 7 9-7-1.63-1.27-7.38 5.74zM12 16l7.36-5.73L21 9l-9-7-9 7 1.63 1.27L12 16z"/>',
  draft: '<path d="M6 2c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8l-6-6H6zm7 7V3.5L18.5 9H13z"/>',
  keep: '<path d="M16 9V4h1c.55 0 1-.45 1-1s-.45-1-1-1H7c-.55 0-1 .45-1 1s.45 1 1 1h1v5c0 1.66-1.34 3-3 3v2h5.97v7l1 1 1-1v-7H19v-2c-1.66 0-3-1.34-3-3z"/>',
  warn: '<path d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"/>',
  error: '<path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>',
  info: '<path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z"/>',
  check: '<path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z"/>',
  check_circle: '<path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/>',
  balance: '<path d="M13 7.83c.85-.3 1.53-.98 1.83-1.83H18l-3 7c0 1.66 1.57 3 3.5 3s3.5-1.34 3.5-3l-3-7h2V4h-6.17c-.41-1.17-1.52-2-2.83-2s-2.42.83-2.83 2H3v2h2l-3 7c0 1.66 1.57 3 3.5 3S9 14.66 9 13L6 6h3.17c.3.85.98 1.53 1.83 1.83V19H2v2h20v-2h-9V7.83zM20.37 13h-3.74l1.87-4.36L20.37 13zm-13 0H3.63L5.5 8.64 7.37 13zM12 6c-.55 0-1-.45-1-1s.45-1 1-1 1 .45 1 1-.45 1-1 1z"/>',
  desktop_windows: '<path d="M20 2H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h7v2H8v2h8v-2h-3v-2h7c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H4V4h16v12z"/>',
  laptop_mac: '<path d="M20 18c1.1 0 1.99-.9 1.99-2L22 5c0-1.1-.9-2-2-2H4c-1.1 0-2 .9-2 2v11c0 1.1.9 2 2 2H0c0 1.1.9 2 2 2h20c1.1 0 2-.9 2-2h-4zM4 5h16v11H4V5zm8 14c-.55 0-1-.45-1-1s.45-1 1-1 1 .45 1 1-.45 1-1 1z"/>',
  oslinux: '<path d="M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zm0 4v10h16V8H4zm2.3 2.2l1.4-1.4 3.7 3.7-3.7 3.7-1.4-1.4 2.3-2.3-2.3-2.3zM12 15h6v2h-6v-2z"/>',
  oswin: '<path d="M3 4h18v16H3V4zm2 5v9h14V9H5zm0-3v1.5h2V6H5zm3 0v1.5h2V6H8z"/>',
  copy: '<path d="M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12V1zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11v14z"/>',
  close: '<path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>',
  refresh: '<path d="M17.65 6.35C16.2 4.9 14.21 4 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08c-.82 2.33-3.04 4-5.65 4-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z"/>',
  schedule: '<path d="M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8zm.5-13H11v6l5.25 3.15.75-1.23-4.5-2.67z"/>',
  cloud_download: '<path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM17 13l-5 5-5-5h3V9h4v4h3z"/>',
  upload: '<path d="M9 16h6v-6h4l-7-7-7 7h4zm-4 2h14v2H5z"/>',
  open: '<path d="M19 19H5V5h7V3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z"/>',
  link: '<path d="M3.9 12c0-1.71 1.39-3.1 3.1-3.1h4V7H7c-2.76 0-5 2.24-5 5s2.24 5 5 5h4v-1.9H7c-1.71 0-3.1-1.39-3.1-3.1zM8 13h8v-2H8v2zm9-6h-4v1.9h4c1.71 0 3.1 1.39 3.1 3.1s-1.39 3.1-3.1 3.1h-4V17h4c2.76 0 5-2.24 5-5s-2.24-5-5-5z"/>',
  chev: '<path d="M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z"/>',
  expand: '<path d="M16.59 8.59L12 13.17 7.41 8.59 6 10l6 6 6-6z"/>',
  sort: '<path d="M3 18h6v-2H3v2zM3 6v2h18V6H3zm0 7h12v-2H3v2z"/>',
  filter: '<path d="M10 18h4v-2h-4v2zM3 6v2h18V6H3zm3 7h12v-2H6v2z"/>',
  shield: '<path d="M12 1L3 5v6c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V5l-9-4zm-2 16l-4-4 1.41-1.41L10 14.17l6.59-6.59L18 9l-8 8z"/>',
  lock: '<path d="M18 8h-1V6c0-2.76-2.24-5-5-5S7 3.24 7 6v2H6c-1.1 0-2 .9-2 2v10c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V10c0-1.1-.9-2-2-2zm-6 9c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2zm3.1-9H8.9V6c0-1.71 1.39-3.1 3.1-3.1 1.71 0 3.1 1.39 3.1 3.1v2z"/>',
  logout: '<path d="M17 7l-1.41 1.41L18.17 11H8v2h10.17l-2.58 2.58L17 17l5-5zM4 5h8V3H4c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h8v-2H4V5z"/>',
  person: '<path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/>',
  storage: '<path d="M12 3C7.58 3 4 4.79 4 7v10c0 2.21 3.58 4 8 4s8-1.79 8-4V7c0-2.21-3.58-4-8-4zm0 2c3.87 0 6 1.5 6 2s-2.13 2-6 2-6-1.5-6-2 2.13-2 6-2zm6 12c0 .5-2.13 2-6 2s-6-1.5-6-2v-2.23c1.61.78 3.72 1.23 6 1.23s4.39-.45 6-1.23V17zm0-4.5c0 .5-2.13 2-6 2s-6-1.5-6-2v-2.23c1.61.78 3.72 1.23 6 1.23s4.39-.45 6-1.23v2.23z"/>',
  auto: '<path d="M12 22c5.52 0 10-4.48 10-10S17.52 2 12 2 2 6.48 2 12s4.48 10 10 10zm1-17.93c3.94.49 7 3.85 7 7.93s-3.05 7.44-7 7.93V4.07z"/>',
  light: '<circle cx="12" cy="12" r="4.5"/><path d="M11 1h2v3h-2zM11 20h2v3h-2zM1 11h3v2H1zM20 11h3v2h-3zM4.22 5.64l1.42-1.42 2.12 2.12-1.42 1.42zM16.24 17.66l1.42-1.42 2.12 2.12-1.42 1.42zM4.22 18.36l2.12-2.12 1.42 1.42-2.12 2.12zM16.24 6.34l2.12-2.12 1.42 1.42-2.12 2.12z"/>',
  dark: '<path d="M12 3c-4.97 0-9 4.03-9 9s4.03 9 9 9 9-4.03 9-9c0-.46-.04-.92-.1-1.36-.98 1.37-2.58 2.26-4.4 2.26-2.98 0-5.4-2.42-5.4-5.4 0-1.81.89-3.42 2.26-4.4-.44-.06-.9-.1-1.36-.1z"/>',
  st_full: '<circle cx="12" cy="12" r="6"/>',
  st_part: '<circle cx="12" cy="12" r="5.2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 6.8a5.2 5.2 0 0 1 0 10.4z"/>',
  st_none: '<circle cx="12" cy="12" r="5.2" fill="none" stroke="currentColor" stroke-width="1.8"/>',
};

const svg = (name, extra = "") => `<svg viewBox="0 0 24 24" aria-hidden="true" ${extra}>${ICONS[name] || ""}</svg>`;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
/** Hover hint, also the accessible name. */
const tipAttrs = (label, key) => `data-tip="${esc(label)}"${key ? ` data-key="${esc(key)}"` : ""} aria-label="${esc(label)}"`;
const sel = (k) => CSS.escape(String(k));

function fmtSize(n) {
  if (n == null || isNaN(n)) return "—";
  if (n < 1000) return `${Math.round(n)} B`;
  const u = ["KB", "MB", "GB", "TB"];
  let i = -1;
  do { n /= 1000; i++; } while (n >= 1000 && i < u.length - 1);
  return `${n < 10 ? n.toFixed(1) : Math.round(n)} ${u[i]}`;
}
function fmtAgo(ms) {
  const s = Math.max(0, (Date.now() - ms) / 1000);
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  if (s < 86400 * 60) return `${Math.round(s / 86400)} d ago`;
  return `${Math.round(s / 86400 / 30)} mo ago`;
}
const fmtClock = (ms) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

// ---------- motion ----------

const STILL = window.matchMedia("(prefers-reduced-motion: reduce)");
const still = () => STILL.matches;
const easing = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "ease-out";
const NARROW = window.matchMedia("(max-width: 759px)");

// ---------- theme (as hole; a View Transition cross-fade as hello) ----------

const THEMES = ["auto", "light", "dark"];
function currentTheme() {
  try { return localStorage.getItem("panel.theme") || "auto"; } catch (e) { return "auto"; }
}
function applyTheme(t) {
  if (t === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = t;
  try { t === "auto" ? localStorage.removeItem("panel.theme") : localStorage.setItem("panel.theme", t); } catch (e) {}
  const b = $("theme");
  if (b) { b.innerHTML = svg(t); b.dataset.tip = `theme: ${t}`; b.setAttribute("aria-label", `theme: ${t}`); }
}
function nextTheme() {
  const t = THEMES[(THEMES.indexOf(currentTheme()) + 1) % THEMES.length];
  if (document.startViewTransition && !still()) document.startViewTransition(() => applyTheme(t));
  else applyTheme(t);
}

// ---------- snackbar, clipboard, tips ----------

let snackTimer;
function snack(icon, text = "", err = false) {
  const el = $("snack");
  el.innerHTML = svg(icon) + (text ? `<span>${esc(text)}</span>` : "");
  el.classList.add("show");
  clearTimeout(snackTimer);
  snackTimer = setTimeout(() => el.classList.remove("show"), err ? 3200 : 1800);
}

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
  } catch (e) { /* fall through */ }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) {}
  ta.remove();
  return ok;
}

let tipTimer = null, tipFor = null;
function hideTip() { clearTimeout(tipTimer); tipFor = null; $("tip").classList.remove("show"); }
function showTip(el) {
  const t = $("tip");
  if (!el.isConnected) return;
  t.innerHTML = `<span>${esc(el.dataset.tip)}</span>${el.dataset.key ? `<kbd>${esc(el.dataset.key)}</kbd>` : ""}`;
  t.classList.add("show");
  const r = el.getBoundingClientRect();
  const w = t.offsetWidth, h = t.offsetHeight;
  const x = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 8));
  let y = r.bottom + 8;
  if (y + h > window.innerHeight - 8) y = r.top - h - 8;
  t.style.left = `${x}px`;
  t.style.top = `${y}px`;
}
function setupTips() {
  document.addEventListener("pointerover", (e) => {
    const el = e.target.closest && e.target.closest("[data-tip]");
    if (el === tipFor) return;
    hideTip();
    if (!el || e.pointerType === "touch") return;
    tipFor = el;
    tipTimer = setTimeout(() => showTip(el), 550);
  });
  document.addEventListener("pointerdown", hideTip);
  window.addEventListener("scroll", hideTip, true);
}

// ======================================================================
// data: nodes from /api/children (a column) and /api/item (a detail)

async function api(path, opts = {}) {
  const res = await fetch(path, { credentials: "same-origin", ...opts, headers: { "X-Panel": "1", ...(opts.headers || {}) } });
  if (res.status === 401) { location.href = `/auth/login?next=${encodeURIComponent(location.pathname)}`; throw new Error("login"); }
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (!res.ok) throw new Error((data && data.error) || String(res.status));
  return data;
}
const qs = (path) => path.map((k) => `p=${encodeURIComponent(k)}`).join("&");

const ALL = ["pc", "linux", "mac"];
const ACC = { containers: "ctr", python: "py", hf: "hf", local: "own" };

/** A node from the API (a summary row or a full item) or built here; parent links for the detail pane. */
function mkNode(parent, s) {
  const n = { ...s, parent, flags: new Set(s.flags || []), raw: s.info || {}, children: null };
  n.path = parent ? [...parent.path, String(n.key)] : [];
  // The visual parent of Local images is not part of its API namespace.
  if (parent?.key === "containers" && n.type === "cache" && n.key === "local") n.path = ["local"];
  n.id = n.path.join("/");
  if (!n.acc) n.acc = (parent && parent.acc) || "ctr";
  if (Array.isArray(s.children)) n.children = s.children.map((c) => mkNode(n, c));
  if (s.leaf == null) n.leaf = !Array.isArray(s.children);
  return n;
}
/** Client-side sections (accounts, setup) use the same shape. */
const mk = (parent, key, props = {}) => mkNode(parent, { key, leaf: !props.children, ...props, children: undefined, kids: undefined });
function withKids(n, list) { n.children = list; n.leaf = false; return n; }

const isNC = (lic) => /-nc|non-commercial|research/i.test(lic || "");
const cacheOf = (n) => { while (n && n.type !== "cache") n = n.parent; return n; };

function viewPath(section, path) {
  return ["tree", "setup"].includes(section) && path[0] === "local" ? ["containers", ...path] : path;
}
const disabledReason = "Disabled in configuration";
function disabledPath(section, path) {
  if (!path.length || !["tree", "setup"].includes(section)) return false;
  const off = (key) => {
    const cache = SUMMARY?.caches.find((c) => c.key === key);
    return !cache || cache.health?.enabled === false;
  };
  if (path[0] !== "containers") return off(path[0]);
  if (path.length === 1) return off("containers") && off("local");
  return off(path[1] === "local" ? "local" : "containers");
}
function imageTotals(n) {
  const local = SUMMARY?.caches.find(c => c.key === "local");
  if (!local) return n;
  const info = {...n.info, items: (n.info?.items || 0) + local.info.items};
  if ((local.info.last?.t || 0) > (info.last?.t || 0)) info.last = local.info.last;
  return {...n, health: n.health?.enabled === false ? local.health : n.health, size: (n.size || 0) + local.size, info, raw: info};
}
/** A column's children, fetched once per scan. */
async function load(n) {
  if (n.children || n.leaf || V.section !== "tree") return;
  const r = await api(`/api/children?${qs(n.path)}`);
  n.children = r.children.map((c) => mkNode(n, c));
  if (n.type === "root") {
    const images = n.children.find(c => c.key === "containers");
    const local = n.children.find(c => c.key === "local");
    if (images && local) {
      n.children = n.children.filter(c => c !== local);
      images.localBranch = local;
      local.parent = images;
      images.size += local.size;
      images.n++;
      images.leaf = false;
    }
  } else if (n.localBranch) n.children.push(n.localBranch);
}
/** Every column along a path. */
async function ensure(path) {
  if (disabledPath(V.section, path)) return;
  let n = V.root;
  await load(n);
  for (const k of path) {
    const c = (n.children || []).find((x) => x.key === k);
    if (!c) break;
    n = c;
    await load(n);
  }
}

// ======================================================================
// sections: the tree, jobs, proxies, accounts, setup, and upstreams

let SUMMARY = null, TREE = null, ME = null;
const ROOTS = {};

function accountsRoot() {
  const root = mk(null, "", { type: "accroot", name: "accounts", glyph: "key" });
  return withKids(root, SUMMARY.accounts.map((a) => mk(root, a.key, { type: "account", name: a.name, glyph: a.glyph, info: a, sizeText: accWords(a), health: accDot(a) })));
}
const accWords = (a) => (a.state === "free" ? "no account needed" : a.state === "set" ? (a.account ? `as ${a.account}` : "set") : "not configured");
const accDot = (a) => (a.state === "free" ? "ok" : a.state !== "set" ? "off" : a.ok === false ? "bad" : a.ok ? "ok" : "off");

const SETUP = {
  containers: [["docker", "Docker Engine", "deployed_code"], ["names", "Image names", "sell"], ["containerd", "containerd · k3s", "layers"], ["podman", "Podman", "oslinux"], ["check", "Check it works", "check_circle"]],
  python: [["uv", "uv", "data_object"], ["pip", "pip", "package"], ["poetry", "Poetry", "package"], ["project", "pyproject.toml", "draft"], ["torch", "PyTorch indexes", "memory"], ["ci", "Dockerfile · CI", "deployed_code"]],
  hf: [["shell", "Shell", "oslinux"], ["python", "Python", "data_object"], ["docker", "Docker · .env", "deployed_code"], ["token", "Gated repos", "key"]],
  local: [["pull", "Pull", "cloud_download"], ["push", "Push (CI)", "upload"]],
};
function setupRoot() {
  const root = mk(null, "", { type: "setroot", name: "setup", glyph: "help" });
  withKids(root, SUMMARY.caches.map((c) => {
    const n = mk(root, c.key, { type: "setcache", name: c.name, glyph: c.glyph, acc: c.acc });
    withKids(n, SETUP[c.key].map(([k, name, g]) => mk(n, k, { type: "setup", name, glyph: g })));
    n.sizeText = String(n.children.length);
    return n;
  }));
  const images = root.children.find(c => c.key === "containers");
  const local = root.children.find(c => c.key === "local");
  if (images && local) {
    root.children = root.children.filter(c => c !== local);
    local.parent = images;
    images.children.push(local);
    images.sizeText = String(images.children.length);
  }
  return root;
}

const SECTIONS = [["tree", "account_tree", "tree"], ["jobs", "swap_vert", "jobs"], ["cleanup", "mop", "cleanup"], ["upstreams", "link", "upstreams"], ["proxies", "alt_route", "proxies"], ["accounts", "key", "accounts"], ["setup", "help", "setup"]];
function sectionRoot(s) {
  if (s === "tree") return TREE;
  if (s === "jobs") return (ROOTS.jobs = jobsRoot());
  if (s === "proxies") return (ROOTS.proxies = proxiesRoot());
  if (s === "upstreams") return (ROOTS.upstreams = upstreamsRoot());
  if (s === "cleanup") { loadCleanup().then(() => { if (V.section === "cleanup") { ROOTS.cleanup = cleanupRoot(); V.root = ROOTS.cleanup; render({ quiet: true }); } }); return (ROOTS.cleanup = cleanupRoot()); }
  if (s === "exports") { loadExports().then(() => { if (V.section === "exports") { ROOTS.exports = exportsRoot(); V.root = ROOTS.exports; render({ quiet: true }); } }); return (ROOTS.exports = exportsRoot()); }
  if (!ROOTS[s]) ROOTS[s] = { accounts: accountsRoot, setup: setupRoot }[s]();
  return ROOTS[s];
}
function freshTree() {
  TREE = mkNode(null, { key: "", type: "root", name: "caches", glyph: "storage", leaf: false });
  return TREE;
}

// ======================================================================
// view: the columns

const V = { section: "tree", path: [], paths: {}, sort: {}, root: null, sheet: "peek", lastSel: null, focus: false };

function walk() {
  const nodes = [V.root];
  for (let i = 0; i < V.path.length; i++) {
    const n = nodes[i];
    const c = n.children && n.children.find((x) => x.key === V.path[i]);
    if (!c || disabledPath(V.section, V.path.slice(0, i + 1))) { V.path = V.path.slice(0, i); break; }
    nodes.push(c);
  }
  return nodes;
}
const current = () => { const w = walk(); return w[w.length - 1]; };

/** Default order: by size where sizes compare, as listed where the order means something. */
function kids(n) {
  const list = (n.children || []).slice();
  const s = V.sort[n.id] || {};
  const by = s.by || (["repo", "tag", "project", "version", "rev", "setroot", "setcache", "accroot", "root", "jobsroot", "jobgroup", "proxroot", "plist", "pgroups", "uproot", "ubuiltin", "clroot"].includes(n.type) ? "natural" : "size");
  if (by === "size") list.sort((a, b) => (b.size || 0) - (a.size || 0));
  else if (by === "name") list.sort((a, b) => a.name.localeCompare(b.name));
  else if (by === "used") list.sort((a, b) => (b.fetched || 0) - (a.fetched || 0));
  else if (by === "lastused") list.sort((a, b) => (a.used || 0) - (b.used || 0) || (b.size || 0) - (a.size || 0));
  const f = s.filter;
  if (f === "part") return list.filter((c) => c.state === "part" || c.state === "none");
  if (f === "unused90") return list.filter((c) => !c.used || c.used < Date.now() - 90 * 86400e3);
  if (f && f.startsWith("runs:")) return list.filter((c) => (c.runs || []).includes(f.slice(5)));
  return list;
}

const MACHINES = { pc: "PC (Windows)", linux: "Linux servers", mac: "Mac (arm64)" };
const runsWords = (runs) => (runs || []).map((m) => MACHINES[m]).join(", ") || "none of the configured machines";
function runsHtml(n, runs = n.runs) {
  if (!runs || !["repo", "tag", "platform", "project", "version", "file", "hfrepo", "rev"].includes(n.type)) return "";
  const lit = new Set(runs);
  return `<span class="runs" ${tipAttrs(`runs on: ${runsWords(runs)}`)}>${svg("desktop_windows", lit.has("pc") ? 'class="lit"' : "")}${svg("dns", lit.has("linux") ? 'class="lit"' : "")}${svg("laptop_mac", lit.has("mac") ? 'class="lit"' : "")}</span>`;
}
function stateHtml(n) {
  if (!n.state || !["repo", "tag", "platform", "project", "version", "file", "hfrepo", "rev", "hffile"].includes(n.type)) return "";
  const words = { full: "fully cached", part: partWords(n), none: n.desc === "requested, no file cached" ? "requested, no file cached" : "known, not cached" };
  return `<span class="chip-st ${n.state === "none" ? "none" : ""}" ${tipAttrs(words[n.state])}>${svg("st_" + n.state)}</span>`;
}
function partWords(n) {
  if (n.type === "rev" || n.type === "hfrepo") return `partly: ${n.cached} of ${n.count} files${n.total ? `, ${fmtSize(n.size)} of ${fmtSize(n.total)}` : ""}`;
  if (n.type === "tag") return `partly: ${n.cached} of ${n.count} platforms`;
  if (n.type === "hffile") return `partly: ${fmtSize(n.size)} of ${fmtSize(n.full)}`;
  return "partly cached";
}
function chipsHtml(n, notAnswering) {
  const c = [];
  if (typeof n.health === "string") c.push(`<span class="dotx ${n.health === "ok" ? "" : n.health === "off" ? "warn" : "bad"}"></span>`);
  else if (n.down && !notAnswering) c.push(`<span class="dotx bad" ${tipAttrs("not answering")}></span>`);
  if (n.flags.has("pickle") || (n.type === "hffile" && n.pickle)) c.push(`<span class="chip-warn" ${tipAttrs("pickle files: can run code when loaded")}>${svg("warn")}</span>`);
  if (n.flags.has("nc")) c.push(`<span class="chip-nc" ${tipAttrs("licence: non-commercial")}>${svg("balance")}</span>`);
  if (n.pinned) c.push(`<span class="chip-pin" ${tipAttrs("pinned: kept")}>${svg("keep")}</span>`);
  if (n.newer) c.push(`<span class="chip-new" ${tipAttrs(`newer upstream: ${n.newer}`)}>${svg("upgrade")}</span>`);
  if (n.sec && (n.sec.CRITICAL || n.sec.HIGH)) c.push(`<span class="chip-sec ${n.sec.CRITICAL ? "crit" : ""}" ${tipAttrs(`known vulnerabilities: ${secWords(n.sec)}`)}>${svg("shield")}</span>`);
  if (n.note) c.push(`<span ${tipAttrs(n.note)}>${svg("edit_note")}</span>`);
  c.push(runsHtml(n));
  c.push(stateHtml(n));
  return `<span class="chips">${c.join("")}</span>`;
}
function sizeText(n) {
  if (n.type === "job") return jobShort(n.job);
  if (n.sizeText != null) return n.sizeText;
  if (n.type === "platform" && n.state === "none") return n.offered ? fmtSize(n.offered) : "—";
  if (n.type === "hffile" && n.state !== "full") return fmtSize(n.full);
  return fmtSize(n.size);
}
function rowHtml(n, parent) {
  const notAnswering = n.type === "cache" && n.down && typeof n.health !== "string";
  const cross = notAnswering ? '<span class="not-answering" role="img" title="Not answering" aria-label="Not answering">&times;</span>' : "";
  const share = parent && parent.size && n.size != null && n.sizeText == null ? Math.max(1.5, Math.min(100, (n.size / parent.size) * 100)) : null;
  const sub = n.sub ? `<small>${esc(n.sub)}</small>` : n.main ? `<small>main</small>` : "";
  return `<span class="g">${svg(n.glyph)}</span>
    <span class="nm"><span class="t">${esc(n.name)}${cross}${sub}</span><span class="l2">${share != null ? `<span class="share"><i style="--share:${share.toFixed(1)}%"></i></span>` : `<span class="spacer"></span>`}${chipsHtml(n, notAnswering)}</span></span>
    <span class="side"><span class="sz">${esc(sizeText(n))}</span><span class="jslot">${ringFor(n)}</span></span>`;
}
function makeRow(n, parent, i, rise) {
  const el = document.createElement("div");
  el.className = "row" + (rise && i < 12 ? " rise" : "") + (n.down ? " down" : "") + (n.state === "none" ? " none" : "");
  el.setAttribute("role", "treeitem");
  el.tabIndex = -1;
  el.dataset.key = n.key;
  el.dataset.acc = n.acc;
  el.style.setProperty("--i", i);
  el.setAttribute("aria-level", String(viewPath(V.section, n.path).length));
  if (!n.leaf) el.setAttribute("aria-expanded", "false");
  if (disabledPath(V.section, viewPath(V.section, n.path))) {
    el.setAttribute("aria-disabled", "true");
    el.innerHTML = `<span class="g">${svg(n.glyph)}</span><span class="nm"><span class="t">${esc(n.name)}</span><small>${disabledReason}</small></span>`;
  } else el.innerHTML = rowHtml(n, parent);
  el._node = n;
  return el;
}

function colMeta(n) {
  const list = n.children || [];
  if (["accroot", "setroot", "setcache", "jobsroot", "jobgroup", "proxroot", "plist", "pgroups", "uproot", "ubuiltin"].includes(n.type)) return String(list.length);
  return `${list.length} · ${fmtSize(n.size)}`;
}
function colName(n) {
  if (!n.parent) return { tree: "caches", jobs: "jobs", proxies: "proxies", accounts: "accounts", setup: "setup" }[V.section];
  return n.repoId || n.name;
}
function makeCol(n, rise) {
  const el = document.createElement("section");
  el.className = "col";
  el.dataset.key = n.id || "~";
  el.dataset.acc = n.acc;
  el.setAttribute("role", "group");
  el._node = n;
  const s = V.sort[n.id] || {};
  el.innerHTML = `<header class="col-head"><span class="ch-name">${esc(colName(n))}</span><span class="ch-meta">${esc(colMeta(n))}</span>
    <button class="icon-btn sm ${s.by || s.filter ? "on" : ""}" data-sort ${tipAttrs("sort and filter")}>${svg(s.filter ? "filter" : "sort")}</button></header>
    <div class="col-body"></div>`;
  fillCol(el, rise);
  el.querySelector(".col-body").addEventListener("scroll", scheduleLinks, { passive: true });
  return el;
}
function fillCol(el, rise) {
  const n = el._node;
  const body = el.querySelector(".col-body");
  const list = kids(n);
  body.innerHTML = "";
  if (!list.length) {
    const filtered = (V.sort[n.id] || {}).filter;
    body.innerHTML = `<div class="empty">${svg(filtered ? "filter" : n.glyph)}<span>${filtered ? "Nothing matches the filter" : "Nothing cached yet"}</span></div>`;
  }
  list.forEach((c, i) => body.appendChild(makeRow(c, n, i, rise)));
  el.dataset.sig = list.map((c) => c.key).join("|");
}
function updateCol(el, depth) {
  const n = el._node;
  if (kids(n).map((c) => c.key).join("|") !== el.dataset.sig) fillCol(el, false);
  el.querySelectorAll(".row").forEach((r) => {
    const on = V.path[depth] === r.dataset.key;
    r.setAttribute("aria-selected", String(on));
    r.classList.toggle("cur", on && depth === V.path.length - 1);
    if (r.hasAttribute("aria-expanded")) r.setAttribute("aria-expanded", String(on && !(V.folded && depth === V.path.length - 1)));
  });
  const meta = el.querySelector(".ch-meta");
  if (meta) meta.textContent = colMeta(n);
}

function render(how = {}) {
  const tree = $("tree");
  const nodes = walk();
  // the current node's own column is left out while it is folded (a click on the open node)
  const cols = nodes.filter((n, i) => !n.leaf && !(V.folded && i === nodes.length - 1 && i > 0));
  const existing = [...tree.querySelectorAll(":scope > .col:not(.gone)")];
  let keep = 0;
  while (keep < existing.length && keep < cols.length && existing[keep].dataset.key === (cols[keep].id || "~")) {
    if (existing[keep]._node !== cols[keep]) { existing[keep]._node = cols[keep]; fillCol(existing[keep], false); }
    keep++;
  }
  const replaced = existing.length > keep && cols.length > keep;
  const back = !replaced && existing.length > keep;
  existing.slice(keep).forEach((el) => (replaced || how.fresh ? el.remove() : exitCol(el)));
  const added = [];
  for (let i = keep; i < cols.length; i++) {
    const el = makeCol(cols[i], !how.quiet);
    tree.appendChild(el);
    added.push([el, i]);
  }
  tree.querySelectorAll(":scope > .col:not(.gone)").forEach((el, i) => { updateCol(el, i); el.classList.toggle("last", i === cols.length - 1); });
  layoutCols();
  for (const [el, i] of added) enterCol(el, i, how.fresh ? "fade" : replaced && i === keep ? "fade" : "open");
  const lastCol = tree.querySelector(":scope > .col.last");
  if (back && NARROW.matches && lastCol && lastCol.animate && !still()) lastCol.animate([{ transform: "translateX(-48px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 280, easing: easing("--glide") });
  // the newest column and the detail pane in view
  if (lastCol && !NARROW.matches) {
    const target = lastCol.offsetLeft + lastCol.offsetWidth + 24 - tree.clientWidth;
    if (target > tree.scrollLeft || lastCol.offsetLeft < tree.scrollLeft) tree.scrollTo({ left: Math.max(0, target), behavior: still() ? "auto" : "smooth" });
  }
  scheduleLinks(true);
  const cur = nodes[nodes.length - 1];
  if (how.detail !== false && (V.lastSel !== cur || how.fresh || how.redetail)) renderDetail(cur, how);
  V.lastSel = cur;
  renderCrumbs(nodes);
  placeSheet(cur);
  V.paths[V.section] = V.path.slice();
  try { history.replaceState(null, "", `/${V.section}${V.path.length ? "/" + current().path.map(encodeURIComponent).join("/") : ""}`); } catch (e) {}
  if (V.focus) {
    V.focus = false;
    const row = curRow();
    if (row) row.focus({ preventScroll: false });
  }
  // roving tabindex: one stop in the tree
  tree.querySelectorAll(".row[tabindex='0']").forEach((r) => (r.tabIndex = -1));
  const stop = curRow() || tree.querySelector('.row:not([aria-disabled])');
  if (stop) stop.tabIndex = 0;
}
function curRow() {
  if (!V.path.length) return null;
  const col = [...$("tree").querySelectorAll(":scope > .col:not(.gone)")][V.path.length - 1];
  return col ? col.querySelector(`.row[data-key="${sel(V.path[V.path.length - 1])}"]`) : null;
}

/** Earlier columns squeeze when the open path does not fit beside the detail pane. */
function layoutCols() {
  const tree = $("tree");
  const cols = [...tree.querySelectorAll(":scope > .col:not(.gone)")];
  if (NARROW.matches) { cols.forEach((c) => c.classList.remove("slim")); return; }
  const avail = tree.clientWidth - 40;
  const full = 290, slim = 156, gap = 30;
  let need = cols.length * (full + gap);
  cols.forEach((c, i) => {
    const squeeze = need > avail && i < cols.length - 2;
    c.classList.toggle("slim", squeeze);
    if (squeeze) need -= full - slim;
  });
  clearTimeout(layoutCols.t);
  layoutCols.t = setTimeout(scheduleLinks, 340);
}

/** A new column slides in from the row that opened it; a replacing one cross-fades. */
function enterCol(el, depth, how) {
  if (still() || !el.animate) return;
  if (NARROW.matches) {
    el.animate([{ transform: "translateX(48px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 300, easing: easing("--glide") });
    return;
  }
  const prev = el.previousElementSibling;
  const row = prev && prev.querySelector(`.row[data-key="${sel(V.path[depth - 1])}"]`);
  if (how === "fade" || !row) {
    el.animate([{ opacity: 0, transform: "translateX(10px)" }, { opacity: 1, transform: "none" }], { duration: 260, easing: easing("--glide") });
    return;
  }
  const c = el.getBoundingClientRect(), r = row.getBoundingClientRect();
  const top = Math.max(0, r.top - c.top), bottom = Math.max(0, c.bottom - r.bottom);
  el.animate([
    { clipPath: `inset(${top}px 0 ${bottom}px 0 round 14px)`, transform: `translateX(${r.left - c.left}px)`, opacity: .5 },
    { clipPath: "inset(0 0 0 0 round 0px)", transform: "none", opacity: 1 },
  ], { duration: 340, easing: easing("--glide") });
}
/** Columns to the right fold back into the row they came from. */
function exitCol(el) {
  const tree = $("tree");
  if (still() || !el.animate || NARROW.matches) { el.remove(); return; }
  const n = el._node;
  const prevCol = n.parent && [...tree.querySelectorAll(":scope > .col:not(.gone)")].find((c) => c.dataset.key === (n.parent.id || "~"));
  const row = prevCol && prevCol.querySelector(`.row[data-key="${sel(n.key)}"]`);
  const left = el.offsetLeft, top = el.offsetTop, w = el.offsetWidth, h = el.offsetHeight;
  Object.assign(el.style, { position: "absolute", left: `${left}px`, top: `${top}px`, width: `${w}px`, height: `${h}px`, pointerEvents: "none" });
  el.classList.add("gone");
  const c = el.getBoundingClientRect();
  const r = row ? row.getBoundingClientRect() : { top: c.top, bottom: c.top + 48, left: c.left - 40 };
  el.animate([
    { clipPath: "inset(0 0 0 0 round 0px)", transform: "none", opacity: 1 },
    { clipPath: `inset(${Math.max(0, r.top - c.top)}px 0 ${Math.max(0, c.bottom - r.bottom)}px 0 round 14px)`, transform: `translateX(${r.left - c.left}px)`, opacity: 0 },
  ], { duration: 260, easing: easing("--exit") }).finished.finally(() => el.remove());
}

// ---------- connectors: thin curves from the open node to each child ----------

const LINKS = new Map();
const CSS_D = window.CSS && CSS.supports && CSS.supports("d", 'path("M0 0")');
let linksRaf = 0, linksAnimate = false;
function scheduleLinks(animate) {
  if (animate === true) linksAnimate = true;
  if (!linksRaf) linksRaf = requestAnimationFrame(() => { linksRaf = 0; drawLinks(linksAnimate); linksAnimate = false; });
}
function drawLinks(animate) {
  const layer = $("links");
  // the curves morph only when the selection changed, not while columns scroll
  layer.classList.toggle("morph", !!animate && !still());
  const wrap = $("tree-wrap").getBoundingClientRect();
  const cols = [...$("tree").querySelectorAll(":scope > .col:not(.gone)")];
  const seen = new Set();
  if (!NARROW.matches) {
    for (let i = 1; i < cols.length; i++) {
      const pcol = cols[i - 1];
      const prow = pcol.querySelector(`.row[data-key="${sel(V.path[i - 1])}"]`);
      if (!prow) continue;
      const pb = pcol.querySelector(".col-body").getBoundingClientRect();
      const pr = prow.getBoundingClientRect();
      const x1 = pr.right - wrap.left;
      const y1 = Math.max(pb.top + 6, Math.min(pb.bottom - 6, pr.top + pr.height / 2)) - wrap.top;
      const body = cols[i].querySelector(".col-body");
      const br = body.getBoundingClientRect();
      if (x1 < -20 || br.left > wrap.right) continue;
      const from = V.path.slice(0, i).join("/");
      [...body.querySelectorAll(".row:not(.leaving)")].forEach((r, j) => {
        const rr = r.getBoundingClientRect();
        if (rr.bottom < br.top - 4 || rr.top > br.bottom + 4) return;
        const x2 = rr.left - wrap.left + 1, y2 = rr.top + rr.height / 2 - wrap.top;
        const dx = Math.max(10, (x2 - x1) * 0.55);
        const d = `M${x1.toFixed(1)} ${y1.toFixed(1)} C${(x1 + dx).toFixed(1)} ${y1.toFixed(1)} ${(x2 - dx).toFixed(1)} ${y2.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`;
        // keyed by the pair it joins: a curve only ever morphs into its own new place, never into
        // another pair's (which drew them flying in from elsewhere on a new expansion)
        const id = `${from}>${r.dataset.key}`;
        seen.add(id);
        let p = LINKS.get(id);
        const fresh = !p;
        if (!p) {
          p = document.createElementNS("http://www.w3.org/2000/svg", "path");
          LINKS.set(id, p);
          layer.appendChild(p);
        }
        if (CSS_D) p.style.d = `path("${d}")`;
        if (!CSS_D || fresh) p.setAttribute("d", d);
        const on = r.getAttribute("aria-selected") === "true";
        const job = onJobBranch(i, r.dataset.key);
        p.setAttribute("class", `${on ? "on" : ""} ${job ? "flow" : ""} ${job && job.state === "stalled" ? "slow" : ""}`);
        p._job = job;
        p.style.stroke = job && job.state === "stalled" ? "var(--warn)" : on || job ? `var(--${cols[i].dataset.acc === "none" ? "outline" : cols[i].dataset.acc})` : "";
        if (fresh && animate && !still() && p.animate && j < 14) {
          const len = Math.hypot(x2 - x1, y2 - y1) * 1.15 + 10;
          p.animate([{ strokeDasharray: `${len} ${len}`, strokeDashoffset: len }, { strokeDasharray: `${len} ${len}`, strokeDashoffset: 0 }],
            { duration: 300, delay: 60 + j * 20, easing: easing("--glide"), fill: "backwards" });
        }
      });
    }
  }
  for (const [id, p] of LINKS) if (!seen.has(id)) { p.remove(); LINKS.delete(id); }
  wakeFlow();
}
/** A squeezed column widens on hover (and the ones after it move): the curves follow every frame. */
function followColumns() {
  const tree = $("tree");
  let moving = 0, raf = 0;
  const loop = () => { drawLinks(false); raf = moving > 0 ? requestAnimationFrame(loop) : 0; };
  tree.addEventListener("transitionrun", (e) => {
    if (e.propertyName !== "width" || !e.target.classList.contains("col")) return;
    moving++;
    if (!raf) raf = requestAnimationFrame(loop);
  });
  const done = (e) => {
    if (e.propertyName !== "width" || !e.target.classList.contains("col")) return;
    moving = Math.max(0, moving - 1);
    if (!moving) scheduleLinks();
  };
  tree.addEventListener("transitionend", done);
  tree.addEventListener("transitioncancel", done);
  tree.addEventListener("pointerover", (e) => { if (e.target.closest(".col.slim")) scheduleLinks(); });
  tree.addEventListener("pointerout", (e) => { if (e.target.closest(".col.slim")) scheduleLinks(); });
}

// ---------- narrow screens: glyph breadcrumb, bottom-sheet detail ----------

function renderCrumbs(nodes) {
  const el = $("crumbs");
  const sec = SECTIONS.find((s) => s[0] === V.section);
  const parts = [`<button class="crumb ${nodes.length === 1 ? "last" : ""}" data-depth="0" data-acc="ctr" ${tipAttrs(sec[2])}>${svg(sec[1])}</button>`];
  nodes.slice(1).forEach((n, i) => {
    parts.push(`<span class="crumb-sep">${svg("chev")}</span><button class="crumb ${i === nodes.length - 2 ? "last" : ""}" data-depth="${i + 1}" data-acc="${n.acc}" ${tipAttrs(n.name)}>${svg(n.glyph)}<span>${esc(n.name)}</span></button>`);
  });
  el.innerHTML = parts.join("");
  const last = el.lastElementChild;
  if (last) last.scrollIntoView({ inline: "end", block: "nearest" });
}
/** On a phone the detail pane is a bottom sheet: a peek for a branch, open for a leaf. */
function placeSheet(cur) {
  const d = $("detail");
  if (!NARROW.matches) { d.classList.remove("peek", "full"); document.body.classList.remove("sheet-up", "sheet-peek"); return; }
  const leaf = cur && cur.leaf && V.path.length;
  if (leaf) V.sheet = "full";
  else if (V.sheet === "full" && V.sheetFor !== cur) V.sheet = "peek";
  V.sheetFor = cur;
  d.classList.toggle("peek", V.sheet === "peek");
  d.classList.toggle("full", V.sheet === "full");
  document.body.classList.toggle("sheet-up", V.sheet === "full");
  document.body.classList.toggle("sheet-peek", V.sheet === "peek");
}

// ---------- moving around ----------

async function select(path, opts = {}) {
  path = viewPath(V.section, path);
  if (disabledPath(V.section, path)) return;
  try { await ensure(path); } catch (e) { snack("warn", e.message, true); return; }
  V.path = path;
  V.folded = false;
  if (opts.focus) V.focus = true;
  render(opts);
}
function setSection(s, path) {
  if (s !== V.section) {
    V.paths[V.section] = V.path.slice();
    V.section = s;
    $("tree").innerHTML = "";
    LINKS.forEach((p) => p.remove());
    LINKS.clear();
  }
  V.root = sectionRoot(s);
  V.lastSel = null;
  $("sections").querySelectorAll(".seg").forEach((b) => b.toggleAttribute("aria-current", b.dataset.sec === s));
  $("tree").setAttribute("aria-label", s);
  return select(path || V.paths[s] || [], { fresh: true });
}
/** Search and links: open the tree along the path, column by column. */
async function openPath(section, path) {
  path = viewPath(section, path);
  if (disabledPath(section, path)) return;
  if (section !== V.section) await setSection(section, []);
  try { await ensure(path); } catch (e) { snack("warn", e.message, true); return; }
  let i = 0;
  while (i < path.length && V.path[i] === path[i]) i++;
  if (i < V.path.length) { V.path = path.slice(0, i); render(); }
  for (let k = i + 1; k <= path.length; k++) {
    V.path = path.slice(0, k);
    render({ detail: k === path.length });
    if (!still() && k < path.length) await new Promise((r) => setTimeout(r, 120));
  }
  V.focus = true;
  render({ redetail: true });
}

function onTreeClick(e) {
  const sortBtn = e.target.closest("[data-sort]");
  if (sortBtn) { sortMenu(sortBtn); return; }
  const row = e.target.closest(".row");
  if (!row || row.hasAttribute("aria-disabled")) return;
  const cols = [...$("tree").querySelectorAll(":scope > .col:not(.gone)")];
  const depth = cols.indexOf(row.closest(".col"));
  if (depth < 0) return;
  const path = V.path.slice(0, depth).concat(row.dataset.key);
  const same = path.join("\u0000") === V.path.join("\u0000");
  if (NARROW.matches && same) { V.sheet = "full"; placeSheet(current()); return; }
  // the open node again: fold its column to the right, or unfold it (the detail stays)
  if (same && row.hasAttribute("aria-expanded")) { V.folded = !V.folded; render({ detail: false }); return; }
  select(path);
}

function sortMenu(btn) {
  const col = btn.closest(".col");
  const n = col._node;
  const s = V.sort[n.id] || {};
  const items = [
    ["by", "size", "storage", "by size"], ["by", "name", "sort", "by name"], ["by", "used", "schedule", "by first cached"], ["by", "lastused", "history", "least recently used first"], ["by", "natural", "account_tree", "as listed"],
    null,
    ["filter", "part", "st_part", "only partly or not cached"], ["filter", "unused90", "history", "only not used in 90 days"],
    ["filter", "runs:mac", "laptop_mac", "only runs on Mac"], ["filter", "runs:pc", "desktop_windows", "only runs on the PC"], ["filter", "", "close", "no filter"],
  ];
  openMenu(btn, items.map((it) => it ? { glyph: it[2], label: it[3], checked: (s[it[0]] || (it[0] === "filter" ? "" : null)) === it[1], run: () => {
    const next = { ...s, [it[0]]: it[1] };
    if (!next.filter) delete next.filter;
    V.sort[n.id] = next;
    fillCol(col, true);
    const b = col.querySelector("[data-sort]");
    b.classList.toggle("on", !!(next.filter || (next.by && next.by !== "natural")));
    b.innerHTML = svg(next.filter ? "filter" : "sort");
    render({ detail: false });
  } } : null));
}

function openMenu(anchor, items) {
  closeMenu();
  const m = document.createElement("div");
  m.className = "menu";
  m.id = "menu";
  m.setAttribute("role", "menu");
  m.innerHTML = items.map((it, i) => it ? `<button role="menuitemcheckbox" aria-checked="${!!it.checked}" data-i="${i}">${svg(it.glyph)}<span>${esc(it.label)}</span></button>` : "<hr>").join("");
  document.body.appendChild(m);
  const r = anchor.getBoundingClientRect();
  const w = m.offsetWidth, h = m.offsetHeight;
  const x = Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8));
  const y = r.bottom + h + 8 > window.innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6;
  Object.assign(m.style, { left: `${x}px`, top: `${y}px` });
  m.style.setProperty("--ox", `${r.left + r.width / 2 - x}px`);
  m.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    closeMenu();
    items[Number(b.dataset.i)].run();
  };
  const first = m.querySelector("button");
  if (first) first.focus();
  setTimeout(() => document.addEventListener("pointerdown", menuAway, true), 0);
}
function menuAway(e) { const m = $("menu"); if (m && !m.contains(e.target)) closeMenu(); }
function closeMenu() { const m = $("menu"); if (m) m.remove(); document.removeEventListener("pointerdown", menuAway, true); }

// ======================================================================
// detail pane

const fact = (g, text, tip, cls = "") => `<div class="fact ${cls}" ${tip ? tipAttrs(tip) : ""}>${svg(g)}<span>${text}</span></div>`;
const sec = (title, glyph, body, aside = "", cls = "") => `<section class="d-sec ${cls}"><h2>${svg(glyph)}<span>${esc(title)}</span>${aside ? `<span class="aside">${aside}</span>` : ""}</h2>${body}</section>`;
/** A section that starts closed (long lists): the heading opens it. */
const fold = (title, glyph, body, aside = "") => `<details class="d-sec fold"><summary><h2>${svg(glyph)}<span>${esc(title)}</span>${aside ? `<span class="aside">${aside}</span>` : ""}${svg("expand", 'class="fold-chev"')}</h2></summary>${body}</details>`;
const ext = (url, label) => (url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${svg("open")}${esc(label)}</a>` : "");
function head(n, sub, where = "") {
  return `<header class="d-head"><span class="big">${svg(n.glyph)}</span><div><h1>${esc(n.repoId || n.name)}</h1>${sub ? `<p>${esc(sub)}</p>` : ""}${where ? `<div class="where">${where}</div>` : ""}</div></header>`;
}
const act = (name, glyph, label, cls = "") => `<button class="icon-btn ${cls}" data-do="${name}" ${tipAttrs(label)}>${svg(glyph)}</button>`;
function actions(n) {
  const a = [];
  if (n.type === "cache") {
    a.push(act("rescan", "refresh", "rescan now"), act("setup", "help", "how to use it"));
    if (n.key === "python") a.push(act("osv", "shield", "check every cached version for known vulnerabilities (OSV)"));
  }
  const local = n.path[0] === "local";
  if (["repo", "tag", "project", "version", "hfrepo", "rev"].includes(n.type)) {
    a.push(act("pin", "keep", n.pinned ? "pinned: kept (click to unpin)" : "pin: keep it (no deletes, out of Olah's LRU)", n.pinned ? "on" : ""));
    a.push(act("note", "edit_note", n.note ? "edit the note" : "add a note"));
  }
  if (n.path[0] === "containers" && ["repo", "tag"].includes(n.type)) a.push(act("copy", "inventory_2", "copy into local images (local/)"));
  if (["repo", "tag", "project", "version", "file", "hfrepo", "rev", "hffile"].includes(n.type)) a.push(act("delete", "del", local ? "delete (permanent)" : "delete", "danger"));
  return a.length ? `<div class="d-tools">${a.join("")}</div>` : "";
}
/** What the card's Download button gets: the missing part of what the entity was added with
 * (n.want: its last add), or of everything. null: nothing to get. */
const leftOf = (list, full = (f) => f.full) => list.reduce((s, f) => s + Math.max(0, (full(f) || 0) - (f.size || 0)), 0);
const globRe = (g) => new RegExp(`^${g.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".")}$`);
function getPlan(n) {
  const w = n.want || {};
  const again = !!n.want && w.only !== "index";        // a download was asked for before: this continues it
  const verb = (started) => (started || again ? "Continue downloading" : "Download");
  if (n.type === "platform" || n.type === "hffile") {
    if (n.state === "full") return null;
    return { label: verb(n.state === "part"), left: n.type === "platform" ? leftOf([n], (p) => p.offered) : leftOf([n]), note: n.name };
  }
  if (n.type === "tag") {
    const want = w.platforms || ["linux/amd64"];
    const todo = (n.children || []).filter((p) => p.state === "part" || (p.state !== "full" && want.some((x) => p.name === x || p.name.startsWith(`${x}/`))));
    if (!todo.length) return null;
    return { label: verb(todo.some((p) => p.state === "part")), left: leftOf(todo, (p) => p.offered), note: todo.map((p) => p.name).join(" + ") };
  }
  if (n.type === "project") {
    if (n.state !== "none") return null;
    const plat = { linux: "Linux x86_64", windows: "Windows", mac: "Mac arm64" }[w.platform || "linux"];
    return { label: "Download", left: null, note: `${(w.requirements || `${n.name}, the latest version`).split("\n").join(", ")} · with its dependencies · Python ${w.python || "3.12"} on ${plat}` };
  }
  if (n.type === "hfrepo" || n.type === "rev") {
    const rev = n.type === "rev" ? n : (n.children || []).find((r) => r.main) || (n.children || [])[0];
    if (!rev || !rev.children) return null;
    const inc = (w.include || []).map(globRe), exc = (w.exclude || []).map(globRe);
    const selected = w.files ? new Set(w.files) : null;
    const fits = (f) => selected ? selected.has(f.name) : (!inc.length || inc.some((r) => r.test(f.name))) && !exc.some((r) => r.test(f.name));
    const todo = rev.children.filter((f) => f.state !== "full" && fits(f));
    const rest = rev.children.filter((f) => f.state !== "full" && !fits(f));
    const filter = selected ? `${selected.size} selected` : [...(w.include || []), ...(w.exclude || []).map((x) => `not ${x}`)].join(" ");
    const files = (k, list) => (k <= 2 && list ? list.map((f) => f.name).join(", ") : `${k} file${k === 1 ? "" : "s"}`);
    if (!todo.length && !rest.length) return null;
    if (!todo.length) return { label: "Download the other files", left: leftOf(rest), note: `${files(rest.length)} beyond ${filter}`, all: true };
    const plan = { label: verb(todo.some((f) => f.state === "part")), left: leftOf(todo), note: `${files(todo.length, todo)}${filter ? ` · ${filter}` : ""}` };
    if (rest.length) plan.more = { label: "All files", left: leftOf([...todo, ...rest]) };
    return plan;
  }
  return null;
}
/** The card's Download block (hidden while a job for the entity runs or waits). */
function getSection(n) {
  if (V.section !== "tree" || n.path[0] === "local" || J.list.some((j) => (live(j) || j.state === "queued") && related(j.path, n.path))) return "";
  const g = getPlan(n);
  if (!g) return "";
  const size = (x) => (x ? ` · ${fmtSize(x)}` : "");
  return `<div class="d-get"><div class="d-actions">
      <button class="pbtn primary" data-do="get" ${g.all ? 'data-all="1"' : ""}>${svg("cloud_download")}${esc(g.label)}${size(g.left)}</button>
      ${g.more ? `<button class="pbtn" data-do="get" data-all="1">${svg("cloud_download")}${esc(g.more.label)}${size(g.more.left)}</button>` : ""}
    </div><div class="snip-note">${esc(g.note)}</div></div>`;
}
async function getEntity(path, all, btn) {
  btn.disabled = true;
  try {
    const j = await api("/api/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind: "download", path, all }) });
    snack("cloud_download", j.state === "queued" ? "queued" : "started");
    loadJobs();
  } catch (e) {
    btn.disabled = false;
    snack("warn", e.message, true);
  }
}
/** Last used, and by whom (Caddy's access log, read by the panel). */
function usedHtml(n) {
  const u = n.usage;
  if (!u || n.path.length < 2) return "";
  const sinceWords = u.since ? ` (counted since ${new Date(u.since).toLocaleDateString()})` : " (counting has just started)";
  if (!u.last) return `<div class="facts">${fact("history", `not used${sinceWords}`, "pulls, installs and downloads through the caches", "wide")}</div>`;
  const what = n.path[0] === "python" ? "installs" : n.path[0] === "hf" ? "downloads" : "pulls";
  const rows = u.clients.map((c) => `<div class="tr t-use"><span>${svg("desktop_windows")}</span><span class="ell" ${tipAttrs(c.ip)}>${esc(c.name || c.ip)}${c.name ? ` <small>${esc(c.ip)}</small>` : ""}</span>
      <span class="r">${c.n ? `${c.n} ${what} · ` : ""}${fmtAgo(c.last)}</span><button class="icon-btn sm" data-machine="${esc(c.ip)}" data-mname="${esc(c.name || "")}" ${tipAttrs("name this machine")}>${svg("edit_note")}</button></div>`).join("");
  return sec("Used", "history", `<div class="tbl">${rows}</div>`, `last ${fmtAgo(u.last)}${u.n ? ` · ${u.n} ${what}` : ""}`);
}
/** Details from online (fetched in the background; how old they are). */
function onlineHtml(n) {
  if (!n.details && !["repo", "tag", "project", "version", "hfrepo"].includes(n.type)) return "";
  const dd = n.details;
  const btn = `<button class="pbtn" data-do="details">${svg("refresh")}Refresh details</button>`;
  if (!dd) return ["repo", "project", "hfrepo"].includes(n.type) ? sec("Online", "open", `<div class="snip-note">No details fetched yet: they come within the hour.</div><div class="d-actions">${btn}</div>`) : "";
  const d = dd.data || {}, f = [];
  if (dd.error) f.push(fact("error", esc(dd.error), "", "errf wide"));
  if (d.missing) f.push(fact("info", "not found there (private, gated without a token, or renamed)", "", "wide"));
  if (d.desc && n.type !== "version") f.push(fact("info", esc(d.desc), "", "wide"));
  if (d.stars != null) f.push(fact("check_circle", `${d.stars} stars · ${fmtNum(d.pulls)} pulls`, "Docker Hub"));
  if (d.likes != null) f.push(fact("check_circle", `${d.likes} likes · ${fmtNum(d.downloads)} downloads a month`, "Hugging Face"));
  if (d.updated) f.push(fact("schedule", `changed upstream ${esc(d.updated)}`));
  if (d.latest) f.push(fact("tag", `latest ${esc(d.latest)}${d.released ? ` · ${esc(d.released)}` : ""}`, "PyPI", d.newer ? "warnf" : ""));
  if (d.newer && typeof d.newer === "object") {
    const pairs = Object.entries(d.newer).filter(([t]) => n.type !== "tag" || t === n.key);
    if (pairs.length) f.push(fact("upgrade", pairs.map(([a, b]) => `${esc(a)} → ${esc(b)}`).join(" · "), "newer tags of the same kind upstream", "warnf wide"));
  }
  if (d.moved) f.push(fact("upgrade", "main moved on upstream: Add downloads the new revision", "", "warnf wide"));
  return sec("Online", "open", `<div class="facts">${f.join("")}</div><div class="d-actions">${btn}${d.page ? ext(d.page, "page") : ""}</div>`, `fetched ${fmtAgo(dd.fetched)}`);
}
const fmtNum = (x) => (x == null ? "?" : x >= 1e9 ? `${(x / 1e9).toFixed(1)} B` : x >= 1e6 ? `${(x / 1e6).toFixed(1)} M` : x >= 1e3 ? `${(x / 1e3).toFixed(1)} K` : String(x));
const SEV = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"];
const secWords = (c) => SEV.filter((s) => c[s]).map((s) => `${c[s]} ${s.toLowerCase()}`).join(", ") || "none known";
const sevBadge = (s) => `<span class="sev sev-${(s || "unknown").toLowerCase()}">${esc((s || "unknown").toLowerCase())}</span>`;
/** Known vulnerabilities: OSV for a Python version, Trivy for an image (on request). */
function secHtml(n) {
  const s = n.security;
  if (!s) return "";
  if (s.osv) {
    const v = s.osv.vulns;
    if (!v.length) return `<div class="facts">${fact("shield", `no known vulnerabilities`, `OSV, checked ${fmtAgo(s.osv.checked)}`, "wide")}</div>`;
    return sec("Vulnerabilities", "shield", `<div class="tbl">${v.map((x) => `<div class="tr t-vuln">${sevBadge(x.severity)}<a href="https://osv.dev/vulnerability/${encodeURIComponent(x.id)}" target="_blank" rel="noopener">${esc(x.id)}</a>
        <span class="ell" ${tipAttrs(x.summary)}>${esc(x.summary || x.aliases.join(", "))}</span><span class="r">${x.fixed ? `fixed in ${esc(x.fixed)}` : "no fix yet"}</span></div>`).join("")}</div>`,
      `OSV · ${fmtAgo(s.osv.checked)}`);
  }
  if (n.path[0] === "python" && n.type === "version") return `<div class="facts">${fact("shield", s.osvChecked ? "not in the last OSV check" : "not checked against OSV yet", "", "wide")}</div>`;
  if (s.trivy) {
    const t = s.trivy;
    const full = n.type === "platform" ? n.state === "full" : (n.children || []).some((p) => p.state === "full");
    const btn = t.can && full ? `<button class="pbtn" data-do="scan">${svg("shield")}${t.scans.length ? "Scan again" : "Scan for vulnerabilities"}</button>` : "";
    if (!t.scans.length) return t.can && full ? sec("Security", "shield", `<div class="d-actions">${btn}</div><div class="snip-note">Trivy reads the image from this cache (nothing goes upstream).</div>`) : "";
    const body = t.scans.map((sc) => {
      const c = {};
      sc.vulns.forEach((v) => (c[v.severity] = (c[v.severity] || 0) + 1));
      const list = sc.vulns.slice(0, 60).map((x) => `<div class="tr t-vuln">${sevBadge(x.severity)}<span class="ell">${esc(x.id)}</span><span class="ell" ${tipAttrs(x.summary)}>${esc(x.pkg)} ${esc(x.installed)}</span><span class="r">${x.fixed ? `fixed in ${esc(x.fixed)}` : "no fix yet"}</span></div>`).join("");
      return `<div class="facts">${fact(sc.error ? "error" : "shield", sc.error ? esc(sc.error.split("\n").pop()) : `${esc(sc.platform)} · ${secWords(c)}`, `Trivy, ${fmtAgo(sc.scanned)}`, sc.error ? "errf wide" : "wide")}</div>${list ? fold(`${sc.platform}: ${sc.vulns.length} found`, "shield", `<div class="tbl">${list}</div>`) : ""}`;
    }).join("");
    return sec("Security", "shield", body + `<div class="d-actions">${btn}</div>`);
  }
  return "";
}
async function setMark(path, body, ok) {
  try {
    await jsonPost("/api/marks", "PUT", { path, ...body });
    snack("keep", ok);
  } catch (e) { snack("warn", e.message, true); }
}
function openNote(n) {
  dialog(`<div class="dlg-head">${svg("edit_note")}<b>Note · ${esc(n.repoId || n.name)}</b></div>
    <form id="nt" class="pform">
      <label class="field area">${svg("edit_note")}<textarea id="nt-text" rows="4" placeholder="what it is for, e.g. the OCR experiment">${esc(n.note || "")}</textarea></label>
      <div class="dlg-btns"><button type="button" class="pbtn" id="nt-no">Cancel</button><button class="pbtn primary">${svg("check")}Save</button></div>
    </form>`, (dlg) => {
    $("nt-text").focus();
    $("nt-no").onclick = () => dlg.close();
    $("nt").onsubmit = async (e) => { e.preventDefault(); dlg.close(); await setMark(n.path, { note: $("nt-text").value }, "note saved"); };
  });
}
async function nameMachine(ip, now) {
  const name = prompt(`A name for ${ip} (empty: its DNS name)`, now || "");
  if (name === null) return;
  try {
    await jsonPost(`/api/machines/${encodeURIComponent(ip)}`, "PUT", { name });
    snack("check", name ? `${ip} is ${name}` : `${ip}: its DNS name`);
    renderDetail(current(), { quietDetail: true });
  } catch (e) { snack("warn", e.message, true); }
}
function fetchedFacts(n) {
  return n.fetched ? [fact("cloud_download", `first cached ${fmtAgo(n.fetched)}`, new Date(n.fetched).toLocaleString())] : [];
}

let detailSeq = 0;
/** The tree's nodes are column rows; the detail needs the item with its details, so it is fetched. */
async function renderDetail(cur, how = {}) {
  const seq = ++detailSeq;
  let n = cur, html = "";
  try {
    if (V.section === "tree" && cur.type !== "root") {
      const item = await api(`/api/item?${qs(cur.path)}`);
      if (seq !== detailSeq) return;
      n = mkNode(cur.parent, item);
    }
    html = await detailHtml(n);
    if (seq !== detailSeq) return;
    if (V.section === "tree" && n.type !== "root") {
      // the actions in the header's corner, what is running on this node right under it
      const at = html.indexOf("</header>");
      const note = n.note ? `<div class="warnbox info note">${svg("edit_note")}<span>${esc(n.note)}</span></div>` : "";
      const under = note + (jobSection(n) || getSection(n)) + usedHtml(n);
      // what the cache holds first; what is known about it from outside after
      html = (at >= 0 ? html.slice(0, at) + actions(n) + "</header>" + under + html.slice(at + 9) : actions(n) + under + html) + secHtml(n) + onlineHtml(n);
    }
  } catch (e) {
    if (seq !== detailSeq) return;
    console.error(e);
    html = `<div class="warnbox err">${svg("error")}<span>${esc(e.message)}</span></div>`;
  }
  const d = $("detail");
  d.dataset.acc = n.acc;
  const keepScroll = how.quietDetail ? d.scrollTop : 0;
  const tabsOn = how.quietDetail ? [...d.querySelectorAll(".tabset")].map((t) => (t.querySelector('.tab[aria-selected="true"]') || {}).dataset?.tab) : [];
  d.innerHTML = `<div class="handle" id="handle" ${tipAttrs("drag or tap: more / less")}></div><div class="d-inner">${html}</div>`;
  d.querySelectorAll(".tabset").forEach((t, i) => {
    const want = tabsOn[i];
    if (want == null) return;
    t.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === want)));
    t.querySelectorAll(".tabpane").forEach((p) => (p.hidden = p.dataset.pane !== want));
  });
  d.scrollTop = keepScroll;
  d.querySelectorAll(".tabs").forEach(placeInk);
  if (n.type === "pgroup") wireGroupForm(d, n.raw);
  if (n.type === "account") wireAccountForm(d);
  if (n.type === "upstream") wireUpstreamForm(d, n.raw);
  if (n.type === "uadd") wireAddUpstream(d, "python", null);
  d.querySelectorAll("select[data-route]").forEach((sel) => (sel.onchange = () => setRoute(sel)));
  if (n.type === "rules") { const r = $("rules"); r.onchange = onRulesChange; r.onclick = onRulesClick; }
  paintLive();
  if (!still() && d.animate && !how.quietDetail) d.querySelector(".d-inner").animate([{ opacity: 0, transform: "translateX(18px)" }, { opacity: 1, transform: "none" }], { duration: 280, easing: easing("--glide") });
}

function detailHtml(n) {
  switch (n.type) {
    case "exports-root": return exportsOverviewHtml();
    case "export-bucket": return exportBucketHtml(n);
    case "root": return overviewHtml();
    case "cache": return cacheHtml(n);
    case "registry": case "index": case "org": return groupHtml(n);
    case "repo": return repoHtml(n);
    case "tag": return tagHtml(n);
    case "platform": return platformHtml(n);
    case "project": return projectHtml(n);
    case "version": return versionHtml(n);
    case "file": return fileHtml(n);
    case "hfrepo": return hfRepoHtml(n);
    case "rev": return revHtml(n);
    case "hffile": return hfFileHtml(n);
    case "accroot": return accOverviewHtml();
    case "account": return accountHtml(n);
    case "setroot": return setupOverviewHtml();
    case "setcache": return setupCacheHtml(n);
    case "setup": return setupHtml(n);
    case "jobsroot": case "jobgroup": return jobsOverviewHtml();
    case "job": return jobHtml(n);
    case "proxroot": return proxOverviewHtml();
    case "plist": return proxOverviewHtml();
    case "proxy": return proxyHtml(n);
    case "pgroups": return pgroupsHtml();
    case "pgroup": return pgroupHtml(n);
    case "rules": return rulesHtml(n);
    case "uproot": return upOverviewHtml();
    case "clroot": return cleanupOverviewHtml();
    case "clgroup": return `${head(n, n.raw.why)}<div class="facts">${fact("storage", `${fmtSize(n.raw.total)} in ${n.raw.count} items`)}</div>`;
    case "clitem": return cleanupItemHtml(n);
    case "uadd": return `${head(n, "A Python index (a work Nexus, a private PyPI) or a container registry, cached like the built-in ones.")}${upForm({ kind: "python" }, true)}`;
    case "ubuiltin": return upBuiltinHtml(n);
    case "ubuilt": return upBuiltHtml(n);
    case "upstream": return upstreamHtml(n);
  }
  return head(n);
}

const healthOf = (c) => c.health || { ok: true, check: "not checked yet" };
function cacheLine(c) {
  const i = c.info || {};
  return `${i.items ?? "?"} ${i.itemsWord || "items"}${i.files ? ` · ${i.files} files` : ""}`;
}
function overviewHtml() {
  const s = SUMMARY;
  const cards = s.caches.filter(c => c.key !== "local").map((c) => {
    const disabled = disabledPath("tree", [c.key]);
    if (c.key === "containers") c = imageTotals(c);
    const h = healthOf(c), i = c.info || {};
    const lru = i.limit ? `<div class="fill-row"><span class="fill"><i style="--w:${Math.min(100, c.size / i.limit * 100).toFixed(1)}%"></i></span><span>${fmtSize(c.size)} of ${fmtSize(i.limit)} LRU</span></div>` : "";
    return `<button class="ccard ${h.ok ? "" : "down"}" data-acc="${c.acc}" data-open="${esc(c.key)}" ${disabled ? "disabled" : ""}>
      <span class="top"><span class="g">${svg(c.glyph)}</span><b>${esc(c.name)}</b></span>
      <span class="big-n">${fmtSize(c.size)}</span>
      <span class="sub"><span>${esc(cacheLine(c))}</span>${i.last ? `<span ${tipAttrs("last fetched")}>${svg("cloud_download")}${esc(i.last.name)} · ${fmtAgo(i.last.t)}</span>` : ""}</span>
      ${lru}
      <span class="sub"><span class="dotx ${h.ok ? "" : "bad"}"></span><span>${disabled ? disabledReason : h.ok ? esc(h.check) : `not answering since ${fmtClock(h.since)}: ${esc(h.check)}`}</span></span>
    </button>`;
  }).join("");
  const disk = s.disk;
  return `${head({ glyph: "storage", name: "Cachemire" }, "Cached OCI images, Python packages, and Hugging Face models served locally.")}
    <div class="cards">${cards}</div>
    ${disk ? sec("Storage", "storage", `<div class="fill-row"><span class="fill"><i style="--w:${((1 - disk.free / disk.total) * 100).toFixed(1)}%"></i></span><span>${fmtSize(disk.free)} free of ${fmtSize(disk.total)}</span></div>`) : ""}
    ${sec("Scan", "refresh", `<div class="facts">${fact("schedule", s.scanning ? "scanning now…" : s.scanned ? `scanned ${fmtAgo(s.scanned)}${s.took ? ` in ${s.took.toFixed(1)} s` : ""}` : "not scanned yet", `every ${Math.round(s.every / 60)} min`)}${fact("account_tree", "local state only, no upstream calls")}</div><div class="d-actions"><button class="pbtn" data-do="rescan">${svg("refresh")}Rescan</button></div>`)}
    ${sec("Accounts", "key", `<div class="facts">${s.accounts.filter((a) => a.state !== "free").map((a) => fact(a.glyph, `${esc(a.name)} · not configured`, a.with)).join("")}</div>`)}`;
}
function cacheHtml(n) {
  if (n.key === "containers") n = imageTotals(n);
  const i = n.raw, h = healthOf(n);
  const f = [fact("storage", fmtSize(n.size), "size on disk"), fact("account_tree", esc(cacheLine(n))), fact("dns", esc(i.host), "where clients reach it")];
  f.push(h.ok ? fact("check_circle", esc(h.check), "health check", "wide") : fact("error", `not answering since ${fmtClock(h.since)}: ${esc(h.check)}`, "health check", "errf wide"));
  if (i.last) f.push(fact("cloud_download", `last fetched: ${esc(i.last.name)} · ${fmtAgo(i.last.t)}`, "", "wide"));
  const own = i.own ? `<div class="facts">${fact("info", "Deletion is permanent. Local images are not restored from an upstream.", "", "wide")}</div>` : "";
  const lru = i.limit ? sec("Olah LRU", "storage", `<div class="fill-row"><span class="fill"><i style="--w:${Math.min(100, n.size / i.limit * 100).toFixed(1)}%"></i></span><span>${fmtSize(n.size)} of ${fmtSize(i.limit)}</span></div><div class="snip-note">Least recently used files go first past the limit (olah/configs.toml).</div>`) : "";
  return `${head(n, i.desc)}<div class="facts">${f.join("")}</div>${own}${lru}${useIt(n)}`;
}
function groupHtml(n) {
  const r = n.raw;
  const where = [r.upstream ? ext(r.upstream, r.upstream.replace(/^https:\/\//, "")) : "", r.page ? ext(r.page, "web page") : "", n.type === "org" ? ext(`https://huggingface.co/${n.name}`, `huggingface.co/${n.name}`) : ""].join("");
  const count = (n.children || []).length;
  const f = [fact("storage", fmtSize(n.size), n.type === "registry" ? "blobs on disk (shared layers once)" : "on disk"), fact("account_tree", `${count} ${n.type === "index" ? "projects" : n.type === "org" ? "repos" : "repositories"}`)];
  if (r.files) f.push(fact("draft", `${r.files} files`));
  if (n.key === "ghcr.io") f.push(fact("info", "also serves lscr.io"));
  if (r.custom) f.push(fact("link", `custom upstream${r.enabled ? "" : " · turned off: clients get 404"} <button class="linkish" data-up="open" data-name="${esc(n.key)}">upstreams</button>`, "added in the panel", r.enabled ? "wide" : "warnf wide"));
  return `${head(n, n.type === "org" ? "organisation" : n.type === "index" ? `devpi mirror index root/${n.name}` : r.custom ? "pull-through by the panel" : "pull-through registry", where)}<div class="facts">${f.join("")}</div>${useIt(n)}`;
}

function regOf(n) { const c = cacheOf(n); return c.key === "local" ? "local" : n.path[1]; }
function hubPage(reg, name) {
  if (reg === "docker.io") return name.startsWith("library/") ? `https://hub.docker.com/_/${name.slice(8)}` : `https://hub.docker.com/r/${name}`;
  if (reg === "ghcr.io") { const [owner, ...rest] = name.split("/"); return `https://github.com/${owner}/${rest.join("/")}/pkgs/container/${rest[rest.length - 1]}`; }
  if (reg === "quay.io") return `https://quay.io/repository/${name}`;
  return "";
}
function repoHtml(n) {
  const reg = regOf(n);
  const page = hubPage(reg, n.name);
  const tags = n.children || [];
  const f = [fact("storage", fmtSize(n.size), "unique blobs across its tags"), fact("sell", `${tags.length} tags`), ...fetchedFacts(n)];
  if (n.raw.shared) f.push(fact("layers", `shares layers with ${n.raw.shared} other image${n.raw.shared > 1 ? "s" : ""}`));
  const chips = `<div class="tags">${tags.map((t) => `<button class="tagc link" data-goto="${esc(t.key)}">${svg("sell")}${esc(t.name)}${stateHtml(t)}</button>`).join("")}</div>`;
  return `${head(n, n.desc || (reg === "local" ? "local image" : `${reg} repository`), page ? ext(page, page.replace(/^https:\/\//, "").split("/").slice(0, 3).join("/")) : "")}
    <div class="facts">${f.join("")}</div>${sec("Tags", "sell", chips)}${tags[0] ? useIt(tags[0]) : ""}`;
}
function platsTable(t) {
  return `<div class="tbl">${(t.children || []).map((p) => `<div class="tr t-plat ${p.state === "none" ? "dim" : ""}" data-goto="${esc(p.key)}">
      <span>${svg(p.glyph)}</span><span class="ell">${esc(p.name)}${p.sub ? ` · os.version ${esc(p.sub)}` : ""}</span>
      <span>${runsHtml(p, p.offers)}</span><span class="r">${p.state === "none" ? (p.offered ? fmtSize(p.offered) : "—") : fmtSize(p.size)}</span><span class="${p.state === "full" ? "st-full" : "st-none"}" ${tipAttrs(p.state === "full" ? "cached" : p.state === "part" ? "partly cached" : "offered upstream, not cached")}>${svg("st_" + p.state)}</span></div>`).join("")}</div>`;
}
function imageSecs(img) {
  if (!img) return "";
  const total = img.history.reduce((s, h) => s + h[1], 0);
  const labels = Object.keys(img.labels).length ? sec("Labels", "sell", `<div class="tbl">${Object.entries(img.labels).map(([k, v]) => `<div class="tr t-kv"><span class="k">${esc(k)}</span><span class="v">${/^https?:/.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener">${esc(v)}</a>` : esc(v)}</span></div>`).join("")}</div>`) : "";
  const b = img.base || {};
  const baseChips = b.name
    ? `<span class="tagc acc">${svg("layers")}built on ${esc(b.name)}</span><span class="tagc">${svg(b.cached ? "st_full" : "st_none")}${b.cached ? "cached" : "not cached itself"}</span><span class="tagc">${svg("info")}${b.how === "label" ? "from the label" : "its layers start this one"}</span>`
    : `<span class="tagc">${svg("info")}unknown (the first layers match nothing cached)</span>`;
  const built = img.builtOn && img.builtOn.length ? `<div class="tags">${img.builtOn.map((r) => `<span class="tagc">${svg("deployed_code")}${esc(r)}</span>`).join("")}</div>` : "";
  const base = sec("Base image", "layers", `<div class="tags">${baseChips}</div>${built ? `<div class="snip-note">Images built on this one:</div>${built}` : ""}`);
  const hist = sec("Dockerfile", "layers", `<div class="tbl">${img.history.map(([c, s]) => layerRow(c, s, total)).join("")}</div>`, `${img.history.filter((h) => h[1] > 0).length} layers · ${fmtSize(total)}`);
  const rt = img.runtime;
  const rows = [["cmd", rt.cmd], ["entrypoint", rt.entrypoint], ["workdir", rt.workdir], ["user", rt.user], ["env", rt.env.join("\n")], ["ports", rt.ports.join(", ")], ["volumes", rt.volumes.join(", ")], ["healthcheck", rt.healthcheck], ["stop signal", rt.stopsignal]].filter(([, v]) => v);
  const runtime = sec("Runtime", "memory", `<div class="tbl">${rows.map(([k, v]) => `<div class="tr t-kv"><span class="k">${k}</span><span class="v" style="white-space:pre-wrap">${esc(v)}</span></div>`).join("")}</div>`);
  return hist + base + labels + runtime;
}
function layerRow(cmd, size, total) {
  const kw = cmd.split(" ")[0];
  const metaOnly = size === 0;
  return `<div class="tr t-layer ${metaOnly ? "meta" : ""}" data-toggle ${tipAttrs(metaOnly ? "metadata only: no layer" : "tap to see the whole command")}><span class="kw">${esc(kw)}</span><span class="ell cmd">${esc(cmd.slice(kw.length + 1))}</span><span class="r">${fmtSize(size)}</span>${metaOnly ? "" : `<span></span><span class="lbar"><i style="width:${Math.max(1, size / (total || 1) * 100).toFixed(1)}%"></i></span>`}</div>`;
}
function tagHtml(n) {
  const r = n.raw, img = r.image;
  const plats = n.children || [];
  const cached = plats.filter((p) => p.state === "full");
  const f = [fact("storage", `${fmtSize(n.size)} compressed`), fact("memory", `${cached.length} of ${plats.length} platforms cached`), ...fetchedFacts(n)];
  if (img && img.created) f.push(fact("schedule", `image created ${new Date(img.created).toLocaleDateString()}`, "config created"));
  if (r.digest) f.push(fact("commit", `<code>${esc(r.digest.slice(0, 19))}…</code>`, r.digest, "wide"));
  const also = r.alsoTags && r.alsoTags.length ? sec("Same digest", "sell", `<div class="tags">${r.alsoTags.map((t) => `<span class="tagc">${svg("sell")}${esc(t)}</span>`).join("")}</div>`) : "";
  const links = img ? ext(img.labels.url, "upstream page") + ext(img.labels.source, "source") : "";
  return `${head(n, `${n.parent.name}:${n.name}`, links)}<div class="facts">${f.join("")}</div>
    ${sec("Platforms", "memory", platsTable(n), `${cached.length} of ${plats.length} cached`)}
    ${useIt(n)}${also}${cached.length <= 1 ? imageSecs(img) : ""}`;
}
function platformHtml(n) {
  const t = n.parent;
  if (n.state === "none") {
    return `${head(n, `${t.parent.name}:${t.name}${n.sub ? " · os.version " + n.sub : ""}`)}
      <div class="warnbox info">${svg("st_none")}<span>Offered upstream, not cached. Only the platforms someone pulled are stored.</span></div>
      <div class="facts">${n.offered ? fact("storage", `${fmtSize(n.offered)} to download`) : ""}${fact("desktop_windows", `runs on: ${runsWords(n.offers)}`)}</div>
      ${imageSecs(n.raw.image)}`;
  }
  return `${head(n, `${t.parent.name}:${t.name}`)}<div class="facts">${fact("storage", fmtSize(n.size))}${fact("desktop_windows", `runs on: ${runsWords(n.state === "full" ? n.runs : n.offers)}`)}${n.state === "part" ? fact("st_part", "some layers are missing", "", "warnf") : ""}</div>
    ${useIt(t, true)}${imageSecs(n.raw.image)}`;
}

function projectHtml(n) {
  const r = n.raw;
  const versions = n.children || [];
  if (!versions.length) {
    return `${head(n, "requested from the mirror, no file cached", ext(`https://pypi.org/project/${n.name}/`, "pypi.org"))}<div class="warnbox info">${svg("st_none")}<span>Known to the mirror (asked for, or added here as index only), no file downloaded yet.</span></div>${useIt(n)}`;
  }
  const files = versions.reduce((s, v) => s + (v.n || (v.children || []).length), 0);
  const f = [fact("storage", fmtSize(n.size)), fact("tag", `${versions.length} versions · ${files} files`), fact("balance", esc(r.license || "—"), "licence", isNC(r.license) ? "nc" : "")];
  if (r.requiresPython) f.push(fact("data_object", `Python ${esc(r.requiresPython)}`, "Requires-Python"));
  if (r.author) f.push(fact("person", esc(r.author)));
  const urls = r.urls ? Object.entries(r.urls).map(([k, u]) => ext(u, k)).join("") : "";
  const page = n.path[1] === "pypi" ? ext(`https://pypi.org/project/${n.name}/`, "pypi.org") : "";
  return `${head(n, r.summary, page + urls)}<div class="facts">${f.join("")}</div>
    ${sec("Versions", "tag", `<div class="tags">${versions.map((v) => `<button class="tagc link" data-goto="${esc(v.key)}">${svg("tag")}${esc(v.name)}${runsHtml(v)}</button>`).join("")}</div>`)}
    ${useIt(n)}${depsSecs(r)}`;
}
function depsSecs(r) {
  let s = "";
  if (r.deps && r.deps.length) {
    const miss = r.deps.filter((d) => !d[1]).length;
    s += sec("Dependencies", "account_tree", `<div class="tbl">${r.deps.map(([d, ok]) => `<div class="tr t-dep ${ok ? "" : "dim"}"><span class="${ok ? "st-full" : "st-none"}" ${tipAttrs(ok ? "cached too" : "missing: not cached")}>${svg(ok ? "st_full" : "st_none")}</span><span class="ell" ${tipAttrs(d)}>${esc(d)}</span>${ok ? `<button data-search="${esc(d.split(/[<>=!~;[ ]/)[0])}" ${tipAttrs("find it")}>${svg("search")}</button>` : "<span></span>"}</div>`).join("")}</div>`,
      `${r.deps.length - miss} cached · ${miss} missing`);
  }
  if (r.neededBy && r.neededBy.length) s += sec("Needed by (cached)", "link", `<div class="tags">${r.neededBy.map((p) => `<button class="tagc link" data-search="${esc(p)}">${svg("package")}${esc(p)}</button>`).join("")}</div>`);
  return s;
}
function filesTable(files) {
  return `<div class="tbl">${files.map((c) => {
    const d = c.dist || {};
    return `<div class="tr t-file" data-goto="${esc(c.key)}"><span ${tipAttrs(d.kind === "sdist" ? "source: builds anywhere" : `${d.py} · ${d.abi}`)}>${svg(d.kind === "sdist" ? "data_object" : "draft")}</span>
      <span class="ell" ${tipAttrs(c.name)}>${esc(d.kind === "sdist" ? "source (sdist)" : `${d.py} · ${String(d.plat).replace(/\.manylinux.*$/, "")}`)}</span>${runsHtml(c)}<span class="r">${fmtSize(c.size)}</span></div>`;
  }).join("")}</div>`;
}
function versionHtml(n) {
  const r = n.raw, p = n.parent;
  const files = n.children || [];
  const f = [fact("storage", fmtSize(n.size)), fact("draft", `${files.length} files`), ...fetchedFacts(n), fact("dns", `root/${p.parent.name}`, "index it came from")];
  if (r.requiresPython) f.push(fact("data_object", `Python ${esc(r.requiresPython)}`, "Requires-Python"));
  if (r.license) f.push(fact("balance", esc(r.license), "licence"));
  const page = n.path[1] === "pypi" ? ext(`https://pypi.org/project/${p.name}/${n.name.split("+")[0]}/`, "pypi.org") : "";
  return `${head(n, `${p.name} ${n.name}${r.summary ? " · " + r.summary : ""}`, page)}<div class="facts">${f.join("")}</div>
    ${useIt(n)}${sec("Files", "draft", filesTable(files), "which machine each fits")}${depsSecs(r)}`;
}
function fileHtml(n) {
  const d = n.dist || {};
  const v = n.parent, p = v.parent, idx = p.parent;
  return `${head(n, `${p.name} ${v.name}`)}
    <div class="facts">${fact("data_object", d.kind === "sdist" ? "source distribution" : `Python ${esc(d.py)} · ABI ${esc(d.abi)}`)}${fact("memory", esc(d.plat), "platform tag")}
    ${fact("desktop_windows", n.runs.length ? `runs on: ${runsWords(n.runs)}` : "fits none of the configured machines", "", n.runs.length ? "" : "warnf")}
    ${fact("storage", fmtSize(n.size))}${n.fetched ? fact("cloud_download", `first cached ${fmtAgo(n.fetched)}`) : ""}${fact("dns", `root/${esc(idx.name)}`)}</div>
    ${n.runs.length ? "" : `<div class="warnbox">${svg("warn")}<span>No machine here has this platform: a cleanup candidate.</span></div>`}
    ${sec("Use it", "oslinux", snips([`pip download ${p.name}==${v.name} --no-deps --index-url ${PYPI}/root/${idx.name}/+simple/`]), "", "sec-use")}`;
}

function hfRepoHtml(n) {
  const r = n.raw;
  const revs = n.children || [];
  const rev = revs.find((x) => x.main) || revs[0];
  const pr = r.params;
  const f = [fact("apartment", esc(r.author || n.parent.name), "author / organisation")];
  if (r.task) f.push(fact("neurology", esc(r.task), "task (pipeline_tag)"));
  if (r.library) f.push(fact("data_object", esc(r.library), "library"));
  f.push(fact("balance", esc(r.license || "no licence given"), "licence", isNC(r.license) ? "nc" : ""));
  if (r.base) f.push(fact("layers", `base: ${esc(r.base)}`, "base_model"));
  if (pr && pr.total) f.push(fact("memory", `${esc(pr.total)} parameters · ${esc(pr.dtype)}`, `from ${pr.from}${r.arch ? " · " + r.arch : ""}`));
  else if (r.arch) f.push(fact("memory", esc(r.arch), "config.json"));
  if (pr && pr.weights) f.push(fact("storage", `≈ ${fmtSize(pr.weights * 1.2)} to load`, "weights + ~20 %, without context"));
  if (r.languages) f.push(fact("info", esc(r.languages), "languages", "wide"));
  if (r.arxiv && r.arxiv.length) f.push(fact("link", r.arxiv.map((a) => `arXiv ${esc(a)}`).join(", ")));
  if (r.created) f.push(fact("schedule", `created ${esc(r.created)}`));
  if (r.gated) f.push(fact("lock", "gated: needs a token whose account accepted the licence", "", "warnf wide"));
  f.push(...fetchedFacts(n));
  const files = (rev && rev.children) || [];
  const pickles = files.filter((c) => c.pickle && c.state === "full");
  const warn = pickles.length ? `<div class="warnbox">${svg("warn")}<span><b>Pickle files cached</b> (${pickles.map((p) => esc(p.name)).join(", ")}): loading them can run code. Prefer the safetensors file where the repo has one.</span></div>` : "";
  const nc = isNC(r.license) ? `<div class="warnbox err">${svg("balance")}<span>Licence ${esc(r.license)}: non-commercial use only.</span></div>` : "";
  const fill = rev ? `<div class="fill-row"><span class="fill"><i style="--w:${rev.total ? Math.max(1, rev.size / rev.total * 100).toFixed(1) : 0}%"></i></span><span>${rev.cached} of ${rev.count} files · ${fmtSize(rev.size)}${rev.total ? ` of ${fmtSize(rev.total)}` : ""}</span></div>` : "";
  const base = `https://huggingface.co/${r.kind === "datasets" ? "datasets/" : ""}${n.repoId}`;
  const card = r.card ? sec(r.kind === "datasets" ? "Dataset card" : "Model card", "draft", `<div class="md">${md(r.card, base)}</div>`, "README.md") : "";
  return `${head(n, r.task, ext(`https://huggingface.co/${r.kind === "datasets" ? "datasets/" : ""}${n.repoId}`, `huggingface.co/${n.repoId}`))}
    ${rev ? sec("Cached", "st_" + (rev.state || "none"), fill + `<div class="snip-note">revision ${esc(rev.name)}${rev.main ? " (main)" : ""}</div>`) : ""}
    ${warn}${nc}<div class="facts">${f.join("")}</div>${useIt(n)}${card}
    ${rev ? fold("Files", "draft", hfFiles(rev), `${rev.cached} of ${rev.count}`) : ""}`;
}
/** Markdown (a model card) as safe HTML: raw HTML is reduced to its text, images become links (a
 * card never loads anything from the internet), relative links point at the repo on the Hub. */
function md(src, base = "") {
  const url = (u) => {
    u = u.trim().replace(/^<|>$/g, "").split(/\s+/)[0];
    if (/^https?:\/\//i.test(u)) return u;
    if (/^(#|mailto:)/i.test(u) || !base || /^[a-z]+:/i.test(u)) return /^#|^mailto:/i.test(u) ? u : "";
    return `${base}/blob/main/${u.replace(/^\.?\//, "")}`;
  };
  const inline = (t) => {
    const keep = [];
    const hold = (h) => `\u0000${keep.push(h) - 1}\u0000`;
    t = t.replace(/`([^`]+)`/g, (_, c) => hold(`<code>${esc(c)}</code>`));
    t = t.replace(/!\[([^\]]*)\]\(([^)]*)\)/g, (_, a, u) => { const h = url(u); return h ? hold(`<a href="${esc(h)}" target="_blank" rel="noopener">${svg("draft")}${esc(a || "image")}</a>`) : esc(a); });
    t = t.replace(/\[([^\]]+)\]\(([^)]*)\)/g, (_, a, u) => { const h = url(u); return h ? hold(`<a href="${esc(h)}" target="_blank" rel="noopener">${esc(a)}</a>`) : a; });
    t = t.replace(/\bhttps?:\/\/[^\s<>()]+[^\s<>().,;:!?'"]/g, (u) => hold(`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`));
    t = esc(t)
      .replace(/\*\*([^*]+)\*\*|__([^_]+)__/g, (_, a, b) => `<b>${a || b}</b>`)
      .replace(/(^|[^\w*])\*([^*\s][^*]*)\*(?!\w)|(^|[^\w])_([^_\s][^_]*)_(?!\w)/g, (_, p1, a, p2, b) => `${p1 ?? p2}<i>${a ?? b}</i>`)
      .replace(/~~([^~]+)~~/g, "<s>$1</s>");
    return t.replace(/\u0000(\d+)\u0000/g, (_, i) => keep[Number(i)]);
  };
  // raw HTML goes, outside code (fences and backtick spans keep their text)
  const strip = (l) => l.split(/(`[^`]*`)/).map((x, k) => (k % 2 ? x : x.replace(/<br\s*\/?>/gi, " ").replace(/<\/?[a-z][^>]*>/gi, ""))).join("");
  let fence = null;
  const lines = String(src || "").replace(/\r\n?/g, "\n").replace(/<!--[\s\S]*?-->/g, "").split("\n").map((l) => {
    const f = l.match(/^\s*(```+|~~~+)/);
    if (f && (!fence || l.trim().startsWith(fence))) { fence = fence ? null : f[1]; return l; }
    return fence ? l : strip(l);
  });
  const out = [];
  const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    let m;
    if ((m = l.match(/^\s*(```+|~~~+)\s*([\w+-]*)/))) {
      const end = m[1];
      const code = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(end); i++) code.push(lines[i]);
      out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`);
      i++;
    } else if ((m = l.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/))) {
      const lv = Math.min(6, m[1].length + 2);
      out.push(`<h${lv}>${inline(m[2])}</h${lv}>`);
      i++;
    } else if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(l)) {
      out.push("<hr>");
      i++;
    } else if (l.includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
      const headc = cells(l);
      const rows = [];
      for (i += 2; i < lines.length && lines[i].includes("|") && lines[i].trim(); i++) rows.push(cells(lines[i]));
      out.push(`<div class="md-tbl"><table><thead><tr>${headc.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
    } else if (/^\s*>/.test(l)) {
      const q = [];
      for (; i < lines.length && /^\s*>/.test(lines[i]); i++) q.push(lines[i].replace(/^\s*>\s?/, ""));
      out.push(`<blockquote>${md(q.join("\n"), base)}</blockquote>`);
    } else if (/^\s*([-*+]|\d+[.)])\s+/.test(l)) {
      const items = [];
      const ordered = /^\s*\d/.test(l);
      const indent = l.match(/^\s*/)[0].length;
      for (; i < lines.length; i++) {
        const x = lines[i];
        const im = x.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
        if (im && im[1].length <= indent + 1) items.push([im[3]]);
        else if (x.trim() && (/^\s/.test(x) || !items.length)) items[items.length - 1].push(x.slice(Math.min(x.match(/^\s*/)[0].length, indent + 2)));
        else if (!x.trim() && i + 1 < lines.length && /^\s+\S|^\s*([-*+]|\d+[.)])\s/.test(lines[i + 1])) items[items.length - 1].push("");
        else break;
      }
      const tag = ordered ? "ol" : "ul";
      out.push(`<${tag}>${items.map((it) => `<li>${it.length > 1 ? md(it.join("\n"), base).replace(/^<p>([\s\S]*?)<\/p>/, "$1") : inline(it[0])}</li>`).join("")}</${tag}>`);
    } else if (!l.trim()) {
      i++;
    } else {
      const para = [];
      for (; i < lines.length && lines[i].trim() && !/^\s*(```|~~~|#{1,6}\s|>|([-*+]|\d+[.)])\s)/.test(lines[i]) && !(lines[i].includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])); i++) para.push(lines[i].trim());
      if (!para.length) { out.push(`<p>${inline(l.trim())}</p>`); i++; continue; }
      out.push(`<p>${para.map(inline).join(" ")}</p>`);
    }
  }
  return out.join("");
}
function hfFiles(rev) {
  const files = rev.children || [];
  const button = (mode, label, glyph) => `<button class="pbtn" data-do="hf-files" data-rev="${esc(rev.key)}" data-mode="${mode}">${svg(glyph)}${label}</button>`;
  return `<div class="d-actions">
    ${files.some((f) => f.state !== "full") ? button("download", "Choose files to download", "cloud_download") : ""}
    ${files.some((f) => f.state !== "none") ? button("delete", "Choose files to delete", "del") : ""}
    ${SUMMARY && SUMMARY.exportEnabled && files.some((f) => f.state === "full") ? `<button class="pbtn primary" data-do="hf-export" data-rev="${esc(rev.key)}">${svg("storage")}Export to S3</button>` : ""}
    </div><div class="tbl">${files.map((c) => `<div class="tr t-file ${c.state === "none" ? "dim" : ""}" data-goto="${esc(c.key)}" data-rev="${esc(rev.key)}">
    <span class="${c.state === "full" ? "st-full" : "st-none"}" ${tipAttrs(c.state === "full" ? "cached" : c.state === "part" ? `partly: ${fmtSize(c.size)}` : "listed, not fetched")}>${svg("st_" + c.state)}</span>
    <span class="ell" ${tipAttrs(c.name)}>${esc(c.name)}</span>
    <span>${c.pickle ? `<span class="pickle" ${tipAttrs("pickle: can run code when loaded")}>${svg("warn")}</span>` : /\.(safetensors|gguf|onnx)$/.test(c.name) ? `<span class="safe" ${tipAttrs("safe format")}>${svg("shield")}</span>` : ""}</span>
    <span class="r">${fmtSize(c.full)}</span></div>`).join("")}</div>`;
}
function revHtml(n) {
  const repo = n.parent;
  return `${head(n, `${repo.repoId} @ ${n.raw.rev}`)}
    ${sec("Cached", "st_" + (n.state || "none"), `<div class="fill-row"><span class="fill"><i style="--w:${n.total ? Math.max(1, n.size / n.total * 100).toFixed(1) : 0}%"></i></span><span>${n.cached} of ${n.count} files · ${fmtSize(n.size)}${n.total ? ` of ${fmtSize(n.total)}` : ""}</span></div>`)}
    ${sec("Files", "draft", hfFiles(n))}${useIt(repo, false, n.raw.rev)}`;
}
function hfFileCommands(endpoint, repo, revision, kind, filename) {
  const sh = (s) => "'" + s.split("'").join(`'"'"'`) + "'";
  const py = JSON.stringify;
  const type = kind === "datasets" ? "dataset" : "model";
  return [`HF_ENDPOINT=${sh(endpoint)} hf download --repo-type ${type} --revision ${sh(revision)} -- ${sh(repo)} ${sh(filename)}`,
    `from huggingface_hub import hf_hub_download\nprint(hf_hub_download(repo_id=${py(repo)}, filename=${py(filename)}, revision=${py(revision)}, repo_type=${py(type)}, endpoint=${py(endpoint)}))`];
}
function hfFileHtml(n) {
  const rev = n.parent, repo = rev.parent;
  const f = [fact("storage", fmtSize(n.full)), fact("st_" + n.state, n.state === "full" ? "cached" : n.state === "part" ? `partly: ${fmtSize(n.size)} here` : "listed, not fetched")];
  return `${head(n, `${repo.repoId} @ ${rev.name}`)}
    ${n.pickle ? `<div class="warnbox">${svg("warn")}<span>Pickle format: loading it with torch.load can run code from the file.</span></div>` : /\.(safetensors|gguf|onnx)$/.test(n.name) ? `<div class="warnbox info">${svg("shield")}<span>Safe format: data only.</span></div>` : ""}
    <div class="facts">${f.join("")}${fetchedFacts(n).join("")}</div>
    ${sec("Use it", "oslinux", snips(hfFileCommands(HF, repo.repoId, n.raw.revision, n.raw.kind, n.name)), "", "sec-use")}`;
}
let EXPORTS = [];
const externalS3 = () => SUMMARY?.exportMode === "s3";
const exportKey = e => externalS3() ? e.manifest.export_id : e.bucket;
const externalLocation = m => `s3://${m.remote_bucket}/${m.prefix}`;
const sharedAccess = "Shared read-only credentials are provided externally. The panel does not issue, rotate, or revoke them.";
async function loadExports() {
  if (!SUMMARY || !SUMMARY.exportEnabled) { EXPORTS = []; return; }
  try { EXPORTS = await api("/api/exports"); } catch { EXPORTS = []; }
}
function exportsRoot() {
  const root = mkNode(null, { key: "", type: "exports-root", name: "S3 exports", glyph: "storage", leaf: false });
  root.children = (EXPORTS || []).map((e) => {
    const m = e.manifest || {};
    const files = m.files || [];
    const total = files.reduce((a, f) => a + (f.size || 0), 0);
    return mkNode(root, { key: exportKey(e), type: "export-bucket", name: externalS3() ? `${m.export_id} · ${externalLocation(m)}` : e.bucket, glyph: "storage", size: total, count: files.length, leaf: true, raw: e });
  });
  return root;
}
function exportsOverviewHtml() {
  return `${head({ name: "S3 Exports", glyph: "storage" }, SUMMARY && SUMMARY.s3Endpoint ? SUMMARY.s3Endpoint : "Model volumes")}
    <div class="d-actions"><button class="pbtn" data-do="ex-refresh">${svg("refresh")}Refresh</button>${externalS3() ? "" : `<button class="pbtn" data-do="ex-scan">Check native exports</button>`}</div>
    <div class="facts">${fact("storage", `${EXPORTS.length} ${externalS3() ? "export" : "bucket"}${EXPORTS.length === 1 ? "" : "s"}`)}</div>
    ${externalS3() ? `<p class="dim">${sharedAccess}</p>` : ""}
    <p class="dim">Export a Hugging Face model revision from Tree → Hugging Face to publish a read-only S3 model volume.</p>`;
}
async function openNativeScan() {
  try {
    const rows = await api("/api/exports/native/scan");
    dialog(`<div class="dlg-head"><b>Native export health</b></div><p>Repair revokes access and removes the broken export. It does not rebuild source files.</p>
      ${rows.map((r, i) => `<p>${esc(r.bucket)} · ${esc(r.status)} ${["missing", "corrupt"].includes(r.status) ? `<button class="pbtn danger" data-repair="${i}">Repair…</button>` : ""}</p>`).join("") || "No exports"}
      <button class="pbtn" id="scan-close">Close</button>`, dlg => {
      $("scan-close").onclick = () => dlg.close();
      dlg.querySelectorAll("[data-repair]").forEach(button => button.onclick = async () => {
        const row = rows[Number(button.dataset.repair)];
        if (prompt(`Type ${row.bucket} to revoke and remove this export`) !== row.bucket) return;
        try {
          await jsonPost("/api/exports/native/repair", "POST", {...row, confirm: row.bucket});
          dlg.close(); await loadExports(); V.root = ROOTS.exports = exportsRoot(); render({quiet: true});
        } catch (e) { snack("warn", e.message, true); }
      });
    });
  } catch (e) { snack("warn", e.message, true); }
}
function exportBucketHtml(n) {
  const e = (EXPORTS || []).find((x) => exportKey(x) === n.key) || n.raw || {};
  const m = e.manifest || {}, files = m.files || [];
  const total = files.reduce((a, f) => a + (f.size || 0), 0);
  const ep = (SUMMARY && SUMMARY.s3Endpoint) || `${location.origin}/s3`;
  return `${head(n, `commit ${m.commit_sha || m.export_id || "—"}`)}
    <div class="d-actions">
      <button class="pbtn" data-do="ex-refresh">${svg("refresh")}Scan</button>
      ${externalS3() ? "" : `<button class="pbtn primary" data-do="ex-reissue" data-bucket="${esc(n.key)}">${svg("key")}Reissue keys</button>
      <button class="pbtn" data-do="ex-revoke" data-bucket="${esc(n.key)}">${svg("shield")}Revoke</button>`}
      <button class="pbtn" data-do="ex-delete" data-bucket="${esc(n.key)}">${svg("del")}Delete</button>
    </div>
    <div class="facts">
      ${fact("storage", fmtSize(total))}
      ${fact("draft", `${files.length} file${files.length === 1 ? "" : "s"}`)}
      ${fact("link", esc(externalS3() ? externalLocation(m) : ep))}
    </div>
    ${externalS3() ? `<p class="dim">${sharedAccess}</p>` : ""}
    ${sec("Files", "draft", `<div class="tbl">${files.map((f) => `<div class="tr t-file"><span class="st-full">${svg("st_full")}</span><span class="ell">${esc(f.path)}</span><span></span><span class="r">${fmtSize(f.size)}</span></div>`).join("")}</div>`)}`;
}
function hfExportOptions(node) {
  const files = (node && node.children) || [];
  const opts = [["all", "All cached files (full snapshot)"]];
  const seen = new Set(["all"]);
  for (const f of files) {
    if (f.state !== "full") continue;
    const name = f.name || "";
    if (/\.gguf$/i.test(name)) {
      const m = name.match(/([A-Za-z0-9]+_[A-Za-z0-9_]+)(?:-\d+-of-\d+)?\.gguf$/i);
      const q = m ? m[1] : name.replace(/\.gguf$/i, "");
      const val = `quant:${q}`;
      if (!seen.has(val)) { seen.add(val); opts.push([val, `GGUF · ${q} (${fmtSize(f.full || f.size)})`]); }
    }
  }
  if (files.some((f) => f.state === "full" && /\.safetensors$/i.test(f.name || ""))) {
    opts.push(["safetensors", "Safetensors (index + shards + config)"]);
  }
  return opts;
}
function openHfExport(node, rev) {
  if (!SUMMARY || !SUMMARY.exportEnabled) return;
  const repoId = node.repoId || (node.parent && node.parent.repoId) || node.name || "model";
  const revId = rev || (node.raw && node.raw.rev) || "main";
  const defaultBucket = `${repoId.toLowerCase().replace(/[^a-z0-9-]+/g, "-")}-${String(revId).slice(0, 8)}`;
  const opts = hfExportOptions(node);
  dialog(`<div class="dlg-head">${svg("storage")}<b>Export to S3 · ${esc(repoId)}</b></div>
    <form id="ex-f" class="pform">
      <label class="field">${svg("draft")}<select id="ex-sel">${opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</select></label>
      ${externalS3() ? `<p class="dim">Destination: configured external S3 bucket. ${sharedAccess}</p>` : `<label class="field">${svg("storage")}<input id="ex-bkt" value="${esc(defaultBucket)}" placeholder="bucket name" required></label>`}
      <div id="ex-plan" class="dim" style="font-size:12px;white-space:pre-wrap">Planning…</div>
      <div class="dlg-btns" id="ex-btns">
        <button type="button" class="pbtn" id="ex-no">Cancel</button>
        <button type="submit" class="pbtn primary" id="ex-go" disabled>${svg("check")}Export</button>
      </div>
    </form>`, (dlg) => {
    const out = $("ex-plan"), go = $("ex-go"), sel = $("ex-sel"), btns = $("ex-btns");
    $("ex-no").onclick = () => dlg.close();
    async function runPlan() {
      go.disabled = true;
      out.textContent = "Planning…";
      try {
        const plan = await jsonPost("/api/exports/plan", "POST", { kind: node.raw?.kind || "models", model: repoId, revision: revId, selection: sel.value });
        const miss = plan.missing_files && plan.missing_files.length ? `\nMissing: ${plan.missing_files.join(", ")}` : "";
        out.textContent = `Commit: ${plan.commit_sha}\nFiles: ${plan.files.length} · ${fmtSize(plan.total_size)}${miss}`;
        go.disabled = !plan.files.length || Boolean(plan.missing_files && plan.missing_files.length);
      } catch (err) {
        out.textContent = `Plan failed: ${err.message || err}`;
      }
    }
    sel.onchange = runPlan;
    runPlan();
    $("ex-f").onsubmit = async (e) => {
      e.preventDefault();
      go.disabled = true;
      out.textContent = "Queuing export job…";
      try {
        const res = await jsonPost("/api/exports", "POST", {
          kind: node.raw?.kind || "models", model: repoId,
          revision: revId,
          selection: sel.value,
          ...(externalS3() ? {} : { bucket: $("ex-bkt").value.trim() }),
          async: true,
        });
        const target = res.manifest || res;
        const externalResult = [res.job_id != null ? `Export queued (job #${res.job_id}). Track progress in Jobs.` : "Export created.", target.export_id, target.remote_bucket && target.prefix && externalLocation(target), sharedAccess].filter(Boolean).join("\n");
        out.textContent = externalS3() ? externalResult : `Export queued (job #${res.job_id}) for bucket "${res.bucket}".\nTrack progress in Jobs; manage keys in the Exports tab once done.`;
        btns.innerHTML = `<button type="button" class="pbtn primary" id="ex-ok">${svg("check")}OK</button>`;
        $("ex-ok").onclick = () => dlg.close();
        snack("check", externalS3() ? (res.job_id != null ? `export job #${res.job_id} queued` : "export created") : `export queued: ${res.bucket}`);
      } catch (err) {
        out.textContent = `Export failed: ${err.message || err}`;
        snack("warn", err.message || String(err), true);
        go.disabled = false;
      }
    };
  });
}

// ---------- "Use it": tabs per tool, every snippet with a copy button ----------

let LOCAL_REG = "localhost:5001";
let REG = "localhost:5000", PYPI = "http://localhost:3141", HF = "http://localhost:8090";
function applyPublicUrls(s) {
  if (!s) return;
  if (s.publicLocalRegistryHost) LOCAL_REG = s.publicLocalRegistryHost;
  if (s.publicRegistryHost) REG = s.publicRegistryHost;
  if (s.publicPypiUrl) PYPI = s.publicPypiUrl;
  if (s.publicHfUrl) HF = s.publicHfUrl;
}
function snips(lines, note = "") {
  return `<div class="snips">${lines.map((l) => `<div class="snip"><pre>${esc(l)}</pre><button class="icon-btn" data-copy="${esc(l)}" ${tipAttrs("copy")}>${svg("copy")}</button></div>`).join("")}${note ? `<p class="snip-note">${note}</p>` : ""}</div>`;
}
let tabSeq = 0;
function tabs(list) {
  const id = `tabs${++tabSeq}`;
  return `<div class="tabset" id="${id}"><div class="tabs" role="tablist">${list.map(([label], i) => `<button class="tab" role="tab" aria-selected="${i === 0}" data-tab="${i}">${esc(label)}</button>`).join("")}<span class="ink"></span></div>
    ${list.map(([, lines, note], i) => `<div class="tabpane" data-pane="${i}" ${i ? "hidden" : ""}>${snips(lines, note)}</div>`).join("")}</div>`;
}
function placeInk(t) {
  const on = t.querySelector('.tab[aria-selected="true"]');
  const ink = t.querySelector(".ink");
  if (!on || !ink) return;
  ink.style.width = `${on.offsetWidth - 16}px`;
  ink.style.transform = `translateX(${on.offsetLeft + 8}px)`;
}
function useIt(n, byDigest = false, rev = null) {
  const c = cacheOf(n);
  if (!c) return "";
  let list = [];
  if (c.key === "containers" || c.key === "local") {
    let repo = null, tag = null;
    if (n.type === "tag") { repo = n.parent; tag = n; } else if (n.type === "repo") { repo = n; tag = (n.children || [])[0]; }
    if (!repo || !tag) {
      if (n.type === "registry") list = [["docker pull", [`docker pull ${REG}/${n.name === "docker.io" ? "" : n.name + "/"}<image>:<tag>`], `Instead of ${n.raw.custom ? (n.raw.upstream || "").replace(/^https?:\/\//, "") : n.name}/… pull ${esc(REG)}/${n.name === "docker.io" ? "" : esc(n.name) + "/"}…`]];
      else if (c.key === "containers") list = [["daemon.json", [`{ "registry-mirrors": ["http://${REG}"] }`], "Docker Hub only; other registries: name the cache in the image (Setup)."]];
      else      list = [["pull", [`docker pull ${LOCAL_REG}/local/<image>:<tag>`]], ["push", [`docker login ${LOCAL_REG}`, `docker push ${LOCAL_REG}/local/<image>:<tag>`]]];
    } else if (c.key === "local") {
      const ref = `${LOCAL_REG}/${repo.name}:${tag.name}`;
      list = [["docker pull", [`docker pull ${ref}`]], ["push", [`docker login ${LOCAL_REG}`, `docker build -t ${ref} .`, `docker push ${ref}`]], ["Compose", [`image: ${ref}`]]];
    } else {
      const reg = regOf(repo);
      const source = `${REG}/${reg === "docker.io" ? "" : reg + "/"}${repo.name}`;
      const ref = `${source}:${tag.name}`;
      const pull = [`docker pull ${ref}`];
      if (reg === "docker.io") pull.push(`docker pull ${repo.name.replace(/^library\//, "")}:${tag.name}   # with the configured mirror set`);
      const digest = (tag.raw && tag.raw.digest) || "sha256:…";
      list = [["docker pull", pull], ["Compose", [`image: ${ref}`]], ["Dockerfile", [`FROM ${ref}`]], ["by digest", [`docker pull ${source}@${digest}`], "Pinned: the same bytes every time."]];
      if (byDigest) list.unshift(list.pop());
    }
  } else if (c.key === "python") {
    const idx = n.type === "index" ? n.name : n.path[1] || "pypi";
    const proj = n.type === "project" ? n : n.type === "version" ? n.parent : null;
    const spec = proj ? (n.type === "version" ? `${proj.name}==${n.name}` : proj.name) : "<package>";
    const url = `${PYPI}/root/${idx}/+simple/`;
    const torch = idx.startsWith("pytorch");
    const pyproject = torch
      ? `[[tool.uv.index]]\nname = "${idx}"\nurl = "${url}"\nexplicit = true\n\n[tool.uv.sources]\n${proj ? proj.name : "torch"} = { index = "${idx}" }`
      : `[[tool.uv.index]]\nurl = "${url}"\ndefault = true`;
    list = [
      ["uv", [torch ? `uv add ${spec} --index ${idx}=${url}` : `uv add ${spec} --default-index ${url}`, `uv pip install ${spec} --index-url ${url}`]],
      ["pip", [`pip install ${spec} --index-url ${url}`]],
      ["requirements.txt", [`--index-url ${url}\n${spec}`]],
      ["pyproject.toml", [pyproject], "A lock file records the index URL: a project locked against the cache needs the cache to install."],
      ["Poetry", [`poetry source add --priority=${torch ? "explicit" : "primary"} ${idx} ${url}`, `poetry add ${spec}${torch ? ` --source ${idx}` : ""}`]],
      ["Dockerfile", [`ENV UV_DEFAULT_INDEX=${url}\nRUN uv pip install --system ${spec}`]],
    ];
  } else if (c.key === "hf") {
    const repo = n.type === "hfrepo" ? n : null;
    const id = repo ? repo.repoId : "<org>/<repo>";
    const lib = repo && repo.raw.library;
    const ds = repo && repo.raw.kind === "datasets";
    const revArg = rev ? ` --revision ${rev.slice(0, 12)}` : "";
    const first = repo && ((repo.children || [])[0] || {}).children ? ((repo.children[0].children.find((f) => f.state === "full") || {}).name || "config.json") : "config.json";
    const py = lib === "transformers" && !ds
      ? `import os\nos.environ["HF_ENDPOINT"] = "${HF}"\nfrom transformers import AutoModel\nmodel = AutoModel.from_pretrained("${id}")`
      : `import os\nos.environ["HF_ENDPOINT"] = "${HF}"\nfrom huggingface_hub import hf_hub_download\nhf_hub_download("${id}", "${first}"${ds ? ', repo_type="dataset"' : ""}${rev ? `, revision="${rev.slice(0, 12)}"` : ""})`;
    list = [
      ["hf CLI", [`HF_ENDPOINT=${HF} hf download ${id}${ds ? " --repo-type dataset" : ""}${revArg}`, `$env:HF_ENDPOINT="${HF}"; hf download ${id}${ds ? " --repo-type dataset" : ""}${revArg}`], "Without a filename, hf download requests the repository snapshot through the mirror."],
      ["Python", [py]],
      ["container", [`environment:\n  HF_ENDPOINT: ${HF}`]],
    ];
    if (repo && repo.raw.gated) list.push(["gated", ["HF_TOKEN=…"], "Gated: accept the licence on huggingface.co with the account whose token Olah gets (Accounts)."]);
  }
  return list.length ? sec("Use it", "oslinux", tabs(list), "", "sec-use") : "";
}

// ---------- accounts and setup ----------

function accOverviewHtml() {
  return `${head({ glyph: "key", name: "Accounts" }, "Logins that raise rate limits or unlock gated content. Typed in here, stored encrypted, never shown again.")}
    <div class="facts">${SUMMARY.accounts.map((a) => { const d = accDot(a); return fact(a.state === "free" ? "check_circle" : d === "bad" ? "error" : "key", `${esc(a.name)} · ${esc(accWords(a))}`, "", d === "bad" ? "errf" : ""); }).join("")}</div>`;
}
function accountHtml(n) {
  const a = n.raw;
  if (a.state === "free") return `${head(n, "Fine anonymously")}<div class="warnbox info">${svg("check_circle")}<span>No account needed.</span></div>`;
  const set = a.state === "set";
  const hub = a.key === "dockerhub" ? sec("Pull allowance", "swap_vert", `<div class="d-actions"><button class="pbtn" data-do="hub-check">${svg("refresh")}Check the pull allowance</button></div><div class="fact wide" id="hub-allowance">${svg("info")}<span>Asks Docker Hub (online) how many pulls are left${set ? " for this account" : " for this IP (anonymous)"}.</span></div>`) : "";
  const state = set ? `<div class="facts">${fact(a.ok === false ? "error" : a.ok ? "check_circle" : "info", esc(a.note || "stored"), a.checked ? `checked ${new Date(a.checked).toLocaleString()}` : "", a.ok === false ? "errf wide" : "wide")}</div>` : "";
  const form = `<form id="acc" class="pform" data-key="${esc(a.key)}">
      ${a.user ? `<label class="field">${svg("person")}<input id="acc-user" placeholder="user name" autocomplete="off" spellcheck="false" value="${esc(a.account || "")}"></label>` : ""}
      <label class="field">${svg("lock")}<input id="acc-token" type="password" placeholder="${set ? "token set: type to replace it" : "token"}" autocomplete="new-password"></label>
      <div class="snip-note">Use ${esc(a.token)}. It is checked online, stored encrypted and never shown again.</div>
      <div class="warnbox err" id="acc-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns">${set ? `<button type="button" class="pbtn danger" data-do="acc-remove">${svg("del")}Remove</button><button type="button" class="pbtn" data-do="acc-check">${svg("refresh")}Check again</button><span class="spacer"></span>` : ""}<button class="pbtn primary">${svg("check")}${set ? "Save" : "Save and check"}</button></div>
    </form>`;
  return `${head(n, set ? `logged in${a.account ? ` as ${a.account}` : ""}` : "not configured", ext(a.link, "create a token"))}
    ${state}
    ${sec(set ? "Change the login" : "Log in", "key", form)}
    ${hub}
    <div class="tbl">${[["without", a.without], ["with one", a.with], ["wired as", a.wire]].map(([k, v]) => `<div class="tr t-kv"><span class="k">${k}</span><span class="v" style="font-family:var(--font)">${esc(v)}</span></div>`).join("")}</div>`;
}
/** A saved, checked or removed login: fresh accounts everywhere, the page kept. */
async function accountDo(url, method, body, ok) {
  const box = $("acc-err");
  try {
    const r = await api(url, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
    if (box) box.hidden = true;
    SUMMARY.accounts = r.accounts;
    const res = r.result || {};
    snack(res.ok === false ? "warn" : "check", [ok, res.ok === false ? res.note : "", res.restart].filter(Boolean).join(" · "), res.ok === false);
    ROOTS.accounts = accountsRoot();
    if (V.section === "accounts") { V.root = ROOTS.accounts; render({ quiet: true, detail: false }); renderDetail(current(), { quietDetail: true }); }
  } catch (e) {
    if (box) { box.hidden = false; box.querySelector("span").textContent = e.message; } else snack("warn", e.message, true);
  }
}
function wireAccountForm(d) {
  const f = d.querySelector("#acc");
  if (!f) return;
  f.onsubmit = (e) => {
    e.preventDefault();
    const btn = f.querySelector("button.primary");
    btn.disabled = true;
    const user = f.querySelector("#acc-user");
    accountDo(`/api/accounts/${f.dataset.key}`, "PUT", { user: user ? user.value : "", token: f.querySelector("#acc-token").value }, "saved")
      .finally(() => (btn.disabled = false));
  };
}
function setupOverviewHtml() {
  return `${head({ glyph: "help", name: "Setup" }, "How to point a machine or a project at the caches.")}${commonNotes()}`;
}
function commonNotes() {
  return sec("Good to know", "info", `<div class="tbl">${[
    ["endpoints", "Use the addresses configured for this installation."],
    ["certificates and login", "Use the trust settings and credentials required by the registry."],
    ["first mirror pull", "The mirror needs access to its upstream on a cache miss."],
  ].map(([k, v]) => `<div class="tr t-kv"><span class="k">${k}</span><span class="v" style="font-family:var(--font)">${esc(v)}</span></div>`).join("")}</div>`);
}
function setupCacheHtml(n) {
  const c = n.key === "local" ? TREE.children?.find(x => x.key === "containers")?.localBranch : TREE.children?.find(x => x.key === n.key);
  return `${head(n, `${(n.children || []).length} ways in`)}${c ? useIt(c) : ""}${commonNotes()}`;
}
function setupHtml(n) {
  const k = `${n.parent.key}/${n.key}`;
  const S = {
    "containers/docker": [["Linux", ['sudo tee /etc/docker/daemon.json <<<\'{ "registry-mirrors": ["http://localhost:5000"] }\'', "sudo systemctl restart docker"]], ["Docker Desktop", ['{ "registry-mirrors": ["http://localhost:5000"] }'], "Settings → Docker Engine, paste, Apply & restart. If the cache is down Docker falls back to Docker Hub."]],
    "containers/names": [["rule", ["ghcr.io/owner/image:tag  →  localhost:5000/ghcr.io/owner/image:tag", "nginx:1.29  →  localhost:5000/docker.io/library/nginx:1.29", "quay.io/… lscr.io/… mcr.microsoft.com/… data.forgejo.org/…  →  localhost:5000/<registry>/…"]]],
    "containers/containerd": [["registries.yaml", ['mirrors:\n  docker.io:\n    endpoint: ["http://localhost:5000"]\n  ghcr.io:\n    endpoint: ["http://localhost:5000/v2/ghcr.io"]']]],
    "containers/podman": [["registries.conf", ['[[registry]]\nprefix = "docker.io"\nlocation = "docker.io"\n[[registry.mirror]]\nlocation = "localhost:5000"']]],
    "containers/check": [["check", ["docker pull localhost:5000/docker.io/library/alpine:3.22"], "Then it appears here under docker.io after the next scan (or Rescan)."]],
    "python/uv": [["Windows", ['# %APPDATA%\\uv\\uv.toml\n[[index]]\nurl = "http://localhost:3141/root/pypi/+simple/"\ndefault = true']], ["Linux · macOS", ['# ~/.config/uv/uv.toml\n[[index]]\nurl = "http://localhost:3141/root/pypi/+simple/"\ndefault = true']], ["env", ["UV_DEFAULT_INDEX=http://localhost:3141/root/pypi/+simple/"]]],
    "python/pip": [["pip.conf · pip.ini", ["[global]\nindex-url = http://localhost:3141/root/pypi/+simple/"]], ["env", ["PIP_INDEX_URL=http://localhost:3141/root/pypi/+simple/"]]],
    "python/poetry": [["Poetry", ["poetry source add --priority=primary cachemire http://localhost:3141/root/pypi/+simple/"]]],
    "python/project": [["pyproject.toml", ['[[tool.uv.index]]\nurl = "http://localhost:3141/root/pypi/+simple/"\ndefault = true'], "A lock file records the index URL."]],
    "python/torch": [["cu128", ['[[tool.uv.index]]\nname = "pytorch-cu128"\nurl = "http://localhost:3141/root/pytorch-cu128/+simple/"\nexplicit = true\n\n[tool.uv.sources]\ntorch = { index = "pytorch-cu128" }\ntorchvision = { index = "pytorch-cu128" }']], ["cpu", ["UV_INDEX_URL=http://localhost:3141/root/pytorch-cpu/+simple/"]]],
    "python/ci": [["Dockerfile", ["ENV UV_DEFAULT_INDEX=http://localhost:3141/root/pypi/+simple/\nRUN uv pip install --system -r requirements.txt"]], ["docker run", ["--add-host pypi.example.invalid:127.0.0.1"]]],
    "hf/shell": [["PowerShell", ['$env:HF_ENDPOINT="http://localhost:8090"']], ["bash", ["export HF_ENDPOINT=http://localhost:8090"]], [".env", ["HF_ENDPOINT=http://localhost:8090"]]],
    "hf/python": [["huggingface_hub", ['import os\nos.environ["HF_ENDPOINT"] = "http://localhost:8090"\nfrom huggingface_hub import hf_hub_download\nhf_hub_download("Systran/faster-whisper-tiny", "model.bin")'], "This example downloads model.bin through the configured mirror."]],
    "hf/docker": [["compose", ["environment:\n  HF_ENDPOINT: http://localhost:8090"]], ["docker run", ["--add-host hf.example.invalid:127.0.0.1"]]],
    "hf/token": [["token", ["HF_TOKEN=…   # a read token; accept the licence on huggingface.co first"], "Gated repos through the mirror are untested."]],
    "local/pull": [["pull", [`docker pull ${LOCAL_REG}/local/example:1`]]],
    "local/push": [["CI", [`docker login ${LOCAL_REG}`, `docker push ${LOCAL_REG}/local/example:1`]]],
  }[k] || [];
  if (n.parent.key === "containers") for (const [, lines] of S) {
    for (let i = 0; i < lines.length; i++) lines[i] = lines[i].replaceAll("localhost:5000/docker.io/", "localhost:5000/").replaceAll("localhost:5000", () => REG);
  }
  return `${head(n, n.parent.name)}${sec("Snippets", "oslinux", tabs(S), "", "sec-use")}`;
}

// ======================================================================
// warnings and errors: the glyph in the bar, the sheet that drops from it

const PB = { open: false, tab: "open", expanded: new Set(), list: { open: [], resolved: [] } };

async function loadProblems(pulse) {
  try { PB.list = await api("/api/problems"); } catch (e) { return; }
  renderProbGlyph(pulse);
  if (PB.open) renderProblems();
}
function renderProbGlyph(pulse) {
  const b = $("prob");
  const open = PB.list.open;
  const errs = open.filter((p) => p.sev === "error").length, warns = open.filter((p) => p.sev === "warning").length;
  b.className = `icon-btn prob ${errs ? "err" : warns ? "warn" : "calm"}`;
  b.innerHTML = errs ? `${svg("error")}<span class="cnt">${errs + warns}</span>` : warns ? `${svg("warn")}<span class="cnt">${warns}</span>` : svg("check_circle");
  const label = errs ? `${errs} errors, ${warns} warnings` : warns ? `${warns} warnings` : "all is well";
  b.dataset.tip = label;
  b.setAttribute("aria-label", label);
  if (pulse && !still()) { b.classList.remove("pulse"); void b.offsetWidth; b.classList.add("pulse"); }
}
function prowHtml(p, resolved) {
  const open = PB.expanded.has(p.id) ? "open" : "";
  const acts = (p.actions || []).map((a) => ({
    retry: p.job ? `<button class="pbtn primary" data-p="retry" data-id="${esc(p.id)}">${svg("refresh")}Retry</button>` : "",
    open: p.path ? `<button class="pbtn" data-p="open" data-id="${esc(p.id)}">${svg("account_tree")}Open</button>` : "",
    rescan: `<button class="pbtn" data-p="rescan" data-id="${esc(p.id)}">${svg("refresh")}Rescan</button>`,
    ack: `<button class="pbtn" data-p="ack" data-id="${esc(p.id)}">${svg("check")}Acknowledge</button>`,
  })[a] || "").join("");
  return `<div class="prow ${resolved ? "resolved" : p.sev} ${open}" data-id="${esc(p.id)}">
    <span class="g">${svg(resolved ? "check_circle" : p.sev === "error" ? "error" : "warn")}</span>
    <span class="t"><b>${esc(p.title)}</b><small><span>${esc(p.source)}</span><span>${resolved ? `resolved ${fmtAgo(p.resolved)}` : `first ${fmtClock(p.first)} · last ${fmtAgo(p.last)}`}</span>${p.count > 1 ? `<span>× ${p.count}</span>` : ""}</small></span>
    <span class="chev">${svg("expand")}</span>
    <div class="more">${p.message ? `<p>${esc(p.message)}</p>` : ""}${p.request ? `<pre>${esc(p.request)}</pre>` : ""}${resolved ? "" : `<div class="pacts">${acts}</div>`}</div></div>`;
}
function renderProblems() {
  const el = $("problems");
  const list = PB.list.open.slice().sort((a, b) => (a.sev === b.sev ? b.last - a.last : a.sev === "error" ? -1 : 1));
  const errs = list.filter((p) => p.sev === "error"), warns = list.filter((p) => p.sev === "warning");
  const resolved = PB.list.resolved;
  const before = new Set([...el.querySelectorAll(".prow")].map((r) => r.dataset.id));
  el.innerHTML = `<header class="sheet-head"><span class="segs" role="tablist">
      <button class="seg" data-tab="open" ${PB.tab === "open" ? "aria-current" : ""} ${tipAttrs("open")}>${svg("warn")}<span class="n">${list.length}</span></button>
      <button class="seg" data-tab="resolved" ${PB.tab === "resolved" ? "aria-current" : ""} ${tipAttrs("resolved (7 days)")}>${svg("check_circle")}<span class="n">${resolved.length}</span></button></span>
      <span class="spacer"></span><button class="icon-btn sm" id="prob-close" ${tipAttrs("close", "Esc")}>${svg("close")}</button></header>
    <div class="sheet-body">${PB.tab === "open"
      ? (list.length ? `${errs.length ? `<section class="grp"><h3>${svg("error")}Errors</h3><div class="arows">${errs.map((p) => prowHtml(p)).join("")}</div></section>` : ""}
         ${warns.length ? `<section class="grp"><h3>${svg("warn")}Warnings</h3><div class="arows">${warns.map((p) => prowHtml(p)).join("")}</div></section>` : ""}`
        : `<div class="empty">${svg("check_circle")}<span>All is well</span></div>`)
      : (resolved.length ? `<div class="arows">${resolved.map((p) => prowHtml(p, true)).join("")}</div>` : `<div class="empty">${svg("check_circle")}<span>Nothing resolved in the last 7 days</span></div>`)}</div>`;
  if (before.size) el.querySelectorAll(".prow").forEach((r) => { if (!before.has(r.dataset.id)) r.classList.add("enter"); });
}
function openProblems(on) {
  PB.open = on;
  const el = $("problems");
  if (on) {
    renderProblems();
    el.style.top = `${document.querySelector(".bar").getBoundingClientRect().bottom + 2}px`;
    const r = $("prob").getBoundingClientRect(), s = el.getBoundingClientRect();
    el.style.setProperty("--ox", `${r.left + r.width / 2 - s.left}px`);
  }
  el.classList.toggle("open", on);
}
function setupProblems() {
  $("prob").onclick = () => openProblems(!PB.open);
  $("problems").addEventListener("click", async (e) => {
    if (e.target.closest("#prob-close")) { openProblems(false); return; }
    const tab = e.target.closest("[data-tab]");
    if (tab) { PB.tab = tab.dataset.tab; renderProblems(); return; }
    const b = e.target.closest("[data-p]");
    if (b) {
      const p = PB.list.open.find((x) => x.id === b.dataset.id);
      if (!p) return;
      const what = b.dataset.p;
      if (what === "ack") {
        try { await api(`/api/problems/${encodeURIComponent(p.id)}/ack`, { method: "POST" }); snack("check", "acknowledged: hidden until it happens again"); } catch (err) { snack("warn", err.message, true); }
        loadProblems(false);
      } else if (what === "open") { openProblems(false); openPath("tree", p.path); }
      else if (what === "rescan") rescan();
      else if (what === "retry" && p.job) { await jobDo("retry", p.job); loadProblems(false); }
      return;
    }
    const row = e.target.closest(".prow");
    if (row) { const id = row.dataset.id; PB.expanded.has(id) ? PB.expanded.delete(id) : PB.expanded.add(id); row.classList.toggle("open"); }
  });
  document.addEventListener("pointerdown", (e) => {
    if (PB.open && !$("problems").contains(e.target) && !$("prob").contains(e.target)) openProblems(false);
  });
}

// ======================================================================
// search: / or Ctrl+K, results by cache, Enter opens the tree along the path

const S = { hits: [], sel: 0, flat: [], seq: 0 };
async function search(q) {
  const seq = ++S.seq;
  if (!q.trim()) { S.hits = []; S.sel = 0; renderHits(); return; }
  try {
    const r = await api(`/api/items?q=${encodeURIComponent(q)}`);
    if (seq !== S.seq) return;
    S.hits = r.hits;
  } catch (e) { S.hits = []; }
  S.sel = 0;
  renderHits();
}
function renderHits() {
  const res = $("res");
  const groups = new Map();
  S.hits.forEach((h) => { if (!groups.has(h.cache)) groups.set(h.cache, []); if (groups.get(h.cache).length < 6) groups.get(h.cache).push(h); });
  S.flat = [...groups.values()].flat();
  if (!$("q").value.trim()) { res.innerHTML = `<div class="snip-note" style="padding:4px 8px">Names, tags, packages, models, licences.</div>`; return; }
  if (!S.flat.length) { res.innerHTML = `<div class="empty">${svg("search")}<span>Nothing cached matches</span></div>`; return; }
  let i = 0;
  res.innerHTML = [...groups.entries()].map(([k, hits]) => {
    const c = SUMMARY.caches.find((x) => x.key === k) || { name: k, glyph: "storage", acc: "ctr" };
    return `<section class="grp" data-acc="${c.acc}"><h3>${svg(c.glyph)}${esc(c.name)}<span class="aside">${S.hits.filter((h) => h.cache === k).length}</span></h3>${hits.map((h) => {
      const where = h.path.slice(1, -1).join(" › ");
      return `<div class="hit ${i === S.sel ? "sel" : ""}" data-i="${i++}" data-acc="${h.acc}"><span class="g">${svg(h.glyph)}</span><span><b>${esc(h.type === "tag" ? `${h.parentName}:${h.name}` : h.repoId || h.name)}</b><small>${esc(where || h.type)}${h.desc ? " · " + esc(h.desc) : ""}</small></span><span class="r">${fmtSize(h.size)}</span></div>`;
    }).join("")}</section>`;
  }).join("");
  const s = res.querySelector(".hit.sel");
  if (s) s.scrollIntoView({ block: "nearest" });
}
function openSearch(on) {
  $("cmdk").classList.toggle("open", on);
  $("scrim").classList.toggle("show", on);
  if (on) { $("q").value = ""; S.hits = []; S.sel = 0; renderHits(); setTimeout(() => $("q").focus(), 30); }
  else if (document.activeElement === $("q")) $("q").blur();
}
function chooseHit(i) {
  const h = S.flat[i];
  if (!h) return;
  openSearch(false);
  openPath("tree", h.path);
}
function setupSearch() {
  let t = 0;
  $("q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => search($("q").value), 120); });
  $("q").addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); S.sel = Math.min(S.flat.length - 1, S.sel + 1); renderHits(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); S.sel = Math.max(0, S.sel - 1); renderHits(); }
    else if (e.key === "Enter") { e.preventDefault(); chooseHit(S.sel); }
    else if (e.key === "Escape") { e.preventDefault(); openSearch(false); }
  });
  $("res").addEventListener("click", (e) => { const h = e.target.closest(".hit"); if (h) chooseHit(Number(h.dataset.i)); });
  $("scrim").addEventListener("click", () => openSearch(false));
}

// ======================================================================
// the bar, scans, live updates

function renderBar() {
  const secs = SUMMARY && SUMMARY.exportEnabled ? [...SECTIONS.slice(0, -1), ["exports", "storage", "exports"], SECTIONS[SECTIONS.length - 1]] : SECTIONS;
  $("sections").innerHTML = secs.map(([k, g, label]) => `<button class="seg" data-sec="${k}" ${tipAttrs(label)}>${svg(g)}</button>`).join("");
  $("tools").innerHTML = `<button class="pbtn tonal add-btn" id="get-btn" ${tipAttrs("add: into a cache (or index only), an image archive; on Upstreams an upstream, on Proxies a proxy", "A")}>${svg("plus")}<span>Add</span></button>
    <button class="icon-btn" id="search-btn" ${tipAttrs("search", "/")}>${svg("search")}</button>
    <span class="health" id="health"></span>
    <button class="icon-btn prob calm" id="prob"></button>
    <button class="icon-btn theme-btn" id="theme"></button>
    <button class="avatar" id="me" ${tipAttrs(ME.no_auth ? ME.name : `${ME.user} · log out`)}>${esc((ME.user || "?")[0])}</button>`;
  $("sections").onclick = (e) => { const b = e.target.closest(".seg"); if (b) setSection(b.dataset.sec); };
  $("search-btn").onclick = () => openSearch(true);
  $("get-btn").onclick = addHere;
  $("theme").onclick = nextTheme;
  $("me").onclick = (e) => openMenu(e.currentTarget, [
    { glyph: "person", label: `${ME.name} · ${ME.groups.join(", ")}`, run: () => {} },
    ...(ME.no_auth ? [] : [{ glyph: "logout", label: "Log out", run: logout }]),
  ]);
  applyTheme(currentTheme());
  renderHealth();
  renderProbGlyph(false);
}
function renderHealth() {
  $("health").innerHTML = SUMMARY.caches.filter((c) => healthOf(c).enabled !== false).map((c) => {
    const h = healthOf(c);
    return `<span class="ind ${h.ok ? "" : "bad"}" data-acc="${c.acc}" ${tipAttrs(`${c.name}: ${h.ok ? h.check : `not answering since ${fmtClock(h.since)}: ${h.check}`}`)}>${svg(c.glyph)}</span>`;
  }).join("");
}
async function logout() {
  try { const r = await api("/auth/logout", { method: "POST" }); location.href = r.redirect || "/"; } catch (e) { snack("warn", e.message, true); }
}
async function rescan() {
  try { await api("/api/rescan", { method: "POST" }); snack("refresh", "scanning…"); } catch (e) { snack("warn", e.message, true); }
}

/** A scan finished: fresh numbers everywhere, the open path kept. */
async function reload() {
  SUMMARY = await api("/api/summary");
  applyPublicUrls(SUMMARY);
  renderHealth();
  if (V.section !== "tree") return;
  const path = disabledPath(V.section, V.path) ? [] : V.path.slice();
  V.root = freshTree();
  try { await ensure(path); } catch (e) { /* the path may be gone */ }
  V.path = path;
  $("tree").innerHTML = "";
  LINKS.forEach((p) => p.remove());
  LINKS.clear();
  V.lastSel = null;
  render({ quiet: true, fresh: true, quietDetail: true });
}

function connect() {
  const es = new EventSource("/api/events");
  es.addEventListener("scan", (e) => {
    const d = JSON.parse(e.data);
    if (d.scanning) { if (SUMMARY) SUMMARY.scanning = true; return; }
    reload().catch(() => {});
  });
  es.addEventListener("health", () => reload().catch(() => {}));
  es.addEventListener("problems", (e) => loadProblems(JSON.parse(e.data).new));
  es.addEventListener("hello", () => { loadProblems(false); loadJobs(); });
  es.addEventListener("jobs", () => loadJobs());
  es.addEventListener("progress", (e) => applyProgress(JSON.parse(e.data)));
  es.addEventListener("egress-live", (e) => applyEgressLive(JSON.parse(e.data)));
  es.addEventListener("usage", () => { if (V.section === "tree" && current().type !== "root") renderDetail(current(), { quietDetail: true }); });
  es.addEventListener("egress", () => loadEgress().then(() => refreshProxies(true)));
  es.addEventListener("scan", (e) => { if (!JSON.parse(e.data || "{}").scanning) loadUpstreams().then(() => { if (V.section === "upstreams") refreshUpstreams(true); }); });
}

// ======================================================================
// events

function onDetailClick(e) {
  const cur = current();
  const copy = e.target.closest("[data-copy]");
  if (copy) {
    copyText(copy.dataset.copy).then((ok) => {
      copy.innerHTML = svg(ok ? "check" : "warn");
      copy.classList.add("done");
      setTimeout(() => { copy.innerHTML = svg("copy"); copy.classList.remove("done"); }, 1200);
    });
    return;
  }
  const tab = e.target.closest(".tab");
  if (tab && tab.closest(".tabset")) {
    const set = tab.closest(".tabset");
    set.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", String(t === tab)));
    set.querySelectorAll(".tabpane").forEach((p) => (p.hidden = p.dataset.pane !== tab.dataset.tab));
    placeInk(set.querySelector(".tabs"));
    return;
  }
  if (e.target.closest("[data-eg]")) { onEgressClick(e); return; }
  if (e.target.closest("[data-up]")) { onUpstreamClick(e); return; }
  const doer = e.target.closest("[data-do]");
  if (doer) {
    const what = doer.dataset.do;
    if (what === "rescan") rescan();
    else if (what === "setup") setSection("setup", [cur.key]);
    else if (what === "get") getEntity(cur.path, doer.dataset.all === "1", doer);
    else if (what === "hf-files") openHfFiles([...cur.path.slice(0, 3), doer.dataset.rev], doer.dataset.mode);
    else if (what === "hf-export") openHfExport(cur, doer.dataset.rev);
    else if (what === "ex-scan") openNativeScan();
    else if (what === "ex-refresh") loadExports().then(() => { ROOTS.exports = exportsRoot(); if (V.section === "exports") { V.root = ROOTS.exports; render({ quiet: true }); } snack("refresh", "exports scanned"); });
    else if (what === "ex-reissue" && !externalS3()) { const bkt = doer.dataset.bucket || (cur && cur.key); jsonPost(`/api/exports/${encodeURIComponent(bkt)}/reissue`, "POST", {export_id: EXPORTS.find(e => e.bucket === bkt)?.manifest?.export_id}).then((res) => dialog(`<div class="dlg-head">${svg("key")}<b>New read-only keys · ${esc(res.bucket)}</b></div><pre class="dim" style="font-size:12px;white-space:pre-wrap">Endpoint: ${esc(res.endpoint || "(local)")}\nAccess key: ${esc(res.credentials.access_key)}\nSecret key (shown once): ${esc(res.credentials.secret_key)}</pre><div class="dlg-btns"><button type="button" class="pbtn primary" id="ex-k-ok">${svg("check")}OK</button></div>`, (d) => { $("ex-k-ok").onclick = () => d.close(); })).catch((err) => snack("warn", err.message, true)); }
    else if (what === "ex-revoke" && !externalS3()) { const bkt = doer.dataset.bucket || (cur && cur.key); jsonPost(`/api/exports/${encodeURIComponent(bkt)}/revoke`, "POST", {export_id: EXPORTS.find(e => e.bucket === bkt)?.manifest?.export_id}).then(() => snack("shield", `revoked ${bkt}`)).catch((err) => snack("warn", err.message, true)); }
    else if (what === "ex-delete") { const bkt = doer.dataset.bucket || (cur && cur.key); const entry = EXPORTS.find(e => exportKey(e) === bkt); if (!entry) return; const id = entry.manifest.export_id; dialog(`<div class="dlg-head">${svg("del")}<b>Delete S3 export · ${esc(bkt)}</b></div><p class="dim">${externalS3() ? `Remove export ${esc(id)} from ${esc(externalLocation(entry.manifest))}? The shared bucket and credentials are preserved.` : `Remove bucket "${esc(bkt)}" and revoke its keys?`} Original Olah cache is preserved.</p><div class="dlg-btns"><button type="button" class="pbtn" id="ex-d-no">Cancel</button><button type="button" class="pbtn primary" id="ex-d-go">${svg("del")}Delete</button></div>`, (d) => { $("ex-d-no").onclick = () => d.close(); $("ex-d-go").onclick = async () => { d.close(); try { await jsonPost(`/api/exports/${encodeURIComponent(bkt)}`, "DELETE", {confirm: bkt, export_id: id}); await loadExports(); ROOTS.exports = exportsRoot(); V.root = ROOTS.exports; V.path = []; render({ quiet: true }); snack("del", `deleted ${bkt}`); } catch (err) { snack("warn", err.message, true); } }; }); }
    else if (what === "pin") setMark(cur.path, { pinned: !doer.classList.contains("on") }, doer.classList.contains("on") ? "unpinned" : "pinned: kept");
    else if (what === "note") openNote(cur);
    else if (what === "cl-refresh") refreshCleanup();
    else if (what === "osv") submitJob({ kind: "osv" }, "shield");
    else if (what === "details") submitJob({ kind: "details", path: cur.path }, "refresh");
    else if (what === "scan") submitJob({ kind: "scan-image", path: cur.path }, "shield");
    else if (what === "cl-open") openPath("tree", cur.raw.path);
    else if (what === "cl-delete") openPath("tree", cur.raw.path).then(() => openDelete(current()));
    else if (what === "cl-pin") setMark(cur.raw.path, { pinned: true }, "pinned: kept").then(refreshCleanup);
    else if (what === "new-prefetch") openPrefetch({});
    else if (what === "activity") openActivity(true);
    else if (what === "copy") openCopy(cur);
    else if (what === "import") openImport();
    else if (what === "delete") openDelete(cur);
    else if (what === "hub-check") dockerHubCheck(doer);
    else if (what === "acc-check") accountDo(`/api/accounts/${cur.key}/check`, "POST", null, "checked");
    else if (what === "acc-remove") accountDo(`/api/accounts/${cur.key}`, "DELETE", null, "removed");
    return;
  }
  const jb = e.target.closest("[data-job-do]");
  if (jb) { jobDo(jb.dataset.jobDo, jb.dataset.id); return; }
  const mb = e.target.closest("[data-machine]");
  if (mb) { nameMachine(mb.dataset.machine, mb.dataset.mname); return; }
  const op = e.target.closest("[data-open-path]");
  if (op) { openPath("tree", JSON.parse(op.dataset.openPath)); return; }
  const card = e.target.closest("[data-open]");
  if (card) { select([card.dataset.open]); return; }
  const go = e.target.closest("[data-goto]");
  if (go) {
    const rev = go.dataset.rev;
    select(cur.type === "hfrepo" && rev ? [...cur.path, rev, go.dataset.goto] : [...cur.path, go.dataset.goto]);
    return;
  }
  const s = e.target.closest("[data-search]");
  if (s) { openSearch(true); $("q").value = s.dataset.search; search(s.dataset.search); return; }
  const lt = e.target.closest("[data-toggle]");
  if (lt) lt.classList.toggle("open");
  if (e.target.closest("#handle") && NARROW.matches) { V.sheet = V.sheet === "full" ? "peek" : "full"; placeSheet(cur); }
}

function onKey(e) {
  const k = e.key;
  const inInput = e.target.closest && e.target.closest("input, textarea");
  if ((e.ctrlKey || e.metaKey) && (k === "k" || k === "K")) { e.preventDefault(); openSearch(true); return; }
  if (k === "Escape") {
    if ($("menu")) { closeMenu(); return; }
    if ($("cmdk").classList.contains("open")) { openSearch(false); return; }
    if (PB.open) { openProblems(false); return; }
    if (J.open && !J.pinned) { openActivity(false); return; }
    if (NARROW.matches && V.sheet === "full") { V.sheet = "peek"; placeSheet(current()); return; }
  }
  if (inInput || e.ctrlKey || e.metaKey || e.altKey) return;
  if (k === "/") { e.preventDefault(); openSearch(true); return; }
  if (k === "t") { nextTheme(); return; }
  if (k === "a") { addHere(); return; }
  const row = e.target.closest && e.target.closest("#tree .row");
  if (!row) {
    if (k === "ArrowDown" || k === "ArrowRight") { const r = curRow() || $("tree").querySelector('.row:not([aria-disabled])'); if (r) { e.preventDefault(); r.focus(); } }
    return;
  }
  const cols = [...$("tree").querySelectorAll(":scope > .col:not(.gone)")];
  const depth = cols.indexOf(row.closest(".col"));
  const rows = [...row.parentNode.querySelectorAll('.row:not([aria-disabled])')];
  const i = rows.indexOf(row);
  const go = (path) => { e.preventDefault(); select(path, { focus: true }); };
  if (k === "ArrowDown" && rows[i + 1]) go(V.path.slice(0, depth).concat(rows[i + 1].dataset.key));
  else if (k === "ArrowUp" && rows[i - 1]) go(V.path.slice(0, depth).concat(rows[i - 1].dataset.key));
  else if (k === "ArrowRight") {
    const here = V.path.slice(0, depth).concat(row.dataset.key);
    const n = row._node;
    if (n && !n.leaf) {
      e.preventDefault();
      ensure(here).then(() => { const first = kids(n).find(c => !disabledPath(V.section, here.concat(c.key))); select(first ? here.concat(first.key) : here, { focus: true }); });
    } else if (V.path.join("\u0000") !== here.join("\u0000")) go(here);
  } else if (k === "ArrowLeft" && depth > 0) go(V.path.slice(0, depth));
  else if (k === "Enter" || k === " ") {
    e.preventDefault();
    select(V.path.slice(0, depth).concat(row.dataset.key)).then(() => {
      if (NARROW.matches) { V.sheet = "full"; placeSheet(current()); }
      else { const first = $("detail").querySelector("button, a"); if (first) first.focus(); }
    });
  }
}

/** Phones: swipe right goes back a level; the detail sheet's handle drags. */
function setupTouch() {
  const tree = $("tree");
  let g = null;
  tree.addEventListener("pointerdown", (e) => { if (e.pointerType === "touch" && NARROW.matches) g = { x: e.clientX, y: e.clientY }; });
  tree.addEventListener("pointerup", (e) => {
    if (!g) return;
    const dx = e.clientX - g.x, dy = e.clientY - g.y;
    g = null;
    if (dx > 70 && Math.abs(dy) < 45 && V.path.length) select(V.path.slice(0, -1));
  });
  const d = $("detail");
  let drag = null;
  d.addEventListener("pointerdown", (e) => {
    if (!NARROW.matches || !e.target.closest("#handle")) return;
    drag = { y: e.clientY, base: d.getBoundingClientRect().top, moved: false };
    d.setPointerCapture(e.pointerId);
    d.classList.add("dragging");
  });
  d.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dy = e.clientY - drag.y;
    if (Math.abs(dy) > 4) drag.moved = true;
    const top = Math.max(window.innerHeight * 0.12, drag.base + dy);
    d.style.transform = `translateY(${top - window.innerHeight * 0.12}px)`;
  });
  const end = (e) => {
    if (!drag) return;
    d.classList.remove("dragging");
    d.style.transform = "";
    if (drag.moved) V.sheet = e.clientY - drag.y < -40 ? "full" : e.clientY - drag.y > 40 ? "peek" : V.sheet;
    else V.sheet = V.sheet === "full" ? "peek" : "full";
    drag = null;
    placeSheet(current());
  };
  d.addEventListener("pointerup", end);
  d.addEventListener("pointercancel", end);
}

// ======================================================================
// jobs. The server runs them; /api/events says when they change ("jobs") and how far they
// are ("progress", about twice a second while anything moves).

const J = { list: [], others: [], hist: {}, open: false, pinned: false, expanded: new Set(), beforeDone: new Set() };
const CACHE_GLYPH = { containers: "deployed_code", python: "data_object", hf: "neurology", local: "inventory_2" };
const jobGlyph = (j) => (j.kind === "rescan" ? "refresh" : j.kind === "delete" ? "del" : j.kind === "import" ? "upload" : CACHE_GLYPH[j.cache] || "swap_vert");
const live = (j) => j.state === "running" || j.state === "stalled";

async function loadJobs() {
  try {
    const r = await api("/api/jobs");
    J.list = r.active;
    J.history = r.history;
    J.others = r.others || [];
  } catch (e) { return; }
  jobsChanged();
}
/** Numbers only: the bars, rings and lines move without re-rendering anything. */
function applyProgress(d) {
  for (const p of d.jobs || []) {
    const j = J.list.find((x) => x.id === p.id);
    if (j) Object.assign(j, p);
    else J.list.push(p);
  }
  J.others = (d.others || []).map((o) => {
    const h = (J.hist[o.id] = (J.hist[o.id] || []).concat(o.speed).slice(-60));
    return { ...o, hist: h };
  });
  if ((d.others || []).length !== $("act").querySelectorAll("[data-oid]").length && J.open) renderActivity();
  paintLive();
}
let jobsTimer = 0;
function jobsChanged() {
  clearTimeout(jobsTimer);
  jobsTimer = setTimeout(() => {
    renderActivity();
    refreshRowChips();
    scheduleLinks();
    if (V.section === "jobs") { V.root = ROOTS.jobs = jobsRoot(); render({ quiet: true, detail: false }); renderDetail(current(), { quietDetail: true }); }
    else if (V.section === "tree") { const cur = current(); if (cur.type !== "root" && J.list.some((j) => related(j.path, cur.path))) renderDetail(cur, { quietDetail: true }); }
  }, 60);
}
const related = (a, b) => a && b && b.length && (a.every((k, i) => b[i] === k) || b.every((k, i) => a[i] === k));

function jobPct(j) { return j.state === "done" ? 1 : j.total ? Math.min(1, j.done / j.total) : 0; }
function jobShort(j) {
  if (j.state === "queued") return "queued";
  if (j.state === "failed") return "failed";
  if (j.state === "cancelled") return "cancelled";
  if (j.state === "done") return fmtAgo(j.ended);
  if (j.state === "stalled") return "stalled";
  return j.total ? `${Math.floor(jobPct(j) * 100)}%` : "…";
}
function fmtDur(s) {
  s = Math.max(0, Math.round(s));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
  return `${Math.round(s / 86400)} d`;
}
const fmtSpeed = (b) => `${fmtSize(b || 0)}/s`;
function jobLine(j) {
  if (j.unit === "items") return j.total ? `${j.done} of ${j.total}` : "";
  const took = j.ended && j.started ? (j.ended - j.started) / 1000 : 0;
  if (j.state === "done") return `${fmtSize(j.done)} · ${fmtDur(took)}`;
  if (j.state === "stalled") return `${fmtSize(j.done)}${j.total ? ` of ${fmtSize(j.total)}` : ""} · no bytes for ${fmtDur(j.stalledFor)}`;
  if (j.state === "queued") return j.total ? fmtSize(j.total) : "";
  if (!j.total) return `${fmtSize(j.done)} · ${fmtSpeed(j.speed)}`;
  // no estimate from the first seconds (the speed is still a guess) or when it is days away
  const eta = j.speed && j.started && Date.now() - j.started > 15000 ? (j.total - j.done) / j.speed : 0;
  return `${fmtSize(j.done)} of ${fmtSize(j.total)} · ${fmtSpeed(j.speed)}${eta && eta < 3 * 86400 ? ` · ${fmtDur(eta)} left` : ""}`;
}
/** The job a node's row shows a ring for: one running at or below it. */
function activeJobFor(n) {
  if (V.section === "jobs" && n.type === "job") return live(n.job) ? n.job : null;
  if (V.section !== "tree" || !n.path || !n.path.length) return null;
  return J.list.find((j) => live(j) && j.path && n.path.every((k, i) => j.path[i] === k)) || null;
}
const RING_R = 7, RING_C = 2 * Math.PI * RING_R;
function miniRing(j) {
  return `<span class="mini-ring ${j.state === "stalled" ? "stalled" : ""}" data-job="${j.id}" ${tipAttrs(j.state === "stalled" ? "stalled · retry in the activity view" : `${j.kind}: ${j.title}`)}><svg viewBox="0 0 18 18"><circle class="track" cx="9" cy="9" r="${RING_R}"/><circle class="arc" cx="9" cy="9" r="${RING_R}" stroke-dasharray="${RING_C}" stroke-dashoffset="${RING_C * (1 - jobPct(j))}"/></svg></span>`;
}
/** Rows get their ring (or lose it, with a pop) when jobs start and end. */
function refreshRowChips() {
  document.querySelectorAll("#tree .row").forEach((r) => {
    const n = r._node, slot = r.querySelector(".jslot");
    if (!n || !slot) return;
    const had = slot.querySelector(".mini-ring");
    const now = activeJobFor(n);
    if (!!had === !!now && (!had || Number(had.dataset.job) === (now && now.id))) return;
    if (had && !now && !still()) {
      had.classList.add("pop");
      setTimeout(() => { slot.innerHTML = ""; }, 450);
    } else slot.innerHTML = ringFor(n);
  });
}
const ringFor = (n) => { const j = activeJobFor(n); return j ? miniRing(j) : ""; };

function spark(values, w = 84, h = 22) {
  if (!values || values.length < 2) values = [0, 0];
  const max = Math.max(1, ...values);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * (w - 3) + 1.5, h - 2 - (v / max) * (h - 5)]);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
  const last = pts[pts.length - 1];
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" style="width:${w}px;height:${h}px"><path class="area" d="${line} L${last[0].toFixed(1)} ${h} L1.5 ${h} Z"/><path class="line" d="${line}"/><circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="2"/></svg>`;
}

// ---------- the capsule (every page) and the activity panel that grows out of it ----------

const ARC_R = 15, ARC_C = 2 * Math.PI * ARC_R;
function renderCapsule() {
  const run = J.list.filter(live);
  const n = run.length + J.others.length;
  const cap = $("capsule");
  cap.classList.toggle("idle", n === 0);
  if (!cap.querySelector(".ring")) {
    cap.innerHTML = `<span class="ring"><svg viewBox="0 0 36 36"><circle class="track" cx="18" cy="18" r="${ARC_R}"/><circle class="arc" cx="18" cy="18" r="${ARC_R}" stroke-dasharray="${ARC_C}" stroke-dashoffset="${ARC_C}"/></svg>${svg("swap_vert", 'class="g"')}</span><span class="n"></span><span class="spd"></span>`;
  }
  const known = run.reduce((s, j) => s + (j.total || 0), 0), done = run.reduce((s, j) => s + (j.total ? j.done : 0), 0);
  cap.querySelector(".arc").style.strokeDashoffset = String(ARC_C * (1 - (known ? done / known : 0)));
  cap.querySelector(".n").textContent = String(n);
  const speed = run.reduce((s, j) => s + (j.speed || 0), 0) + J.others.reduce((s, o) => s + (o.speed || 0), 0);
  cap.querySelector(".spd").textContent = fmtSpeed(speed);
  const label = n ? `${n} transfers · ${fmtSize(done)} of ${fmtSize(known)} known · ${fmtSpeed(speed)}` : "nothing running · activity";
  cap.dataset.tip = label;
  cap.setAttribute("aria-label", label);
}
function arowHtml(j, kind) {
  const acc = ACC[j.cache] || "ctr";
  if (kind === "queued") {
    return `<div class="arow queued" data-acc="${acc}" data-id="${j.id}" draggable="true"><span class="g">${svg("drag")}</span>
      <span class="t"><b>${esc(j.title)}</b><small>${svg(jobGlyph(j))}${esc(j.kind)}</small></span>
      <span class="acts"><button class="icon-btn sm" data-job-do="top" data-id="${j.id}" ${tipAttrs("move to the top")}>${svg("top")}</button><button class="icon-btn sm" data-job-do="cancel" data-id="${j.id}" ${tipAttrs("cancel")}>${svg("close")}</button></span></div>`;
  }
  if (kind === "other") {
    return `<div class="arow" data-acc="${acc}" data-oid="${esc(j.id)}"><span class="g">${svg(CACHE_GLYPH[j.cache] || "swap_vert")}</span>
      <span class="t"><b>${esc(j.title)}</b><small>${esc(j.where)}</small></span><span class="acts"></span>
      <div class="bar-p indet"><i></i></div>
      <span class="nums"><span data-oth="${esc(j.id)}" data-f="bytes"></span><span data-oth="${esc(j.id)}" data-f="speed"></span><span>no total known</span><span data-oth="${esc(j.id)}" data-f="spark" class="spark-host"></span></span></div>`;
  }
  const failed = j.state === "failed";
  const btns = [];
  if (j.state === "stalled" || failed) btns.push(`<button class="icon-btn sm tonal" data-job-do="retry" data-id="${j.id}" ${tipAttrs("retry")}>${svg("refresh")}</button>`);
  if (failed) btns.push(`<button class="icon-btn sm" data-job-do="dismiss" data-id="${j.id}" ${tipAttrs("dismiss")}>${svg("check")}</button>`);
  else btns.push(`<button class="icon-btn sm" data-job-do="cancel" data-id="${j.id}" ${tipAttrs("cancel")}>${svg("close")}</button>`);
  const files = (j.files || []).length > 1 || (j.files || []).some((f) => f.name !== "total") ? `<div class="files">${j.files.map((f, i) => `<div class="file"><span class="ell" ${tipAttrs(f.name)}>${esc(f.name)}</span><span class="r" data-job="${j.id}" data-file="${i}" data-f="fbytes"></span>
    <div class="bar-p ${j.state === "stalled" ? "stalled" : ""}" data-job="${j.id}" data-file="${i}"><i></i></div></div>`).join("")}</div>` : "";
  const sub = failed ? `<small style="color:var(--error)">${svg("error")}${esc(j.error)}</small>`
    : `<small>${svg("alt_route")}${esc(j.proxy || "direct")}<span data-job="${j.id}" data-f="elapsed"></span></small>`;
  return `<div class="arow ${j.state} ${J.expanded.has(j.id) ? "open" : ""}" data-acc="${acc}" data-id="${j.id}" data-tip="${failed ? "failed: stays until dismissed" : "tap: files and layers"}"><span class="g">${svg(j.state === "stalled" ? "warn" : failed ? "error" : jobGlyph(j))}</span>
    <span class="t"><b>${esc(j.title)}</b>${sub}</span><span class="acts">${btns.join("")}</span>
    ${failed ? "" : `<div class="bar-p ${j.state === "stalled" ? "stalled" : j.total ? "" : "indet"}" data-job="${j.id}"><i></i></div>
    <span class="nums"><span data-job="${j.id}" data-f="line"></span><span data-job="${j.id}" data-f="spark" class="spark-host"></span></span>`}${failed ? "" : files}</div>`;
}
function renderActivity() {
  renderCapsule();
  const el = $("act");
  if (!J.open) return;
  const run = J.list.filter(live);
  const queued = J.list.filter((j) => j.state === "queued").sort((a, b) => a.order - b.order);
  const done = J.list.filter((j) => j.state === "done" || j.state === "cancelled").sort((a, b) => b.ended - a.ended);
  const failed = J.list.filter((j) => j.state === "failed");
  const before = new Set([...el.querySelectorAll("[data-id],[data-oid]")].map((x) => x.dataset.id || x.dataset.oid));
  const scroll = el.querySelector(".act-body") ? el.querySelector(".act-body").scrollTop : 0;
  el.innerHTML = `<header class="act-head">${svg("swap_vert")}<span class="ttl">${run.length + J.others.length} running</span>
      <span class="tot"><span data-tot="speed"></span></span><span class="spacer"></span><span data-tot="spark" class="spark-host"></span>
      <button class="icon-btn sm" id="act-new" ${tipAttrs("add something")}>${svg("plus")}</button>
      <button class="icon-btn sm pin ${J.pinned ? "on" : ""}" id="act-pin" ${tipAttrs(J.pinned ? "pinned open" : "pin open")} aria-pressed="${J.pinned}">${svg("keep")}</button>
      <button class="icon-btn sm" id="act-jobs" ${tipAttrs("all jobs")}>${svg("account_tree")}</button>
      <button class="icon-btn sm" id="act-close" ${tipAttrs("close", "Esc")}>${svg("close")}</button></header>
    <div class="act-body">
      <section class="grp"><h3>${svg("swap_vert")}Panel jobs<span class="aside">${run.length}</span></h3><div class="arows">${run.map((j) => arowHtml(j)).join("") || `<div class="snip-note" style="padding:0 8px">Nothing running.</div>`}</div></section>
      <section class="grp"><h3>${svg("person")}Other clients<span class="aside">${J.others.length}</span></h3><div class="arows">${J.others.map((o) => arowHtml(o, "other")).join("") || `<div class="snip-note" style="padding:0 8px">No other downloads right now.</div>`}</div></section>
      ${queued.length ? `<section class="grp"><h3>${svg("schedule")}Queued<span class="aside">${queued.length}</span></h3><div class="arows" id="queue">${queued.map((j) => arowHtml(j, "queued")).join("")}</div></section>` : ""}
      ${failed.length ? `<section class="grp"><h3>${svg("error")}Failed<span class="aside">${failed.length}</span></h3><div class="arows">${failed.map((j) => arowHtml(j)).join("")}</div></section>` : ""}
      ${done.length ? `<section class="grp"><h3>${svg("check")}Done<span class="aside">30 min</span></h3><div class="donestrip">${done.map((j) => {
        const took = j.ended && j.started ? (j.ended - j.started) / 1000 : 0;
        return `<span class="dchip ${J.beforeDone.size && !J.beforeDone.has(j.id) ? "enter" : ""}" data-acc="${ACC[j.cache] || "ctr"}" style="opacity:${Math.max(0.4, 1 - (Date.now() - j.ended) / 1800e3).toFixed(2)}" ${tipAttrs(`${j.title} · ${j.state} ${fmtAgo(j.ended)}`)}>${svg(j.state === "cancelled" ? "close" : jobGlyph(j))}<span>${esc(j.title.length > 28 ? j.title.slice(0, 26) + "…" : j.title)}</span><span>${fmtDur(took)}${j.unit === "bytes" && j.done ? ` · ${fmtSize(j.done)}` : ""}</span></span>`;
      }).join("")}</div></section>` : ""}
    </div>`;
  J.beforeDone = new Set(done.map((j) => j.id));
  el.querySelector(".act-body").scrollTop = scroll;
  if (before.size) el.querySelectorAll(".arow").forEach((r) => { if (!before.has(r.dataset.id || r.dataset.oid)) r.classList.add("enter"); });
  paintLive();
}
function openActivity(on) {
  J.open = on;
  $("act").classList.toggle("open", on);
  $("capsule").setAttribute("aria-expanded", String(on));
  if (on) renderActivity();
}
/** Bars, bytes, rings and sparklines from the last numbers (no re-render). */
function paintLive() {
  const byId = new Map(J.list.map((j) => [String(j.id), j]));
  document.querySelectorAll(".bar-p[data-job]").forEach((b) => {
    const j = byId.get(b.dataset.job);
    if (!j) return;
    const f = b.dataset.file != null ? (j.files || [])[Number(b.dataset.file)] : null;
    const pct = f ? (f.total ? f.done / f.total : 0) : jobPct(j);
    b.querySelector("i").style.width = `${(Math.min(1, pct) * 100).toFixed(2)}%`;
    b.classList.toggle("stalled", j.state === "stalled" && (!f || f.done < (f.total || Infinity)));
    b.classList.toggle("done", j.state === "done");
    if (!f) b.classList.toggle("indet", !j.total && live(j));
  });
  document.querySelectorAll("[data-job][data-f]").forEach((e) => {
    const j = byId.get(e.dataset.job);
    if (!j) return;
    const k = e.dataset.f;
    if (k === "line") e.textContent = jobLine(j);
    else if (k === "elapsed") e.textContent = j.started ? ` · ${fmtDur(((j.ended || Date.now()) - j.started) / 1000)}` : "";
    else if (k === "fbytes") {
      const f = (j.files || [])[Number(e.dataset.file)];
      if (f) e.textContent = j.unit === "items" ? `${f.done} / ${f.total ?? "?"}` : f.total != null && f.done >= f.total ? fmtSize(f.total) : `${fmtSize(f.done)}${f.total ? " / " + fmtSize(f.total) : ""}`;
    } else if (k === "spark") e.innerHTML = spark(j.hist);
  });
  const others = new Map(J.others.map((o) => [String(o.id), o]));
  document.querySelectorAll("[data-oth]").forEach((e) => {
    const o = others.get(e.dataset.oth);
    if (!o) return;
    const k = e.dataset.f;
    if (k === "bytes") e.textContent = fmtSize(o.done);
    else if (k === "speed") e.textContent = fmtSpeed(o.speed);
    else if (k === "spark") e.innerHTML = spark(o.hist);
  });
  document.querySelectorAll(".mini-ring[data-job]").forEach((r) => {
    const j = byId.get(r.dataset.job);
    if (!j || r.classList.contains("pop")) return;
    r.querySelector(".arc").style.strokeDashoffset = String(RING_C * (1 - jobPct(j)));
    r.classList.toggle("stalled", j.state === "stalled");
  });
  const run = J.list.filter(live);
  const sp = $("act").querySelector('[data-tot="speed"]');
  if (sp) {
    sp.textContent = fmtSpeed(run.reduce((s, j) => s + (j.speed || 0), 0) + J.others.reduce((s, o) => s + (o.speed || 0), 0));
    const all = [...run, ...J.others];
    const tot = Array.from({ length: 60 }, (_, i) => all.reduce((s, x) => s + ((x.hist || [])[(x.hist || []).length - 60 + i] || 0), 0));
    $("act").querySelector('[data-tot="spark"]').innerHTML = spark(tot, 70, 20);
  }
  document.querySelectorAll("#tree .row").forEach((r) => { const n = r._node; if (n && n.type === "job") { const j = byId.get(String(n.job.id)); if (j) r.querySelector(".sz").textContent = jobShort(j); } });
  renderCapsule();
  wakeFlow();
}
async function jobDo(what, id) {
  try {
    if (what === "cancel") await api(`/api/jobs/${id}`, { method: "DELETE" });
    else await api(`/api/jobs/${id}/${what}`, { method: "POST" });
    if (what === "retry") snack("refresh", "retrying");
    if (what === "cancel") snack("close", "cancelled");
  } catch (e) { snack("warn", e.message, true); }
  loadJobs();
}
function setupActivity() {
  $("capsule").onclick = () => openActivity(!J.open);
  const act = $("act");
  act.addEventListener("click", (e) => {
    if (e.target.closest("#act-close")) { J.pinned = false; openActivity(false); return; }
    if (e.target.closest("#act-pin")) { J.pinned = !J.pinned; renderActivity(); return; }
    if (e.target.closest("#act-new")) { openPrefetch({}); return; }
    if (e.target.closest("#act-jobs")) { if (!J.pinned) openActivity(false); setSection("jobs", ["running"]); return; }
    const jb = e.target.closest("[data-job-do]");
    if (jb) { jobDo(jb.dataset.jobDo, jb.dataset.id); return; }
    const row = e.target.closest(".arow[data-id]:not(.queued)");
    if (row) {
      const id = Number(row.dataset.id);
      J.expanded.has(id) ? J.expanded.delete(id) : J.expanded.add(id);
      row.classList.toggle("open");
      paintLive();
    }
  });
  // queued jobs: drag to reorder
  let dragId = null;
  act.addEventListener("dragstart", (e) => { const r = e.target.closest(".arow.queued"); if (!r) return; dragId = r.dataset.id; r.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; });
  act.addEventListener("dragover", (e) => {
    const q = $("queue");
    if (!dragId || !q || !q.contains(e.target)) return;
    e.preventDefault();
    const rows = [...q.querySelectorAll(".arow.queued:not(.dragging)")];
    const after = rows.find((r) => { const b = r.getBoundingClientRect(); return e.clientY < b.top + b.height / 2; });
    const dragged = q.querySelector(".dragging");
    if (dragged) (after ? q.insertBefore(dragged, after) : q.appendChild(dragged));
  });
  act.addEventListener("dragend", async () => {
    const q = $("queue");
    dragId = null;
    if (!q) return;
    const ids = [...q.querySelectorAll(".arow.queued")].map((r) => Number(r.dataset.id));
    try { await api("/api/jobs/order", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids }) }); } catch (e) {}
    loadJobs();
  });
  document.addEventListener("pointerdown", (e) => {
    if (J.open && !J.pinned && !act.contains(e.target) && !$("capsule").contains(e.target) && !e.target.closest(".menu, dialog")) openActivity(false);
  });
}

// ---------- the flow: dashes travelling along the branch to a node a download is filling ----------

function onJobBranch(depth, key) {
  if (V.section !== "tree") return null;
  return J.list.find((j) => live(j) && j.path && viewPath("tree", j.path)[depth] === key && V.path.slice(0, depth).every((k, i) => viewPath("tree", j.path)[i] === k)) || null;
}
let flowRaf = 0, flowLast = 0, flowOff = 0;
function wakeFlow() { if (!flowRaf && !document.hidden) flowRaf = requestAnimationFrame(flowStep); }
function flowStep(t) {
  flowRaf = 0;
  const paths = [...LINKS.values()].filter((p) => p._job && p._job.state === "running");
  if (!paths.length || still()) { flowLast = 0; return; }
  const dt = flowLast ? Math.min(0.1, (t - flowLast) / 1000) : 0;
  flowLast = t;
  const j = J.list.find((x) => x.id === paths[0]._job.id) || paths[0]._job;
  flowOff -= dt * (14 + Math.min(70, (j.speed || 0) / 1e6 * 1.4));
  paths.forEach((p) => (p.style.strokeDashoffset = String(flowOff)));
  flowRaf = requestAnimationFrame(flowStep);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) wakeFlow(); });

// ---------- the Jobs section: running / queued / done / failed, then the jobs ----------

function jobsRoot() {
  const root = mk(null, "", { type: "jobsroot", name: "jobs", glyph: "swap_vert" });
  const hist = (J.history || []).filter((h) => !J.list.some((j) => j.id === h.id));
  const all = [...J.list, ...hist];
  const groups = [
    ["running", "play", "Running", (j) => live(j)],
    ["queued", "schedule", "Queued", (j) => j.state === "queued"],
    ["done", "check", "Done", (j) => j.state === "done" || j.state === "cancelled"],
    ["failed", "error", "Failed", (j) => j.state === "failed"],
  ];
  return withKids(root, groups.map(([k, g, name, f]) => {
    const n = mk(root, k, { type: "jobgroup", name, glyph: g, acc: k === "failed" ? "none" : "ctr" });
    const list = all.filter(f).sort((a, b) => (k === "queued" ? a.order - b.order : b.id - a.id));
    withKids(n, list.map((j) => mk(n, String(j.id), { type: "job", name: j.title, glyph: jobGlyph(j), acc: ACC[j.cache] || "ctr", job: j })));
    n.sizeText = String(n.children.length);
    return n;
  }));
}
function jobsOverviewHtml() {
  const c = (f) => J.list.filter(f).length;
  return `${head({ glyph: "swap_vert", name: "Jobs" }, "Prefetch, import, delete, rescans. Two run at a time; the rest queue.")}
    <div class="facts">${fact("play", `${c((j) => j.state === "running")} running`)}${fact("warn", `${c((j) => j.state === "stalled")} stalled`, "", c((j) => j.state === "stalled") ? "warnf" : "")}${fact("schedule", `${c((j) => j.state === "queued")} queued`)}${fact("error", `${c((j) => j.state === "failed")} failed`, "", c((j) => j.state === "failed") ? "errf" : "")}</div>
    <div class="d-actions"><button class="pbtn primary" data-do="new-prefetch">${svg("plus")}Add</button><button class="pbtn" data-do="activity">${svg("swap_vert")}Activity</button></div>`;
}
async function jobHtml(n) {
  let j = n.job;
  try { j = await api(`/api/jobs/${j.id}`); } catch (e) {}
  const f = [fact("alt_route", esc(j.proxy || "direct"), "route")];
  if (j.started) f.push(fact("schedule", `started ${fmtClock(j.started)}`));
  if (j.ended) f.push(fact(j.state === "failed" ? "error" : "check", `${j.state} ${fmtAgo(j.ended)} · took ${fmtDur(((j.ended || 0) - (j.started || j.ended)) / 1000)}`));
  if (j.error) f.push(fact("error", esc(j.error), "", "errf wide"));
  const files = (j.files || []).length ? sec(j.unit === "items" ? "Progress" : "Files", "draft", `<div class="tbl">${j.files.map((x, i) => `<div class="tr t-file"><span>${svg("draft")}</span><span class="ell" ${tipAttrs(x.name)}>${esc(x.name)}</span><span class="r" data-job="${j.id}" data-file="${i}" data-f="fbytes"></span><span></span><div class="bar-p ${j.state === "stalled" ? "stalled" : j.state === "done" ? "done" : ""}" data-job="${j.id}" data-file="${i}"><i></i></div></div>`).join("")}</div>`, `<span data-job="${j.id}" data-f="line"></span>`) : "";
  const log = j.log && j.log.length ? sec("Log", "draft", `<pre class="card-text mono">${esc(j.log.join("\n"))}</pre>`) : "";
  const btns = [];
  if (["stalled", "failed", "cancelled"].includes(j.state)) btns.push(`<button class="pbtn primary" data-job-do="retry" data-id="${j.id}">${svg("refresh")}Retry</button>`);
  if (["running", "stalled", "queued"].includes(j.state)) btns.push(`<button class="pbtn" data-job-do="cancel" data-id="${j.id}">${svg("close")}Cancel</button>`);
  if (j.path && j.kind !== "delete") btns.push(`<button class="pbtn" data-open-path="${esc(JSON.stringify(j.path))}">${svg("account_tree")}Open in the tree</button>`);
  return `${head({ glyph: jobGlyph(j), name: j.title }, `${j.kind} · ${j.state}`)}<div class="d-actions">${btns.join("")}</div><div class="facts">${f.join("")}</div>${files}${log}`;
}
/** In a node's detail: the jobs working on it right now, with a bar per file. */
function jobSection(n) {
  const js = J.list.filter((j) => (live(j) || j.state === "queued") && related(j.path, n.path) && j.path.length >= 2);
  return js.map((j) => sec(j.state === "stalled" ? "Stalled" : j.state === "queued" ? "Queued" : j.kind === "delete" ? "Deleting" : "Downloading", j.state === "stalled" ? "warn" : "cloud_download",
    `<div class="tbl">${(j.files || []).map((f, i) => `<div class="tr t-file"><span>${svg("draft")}</span><span class="ell" ${tipAttrs(f.name)}>${esc(f.name)}</span><span class="r" data-job="${j.id}" data-file="${i}" data-f="fbytes"></span><span></span>
      <div class="bar-p ${j.state === "stalled" ? "stalled" : ""}" data-job="${j.id}" data-file="${i}"><i></i></div></div>`).join("")}</div>
    <div class="d-actions">${j.state === "stalled" ? `<button class="pbtn primary" data-job-do="retry" data-id="${j.id}">${svg("refresh")}Retry</button>` : ""}<button class="pbtn" data-job-do="cancel" data-id="${j.id}">${svg("close")}Cancel</button></div>`,
    `<span data-job="${j.id}" data-f="line"></span>`)).join("");
}

// ---------- dialogs: prefetch, copy, import, delete ----------

function dialog(html, onOpen) {
  const dlg = $("dlg");
  $("dlg-body").innerHTML = html;
  if (!dlg.open) dlg.showModal();
  if (onOpen) onOpen(dlg);
  return dlg;
}
async function submitJob(body, ok) {
  try {
    const j = await api("/api/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    $("dlg").close();
    snack(ok, j.state === "queued" ? "queued" : "started");
    loadJobs();
    return j;
  } catch (e) {
    const err = $("dlg-err");
    if (err) { err.hidden = false; err.querySelector("span").textContent = e.message; } else snack("warn", e.message, true);
    return null;
  }
}
const PLATS = ["linux/amd64", "linux/arm64", "windows/amd64"];
function hfChoices(files) {
  return files.map((f) => `<label class="hf-choice"><input type="checkbox" value="${esc(f.name)}"><span>${esc(f.name)}</span><small>${f.size == null ? "" : fmtSize(f.size)}</small></label>`).join("");
}
const checkedHf = (box) => [...box.querySelectorAll("input:checked")].map((x) => x.value);

async function openHfFiles(path, mode) {
  let rev;
  try { rev = await api(`/api/item?${qs(path)}`); }
  catch (e) { snack("warn", e.message, true); return; }
  const del = mode === "delete";
  const confirm = `${path[2]}@${rev.name}`;
  const files = (rev.children || []).filter((f) => del ? f.state !== "none" : f.state !== "full")
    .map((f) => ({ name: f.name, size: del ? f.size : f.full }));
  const title = del ? "Delete selected files" : "Download selected files";
  dialog(`<div class="dlg-head">${svg(del ? "del" : "cloud_download")}<b>${title}</b></div>
    <div class="snip-note">${esc(confirm)}</div>
    <div class="hf-choices" id="hf-list">${hfChoices(files)}</div>
    ${del ? `<div class="snip-note">Olah stops briefly to remove the selected files. Type <b>${esc(confirm)}</b> to confirm.</div>
      <label class="field"><input id="hf-confirm" autocomplete="off" spellcheck="false" aria-label="Confirm revision"></label>` : ""}
    <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
    <div class="dlg-btns"><span id="hf-count"></span><span class="spacer"></span><button class="pbtn" id="hf-no">Cancel</button>
      <button class="pbtn ${del ? "danger" : "primary"}" id="hf-go" disabled>${del ? "Delete" : "Download"}</button></div>`, (dlg) => {
    const list = $("hf-list"), go = $("hf-go");
    const update = () => {
      const count = checkedHf(list).length;
      $("hf-count").textContent = `${count} selected`;
      go.disabled = !count || (del && $("hf-confirm").value.trim() !== confirm);
    };
    list.onchange = update;
    if (del) $("hf-confirm").oninput = update;
    update();
    $("hf-no").onclick = () => dlg.close();
    go.onclick = async () => {
      go.disabled = true;
      const files = checkedHf(list);
      let native_exports;
      if (del) {
        try {
          const query = new URLSearchParams(qs(path));
          files.forEach(f => query.append("file", f));
          const preview = await api(`/api/delete-preview?${query}`);
          native_exports = preview.native_exports;
          if (native_exports?.length && !window.confirm(preview.note)) { update(); return; }
        } catch (e) { snack("warn", e.message, true); update(); return; }
      }
      const j = await submitJob({ kind: mode, path, files, ...(del ? { confirm, native_exports } : {}) }, del ? "del" : "cloud_download");
      if (!j) update();
    };
  });
}
/** Add: a new image, project or repo into its cache, downloaded or only indexed (its card in the
 * tree, Download on the card later). */
function openPrefetch(pre) {
  if (pre.kind === "import") return openImport();
  const kind = pre.kind || "container";
  const indexes = (TREE.children || []).find((c) => c.key === "python");
  const ixNames = indexes && indexes.children ? indexes.children.map((c) => c.key) : ["pypi"];
  dialog(`<div class="dlg-head">${svg("plus")}<b>Add</b></div>
    ${getTabs(kind)}
    <form id="pf" class="pform" data-kind="${kind}">
      <div class="pk" data-pk="container">
        ${upNames("registry").length ? `<label class="field">${svg("link")}<select id="pf-from"><option value="">from: the registry named in the reference</option>${upNames("registry").map((u) => `<option value="${esc(u)}" ${pre.from === u ? "selected" : ""}>from: ${esc(u)} (ours)</option>`).join("")}</select></label>` : ""}
        <label class="field">${svg("deployed_code")}<input id="pf-ref" placeholder="nginx:1.29 · ghcr.io/owner/image:tag" spellcheck="false" value="${esc(pre.ref || "")}"></label>
        <div class="checks">${PLATS.map((p) => `<label class="check"><input type="checkbox" name="plat" value="${p}" ${(pre.platforms || ["linux/amd64"]).includes(p) ? "checked" : ""}><span>${p}</span></label>`).join("")}</div>
      </div>
      <div class="pk" data-pk="python">
        <label class="field area">${svg("data_object")}<textarea id="pf-req" rows="3" placeholder="torch==2.9.1&#10;fastapi[standard]" spellcheck="false">${esc(pre.requirements || "")}</textarea></label>
        <div class="row3">
          <label class="field">${svg("dns")}<select id="pf-ix">${ixNames.map((x) => `<option ${x === (pre.index || "pypi") ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>
          <label class="field">${svg("data_object")}<select id="pf-py">${["3.11", "3.12", "3.13", "3.14"].map((x) => `<option ${x === (pre.python || "3.12") ? "selected" : ""}>${x}</option>`).join("")}</select></label>
          <label class="field">${svg("desktop_windows")}<select id="pf-plat">${[["linux", "Linux x86_64"], ["windows", "Windows (PC)"], ["mac", "Mac arm64"]].map(([v, l]) => `<option value="${v}" ${v === (pre.platform || "linux") ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        </div>
      </div>
      <div class="pk" data-pk="hf">
        <label class="field">${svg("neurology")}<input id="pf-repo" placeholder="Systran/faster-whisper-large-v3" spellcheck="false" value="${esc(pre.repo || "")}"></label>
        <div class="row3">
          <label class="field">${svg("commit")}<input id="pf-rev" placeholder="main" spellcheck="false" value="${esc(pre.revision || "")}"></label>
          <label class="field">${svg("filter")}<input id="pf-inc" placeholder="include: *.safetensors onnx/*" spellcheck="false" value="${esc((pre.include || []).join(" "))}"></label>
          <label class="field">${svg("close")}<input id="pf-exc" placeholder="exclude: *.bin" spellcheck="false" value="${esc((pre.exclude || []).join(" "))}"></label>
        </div>
        <label class="check"><input type="checkbox" id="pf-ds" ${pre.type === "datasets" ? "checked" : ""}><span>a dataset</span></label>
        <label class="check"><input type="checkbox" id="pf-select"><span>Choose files to download</span></label>
        <div id="pf-picker" hidden><button type="button" class="pbtn" id="pf-list">Load file list</button>
          <span class="snip-note" id="pf-status" role="status"></span><div class="hf-choices" id="pf-files"></div></div>
      </div>
      <div class="snip-note">Index only puts its card in the tree (details, files, sizes) without the big download: Download on the card gets it later.</div>
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="pf-no">Cancel</button><span class="spacer"></span><button type="button" class="pbtn" id="pf-idx">${svg("edit_note")}Index only</button><button class="pbtn primary" id="pf-go">${svg("cloud_download")}Add and download</button></div>
    </form>`, (dlg) => {
    const form = $("pf");
    const toggle = $("pf-select"), choices = $("pf-files"), load = $("pf-list"), status = $("pf-status");
    let lookup = 0, revision = null;
    const target = () => ({ repo: $("pf-repo").value, revision: $("pf-rev").value || "main", type: $("pf-ds").checked ? "datasets" : "models" });
    const sync = () => {
      const selecting = toggle.checked && form.dataset.kind === "hf";
      $("pf-go").disabled = $("pf-idx").disabled = selecting && (!revision || !checkedHf(choices).length);
      $("pf-picker").hidden = !toggle.checked;
      $("pf-inc").disabled = $("pf-exc").disabled = toggle.checked;
    };
    const reset = () => {
      lookup++; revision = null; choices.replaceChildren(); status.textContent = ""; load.disabled = false; sync();
    };
    load.onclick = async () => {
      reset();
      const request = lookup;
      load.disabled = true; status.textContent = "Loading files…";
      try {
        const data = await jsonPost("/api/hf/files", "POST", target());
        if (request !== lookup || !form.isConnected) return;
        revision = data.revision; choices.innerHTML = hfChoices(data.files);
        status.textContent = data.files.length ? "Select files to download." : "No files in this revision.";
      } catch (e) {
        if (request === lookup) status.textContent = e.message;
      } finally {
        if (request === lookup && form.isConnected) { load.disabled = false; sync(); }
      }
    };
    toggle.onchange = () => { reset(); if (toggle.checked && target().repo.trim()) load.click(); };
    for (const id of ["pf-repo", "pf-rev", "pf-ds"]) $(id).oninput = reset;
    choices.onchange = sync;
    const show = (k) => {
      form.dataset.kind = k;
      sync();
      dlg.querySelectorAll(".tab[data-pk]").forEach((t) => t.setAttribute("aria-selected", String(t.dataset.pk === k)));
      form.querySelectorAll(".pk").forEach((p) => (p.hidden = p.dataset.pk !== k));
      placeInk(dlg.querySelector(".tabs"));
      const first = form.querySelector(`.pk[data-pk="${k}"] input, .pk[data-pk="${k}"] textarea`);
      if (first) first.focus();
    };
    dlg.querySelectorAll(".tab[data-pk]").forEach((t) => (t.onclick = () => (t.dataset.pk === "import" ? openImport() : show(t.dataset.pk))));
    show(kind);
    $("pf-no").onclick = () => dlg.close();
    const add = (only) => {
      const k = form.dataset.kind;
      const words = (id) => $(id).value.split(/[\s,]+/).filter(Boolean);
      const how = only ? { only: "index" } : {};
      const glyph = only ? "plus" : "cloud_download";
      const from = $("pf-from") ? $("pf-from").value : "";
      if (k === "container") submitJob({ kind: "prefetch-container", ref: from ? `${from}/${$("pf-ref").value.trim()}` : $("pf-ref").value, platforms: [...form.querySelectorAll('input[name="plat"]:checked')].map((x) => x.value), ...how }, glyph);
      else if (k === "python") submitJob({ kind: "prefetch-python", requirements: $("pf-req").value, index: $("pf-ix").value, python: $("pf-py").value, platform: $("pf-plat").value, ...how }, glyph);
      else {
        const files = checkedHf(choices);
        if (toggle.checked && (!revision || !files.length)) return;
        const selection = toggle.checked ? { revision, files } : { include: words("pf-inc"), exclude: words("pf-exc") };
        submitJob({ kind: "prefetch-hf", ...target(), ...selection, ...how }, glyph);
      }
    };
    form.onsubmit = (e) => { e.preventDefault(); add(false); };
    $("pf-idx").onclick = () => add(true);
  });
}
/** The tabs of the download dialog: into a cache (three kinds), or an archive into local/. */
function getTabs(kind) {
  return `<div class="tabs" role="tablist">${[["container", "Container"], ["python", "Python"], ["hf", "Hugging Face"], ["import", "Import archive"]].map(([k, l]) => `<button class="tab" role="tab" data-pk="${k}" aria-selected="${k === kind}">${l}</button>`).join("")}<span class="ink"></span></div>`;
}
/** The bar's Add adds to what is open: an upstream, a proxy, else something into a cache. */
function addHere() {
  if (V.section === "upstreams") openAddUpstream();
  else if (V.section === "proxies") openAddProxy();
  else openPrefetch(prefetchHere());
}
/** The bar's Add starts on the kind of what is open (and its Python index). */
function prefetchHere() {
  const cur = V.section === "tree" ? current() : null;
  if (!cur || cur.type === "root") return {};
  if (cur.path[0] === "local") return { kind: "import" };
  const from = cur.path[0] === "containers" && upNames("registry").includes(cur.path[1]) ? cur.path[1] : undefined;
  return { kind: { containers: "container", python: "python", hf: "hf" }[cur.path[0]] || "container", index: cur.path[0] === "python" ? cur.path[1] : undefined, from };
}
function openCopy(n) {
  const tag = n.type === "tag" ? n : (n.children || [])[0];
  const repo = n.type === "tag" ? n.parent : n;
  const ref = `${n.path[1]}/${repo.name}:${tag ? tag.name : "latest"}`;
  dialog(`<div class="dlg-head">${svg("inventory_2")}<b>Copy into local images</b></div>
    <div class="snip-note">A copy in local/ that does not depend on ${esc(n.path[1])}: kept when the upstream changes or goes away.</div>
    <form id="cp" class="pform">
      <label class="field">${svg("deployed_code")}<input id="cp-ref" value="${esc(ref)}" spellcheck="false"></label>
      <div class="row3"><label class="field">${svg("inventory_2")}<input id="cp-name" value="${esc(repo.name.split("/").pop())}" spellcheck="false" aria-label="name under local/"></label>
      <label class="field">${svg("sell")}<input id="cp-tag" value="${esc(tag ? tag.name : "latest")}" spellcheck="false" aria-label="tag"></label></div>
      <div class="checks">${PLATS.slice(0, 2).map((p) => `<label class="check"><input type="checkbox" name="plat" value="${p}" ${p === "linux/amd64" ? "checked" : ""}><span>${p}</span></label>`).join("")}</div>
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="cp-no">Cancel</button><button class="pbtn primary">${svg("inventory_2")}Copy</button></div>
    </form>`, (dlg) => {
    $("cp-no").onclick = () => dlg.close();
    $("cp").onsubmit = (e) => {
      e.preventDefault();
      submitJob({ kind: "copy", ref: $("cp-ref").value, name: $("cp-name").value, tag: $("cp-tag").value, platforms: [...$("cp").querySelectorAll('input[name="plat"]:checked')].map((x) => x.value) }, "inventory_2");
    };
  });
}
/** Import: the archive goes up as the request body (XHR for an upload bar), then a job pushes it. */
function openImport() {
  dialog(`<div class="dlg-head">${svg("plus")}<b>Add</b></div>
    ${getTabs("import")}
    <div class="snip-note">A <code>docker save</code> or OCI archive (.tar) becomes local/&lt;name&gt;:&lt;tag&gt;.</div>
    <form id="im" class="pform">
      <label class="filepick" id="im-pick">${svg("upload")}<span class="fp-t"><b>Choose an archive</b><small>or drop a .tar here</small></span><span class="pbtn tonal">Browse</span><input id="im-file" type="file" accept=".tar,application/x-tar"></label>
      <div class="row3"><label class="field">${svg("inventory_2")}<input id="im-name" placeholder="name, e.g. tool" spellcheck="false"></label>
      <label class="field">${svg("sell")}<input id="im-tag" placeholder="tag, e.g. v1.0.0" spellcheck="false"></label></div>
      <div class="bar-p" id="im-bar" hidden><i></i></div>
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="im-no">Cancel</button><button class="pbtn primary" id="im-go">${svg("upload")}Upload</button></div>
    </form>`, (dlg) => {
    let xhr = null;
    dlg.querySelectorAll(".tab[data-pk]").forEach((t) => (t.onclick = () => { if (t.dataset.pk !== "import") openPrefetch({ kind: t.dataset.pk }); }));
    placeInk(dlg.querySelector(".tabs"));
    $("im-no").onclick = () => { if (xhr) xhr.abort(); dlg.close(); };
    const pick = $("im-pick");
    $("im-file").onchange = () => {
      const f = $("im-file").files[0];
      pick.classList.toggle("has", !!f);
      pick.querySelector(".fp-t").innerHTML = f ? `<b>${esc(f.name)}</b><small>${fmtSize(f.size)}</small>` : "<b>Choose an archive</b><small>or drop a .tar here</small>";
      if (f && !$("im-name").value) $("im-name").value = f.name.replace(/\.tar$/, "").replace(/[^a-z0-9._-]+/gi, "-").toLowerCase();
    };
    pick.ondragover = (e) => { e.preventDefault(); pick.classList.add("over"); };
    pick.ondragleave = () => pick.classList.remove("over");
    pick.ondrop = (e) => {
      e.preventDefault();
      pick.classList.remove("over");
      if (e.dataTransfer.files.length) { $("im-file").files = e.dataTransfer.files; $("im-file").onchange(); }
    };
    $("im").onsubmit = (e) => {
      e.preventDefault();
      const f = $("im-file").files[0];
      const err = (m) => { $("dlg-err").hidden = false; $("dlg-err").querySelector("span").textContent = m; };
      if (!f) return err("pick an archive");
      xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/import?name=${encodeURIComponent($("im-name").value)}&tag=${encodeURIComponent($("im-tag").value)}`);
      xhr.setRequestHeader("X-Panel", "1");
      xhr.setRequestHeader("Content-Type", "application/x-tar");
      $("im-bar").hidden = false;
      $("im-go").disabled = true;
      xhr.upload.onprogress = (ev) => { if (ev.lengthComputable) $("im-bar").querySelector("i").style.width = `${(ev.loaded / ev.total * 100).toFixed(1)}%`; };
      xhr.onload = () => {
        $("im-go").disabled = false;
        let r = {};
        try { r = JSON.parse(xhr.responseText); } catch (x) {}
        if (xhr.status !== 200) return err(r.error || String(xhr.status));
        dlg.close();
        snack("upload", "uploaded: pushing");
        loadJobs();
      };
      xhr.onerror = () => { $("im-go").disabled = false; err("upload failed"); };
      xhr.send(f);
    };
  });
}
async function openDelete(n) {
  let p;
  try { p = await api(`/api/delete-preview?${qs(n.path)}`); } catch (e) { snack("warn", e.message, true); return; }
  dialog(`<div class="dlg-head">${svg("del")}<b>${esc(p.confirm)}</b></div>
    <div><div class="freed">${fmtSize(p.freed)}</div><div class="snip-note">freed${p.shared ? ` · ${fmtSize(p.shared)} shared with what stays is kept` : ""}</div></div>
    <div class="warnbox ${p.permanent ? "err" : "info"}">${svg(p.permanent ? "warn" : "info")}<span>${esc(p.note)}</span></div>
    <label class="field">${svg("edit_note")}<input id="del-confirm" autocomplete="off" spellcheck="false" placeholder="${esc(p.confirm)}" aria-label="type the name to confirm"></label>
    <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
    <div class="dlg-btns"><button class="pbtn" id="del-no">Cancel</button><button class="pbtn danger" id="del-yes" disabled>${svg("del")}Delete</button></div>`, (dlg) => {
    const input = $("del-confirm"), yes = $("del-yes");
    input.focus();
    input.oninput = () => (yes.disabled = input.value.trim() !== p.confirm);
    input.onkeydown = (e) => { if (e.key === "Enter" && !yes.disabled) yes.click(); };
    $("del-no").onclick = () => dlg.close();
    yes.onclick = async () => {
      const j = await submitJob({ kind: "delete", path: n.path, native_exports: p.native_exports, confirm: input.value.trim() }, "del");
      if (!j) return;
      // the row falls once the job is done and the rescan has it gone; until then it shows the job's ring
    };
  });
}
async function dockerHubCheck(btn) {
  btn.disabled = true;
  try {
    const r = await api("/api/accounts/dockerhub/allowance", { method: "POST" });
    const out = $("hub-allowance");
    if (out) out.innerHTML = `${svg("check_circle")}<span>${esc(r.remaining || "?")} of ${esc(r.limit || "?")} pulls left${r.window ? ` per ${Math.round(Number(r.window) / 3600)} h` : ""} (${r.as ? `as ${esc(r.as)}` : "anonymous, this IP"}) · checked ${fmtClock(r.checked)}</span>`;
  } catch (e) { snack("warn", e.message, true); }
  btn.disabled = false;
}

// ======================================================================
// proxies. The caches download through the egress (mihomo); the panel keeps its proxies,
// groups and rules and hands mihomo the config. Live numbers come as "egress-live" events.

const EG = { data: null, live: {} };
const TYPE_GLYPH = { direct: "chev", http: "link", socks5: "lock", vless: "shield", trojan: "shield", ss: "shield", vmess: "shield", hysteria2: "shield", openvpn: "key" };

async function loadEgress() {
  try { EG.data = await api("/api/proxies"); } catch (e) { EG.data = null; snack("warn", e.message, true); }
  return EG.data;
}
function proxyHealth(p) {
  const l = EG.live[p.name] || p.live || {};
  if (!p.enabled) return { dot: "off", text: "off" };
  if (p.type === "direct") return { dot: "ok", text: l.speed ? fmtSpeed(l.speed) : "direct" };
  if (l.alive === false) return { dot: "bad", text: "down" };
  return { dot: l.alive ? "ok" : "off", text: l.delay ? `${l.delay} ms` : "—" };
}
function proxiesRoot() {
  const d = EG.data || { proxies: [], groups: [], rules: [] };
  const root = mk(null, "", { type: "proxroot", name: "proxies", glyph: "alt_route" });
  const list = mk(root, "proxies", { type: "plist", name: "Proxies", glyph: "dns" });
  withKids(list, d.proxies.map((p) => { const h = proxyHealth(p); return mk(list, p.name, { type: "proxy", name: p.name, glyph: TYPE_GLYPH[p.type] || "shield", sub: p.type, info: p, health: h.dot, sizeText: h.text }); }));
  list.sizeText = String(d.proxies.length);
  const groups = mk(root, "groups", { type: "pgroups", name: "Groups", glyph: "alt_route" });
  withKids(groups, d.groups.map((g) => mk(groups, g.name, { type: "pgroup", name: g.name, glyph: "alt_route", sub: g.now ? `→ ${g.now}` : "", info: g, sizeText: g.mode })));
  groups.sizeText = String(d.groups.length);
  const rules = mk(root, "rules", { type: "rules", name: "Rules", glyph: "filter", sizeText: String(d.rules.length) });
  return withKids(root, [list, groups, rules]);
}
function targetsList() {
  const d = EG.data || { proxies: [], groups: [] };
  return ["direct", ...d.groups.map((g) => g.name), ...d.proxies.filter((p) => p.type !== "direct").map((p) => p.name)];
}
function egressStatus() {
  const s = (EG.data || {}).status || {};
  if (!(EG.data || {}).enabled) return fact("info", "no egress configured here (PANEL_EGRESS_URL): rules are kept, nothing is applied", "", "wide");
  return s.ok === false ? fact("error", esc(s.error || "egress not answering"), "", "errf wide")
    : fact("check_circle", `mihomo ${esc(s.version || "")}${s.applied ? ` · config applied ${fmtAgo(s.applied)}` : ""}`, "the egress", "wide");
}
function proxOverviewHtml() {
  const d = EG.data || { proxies: [], groups: [], failovers: [] };
  const fo = d.failovers && d.failovers.length
    ? sec("Failovers", "alt_route", `<div class="tbl">${d.failovers.map((f) => `<div class="tr t-rule"><span class="k">${fmtClock(f.t)}</span><span class="ell">${esc(f.group)}: ${esc(f.from)}</span><span>${svg("chev")}</span><span class="r">${esc(f.to)}</span></div>`).join("")}</div>`)
    : "";
  return `${head({ glyph: "alt_route", name: "Proxies" }, "Every cache downloads through the egress; rules pick the route, groups fail over.")}
    <div class="d-actions"><button class="pbtn primary" data-eg="add-proxy">${svg("plus")}Add a proxy</button><button class="pbtn" data-eg="add-group">${svg("alt_route")}Add a group</button></div>
    <div class="facts">${egressStatus()}${d.canStoreLogins ? "" : fact("warn", "PANEL_SECRET_KEY is not set: proxies with a login cannot be stored", "", "warnf wide")}</div>
    <div class="facts">${d.proxies.map((p) => { const h = proxyHealth(p); return fact(h.dot === "bad" ? "error" : h.dot === "ok" ? "check_circle" : "info", `${esc(p.name)} · <span data-egl="${esc(p.name)}">${esc(h.text)}</span>`, p.type, h.dot === "bad" ? "errf" : ""); }).join("")}</div>
    ${fo}`;
}
function proxyHtml(n) {
  const p = n.raw, l = EG.live[p.name] || p.live || {};
  const h = proxyHealth(p);
  const opts = Object.entries(p.options || {}).map(([k, v]) => `<div class="tr t-kv"><span class="k">${esc(k)}</span><span class="v">${esc(typeof v === "object" ? JSON.stringify(v) : v)}</span></div>`).join("");
  const btns = p.builtin ? `<button class="pbtn" data-eg="check" data-name="${esc(p.name)}">${svg("refresh")}Check now</button>` : `
    <button class="pbtn" data-eg="check" data-name="${esc(p.name)}">${svg("refresh")}Check now</button>
    <button class="pbtn" data-eg="toggle" data-name="${esc(p.name)}">${svg(p.enabled ? "close" : "check")}${p.enabled ? "Turn off" : "Turn on"}</button>
    <button class="pbtn" data-eg="edit" data-name="${esc(p.name)}">${svg("edit_note")}${p.type === "openvpn" ? "Config · login" : "Notes · login"}</button>
    <button class="pbtn danger" data-eg="delete-proxy" data-name="${esc(p.name)}">${svg("del")}Delete</button>`;
  const vpn = p.type === "openvpn" ? ovpnState(p) : "";
  return `${head(n, p.builtin ? "no proxy: direct route" : p.type === "openvpn" ? `OpenVPN · ${((p.options || {}).remotes || []).map((r) => `${r.host}:${r.port}`).join(", ")}` : `${p.type} · ${p.server}:${p.port}`)}
    <div class="d-actions">${btns}</div>
    ${p.notes ? `<div class="warnbox info">${svg("info")}<span>${esc(p.notes)}</span></div>` : ""}${vpn}
    <div class="facts">${fact(h.dot === "bad" ? "error" : "check_circle", `<span data-egl="${esc(p.name)}">${esc(h.text)}</span>`, "health · last latency", h.dot === "bad" ? "errf" : "")}
      ${fact("swap_vert", `<span data-egc="${esc(p.name)}">${l.conns || 0}</span> connections · <span data-egs="${esc(p.name)}">${fmtSpeed(l.speed || 0)}</span>`)}
      ${fact("storage", `<span data-egt="${esc(p.name)}">${fmtSize(l.today || 0)}</span> today`)}
      ${p.builtin ? "" : fact("lock", p.loginSet ? "login: set (never shown)" : "no login")}</div>
    ${sec("Throughput", "swap_vert", `<div data-egspark="${esc(p.name)}">${spark((EG.live[p.name] || {}).spark || l.spark || [], 280, 44)}</div>`)}
    ${p.usedBy && p.usedBy.length ? sec("Used by", "link", `<div class="tags">${p.usedBy.map((u) => `<span class="tagc">${svg("alt_route")}${esc(u)}</span>`).join("")}</div>`) : ""}
    ${opts ? sec("Settings", "memory", `<div class="tbl">${opts}</div>`) : ""}`;
}
/** The OpenVPN slot's own word: up since, connecting, down and why, off; its log folded. */
function ovpnState(p) {
  const v = p.vpn || {};
  const words = { up: `tunnel up${v.since ? ` since ${fmtClock(v.since)}` : ""}`, connecting: "connecting…", off: p.enabled ? "starting…" : "off: the container idles",
    down: `tunnel down${v.why ? `: ${v.why}` : ""}`, unknown: "the container has not answered yet" }[v.state] || v.state;
  const cls = v.state === "up" ? "" : v.state === "down" ? "errf" : "";
  const remotes = ((p.options || {}).remotes || []).map((r) => `${r.host}:${r.port}${r.proto ? `/${r.proto}` : ""}`).join(" · ");
  return `<div class="facts">${fact(v.state === "up" ? "check_circle" : v.state === "down" ? "error" : "schedule", esc(words), "the OpenVPN container (cache-vpn)", `wide ${cls}`)}
      ${fact("dns", esc(remotes || "—"), "its servers")}${fact("person", (p.options || {}).username ? `login: ${esc(p.options.username)}` : "no login")}</div>
    ${v.log && v.log.length ? fold("Log", "draft", `<pre class="vpn-log">${esc(v.log.join("\n"))}</pre>`, "cache-vpn") : ""}`;
}
function pgroupsHtml() {
  return `${head({ glyph: "alt_route", name: "Groups" }, "An ordered list of proxies: fallback (first healthy wins), url-test (lowest latency) or select.")}
    <div class="d-actions"><button class="pbtn primary" data-eg="add-group">${svg("plus")}Add a group</button></div>`;
}
function groupForm(g, isNew) {
  const all = targetsList().filter((t) => t !== g.name);
  return `<form id="gf" class="pform" data-new="${isNew ? 1 : ""}">
      ${isNew ? `<label class="field">${svg("alt_route")}<input id="gf-name" placeholder="name, e.g. eu-exit" spellcheck="false"></label>` : ""}
      <label class="field">${svg("sort")}<select id="gf-mode">${["fallback", "url-test", "select"].map((m) => `<option ${m === (g.mode || "fallback") ? "selected" : ""}>${m}</option>`).join("")}</select></label>
      <div class="tbl" id="gf-members">${(g.members || []).map((m) => memberRow(m)).join("")}</div>
      <div class="row3"><label class="field">${svg("plus")}<select id="gf-add"><option value="">add a member…</option>${all.map((t) => `<option>${esc(t)}</option>`).join("")}</select></label></div>
      <label class="field">${svg("link")}<input id="gf-url" placeholder="health-check URL, e.g. https://huggingface.co/api/whoami-v2" spellcheck="false" value="${esc(g.url || "")}"></label>
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns">${isNew ? "" : `<button type="button" class="pbtn danger" data-eg="delete-group" data-name="${esc(g.name)}">${svg("del")}Delete</button><span class="spacer"></span>`}<button class="pbtn primary">${svg("check")}Save</button></div>
    </form>`;
}
const memberRow = (m) => `<div class="tr t-mem" data-m="${esc(m)}"><span class="k">${svg("drag")}</span><span class="ell">${esc(m)}</span><button type="button" class="icon-btn sm" data-mv="up" ${tipAttrs("earlier")}>${svg("top")}</button><button type="button" class="icon-btn sm" data-mv="rm" ${tipAttrs("remove")}>${svg("close")}</button></div>`;
function pgroupHtml(n) {
  const g = n.raw;
  return `${head(n, `${g.mode}${g.now ? ` · now ${g.now}` : ""}`)}${sec("Settings", "alt_route", groupForm(g, false))}`;
}
function ruleRow(r) {
  const ups = Object.keys((EG.data || {}).upstreams || {});
  const t = targetsList();
  return `<div class="tr t-redit" data-kind="${r.kind}">
    <select class="r-kind">${[["upstream", "upstream"], ["host", "host"], ["default", "everything else"]].map(([v, l]) => `<option value="${v}" ${v === r.kind ? "selected" : ""}>${l}</option>`).join("")}</select>
    ${r.kind === "upstream" ? `<select class="r-match">${ups.map((u) => `<option ${u === r.match ? "selected" : ""}>${esc(u)}</option>`).join("")}</select>`
      : r.kind === "host" ? `<input class="r-match" value="${esc(r.match)}" placeholder="*.hf.co" spellcheck="false">` : `<span class="snip-note">—</span>`}
    <span>${svg("chev")}</span>
    <select class="r-target">${t.map((x) => `<option ${x === r.target ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
    <span class="r-btns"><button type="button" class="icon-btn sm" data-rv="up" ${tipAttrs("earlier")}>${svg("top")}</button><button type="button" class="icon-btn sm" data-rv="rm" ${tipAttrs("remove")}>${svg("close")}</button></span></div>`;
}
function rulesHtml(n) {
  const d = EG.data || { rules: [], upstreams: {} };
  const rows = d.rules.filter((r) => r.kind !== "default");
  const def = d.rules.find((r) => r.kind === "default") || { kind: "default", match: "", target: "direct" };
  return `${head(n, "First match wins. An upstream stands for all the hosts it reaches (redirects included).")}
    ${sec("Rules", "filter", `<div class="tbl" id="rules">${rows.map(ruleRow).join("")}${ruleRow(def)}</div>
      <div class="d-actions"><button class="pbtn" data-eg="rule-add">${svg("plus")}Add a rule</button><span class="spacer"></span><button class="pbtn primary" data-eg="rules-save">${svg("check")}Save</button></div>
      <div class="warnbox err" id="rules-err" hidden>${svg("error")}<span></span></div>`)}
    ${sec("Test a rule", "search", `<label class="field">${svg("link")}<input id="rule-test" placeholder="https://us.aws.cdn.hf.co/…" spellcheck="false"></label>
      <div class="d-actions"><button class="pbtn" data-eg="rule-test">${svg("play")}Test</button></div><div class="snip-note" id="rule-out"></div>`)}
    ${sec("Upstreams", "dns", `<div class="tbl">${Object.entries(d.upstreams || {}).map(([u, hosts]) => `<div class="tr t-kv"><span class="k">${esc(u)}</span><span class="v">${esc(hosts.join(" · "))}</span></div>`).join("")}</div>`)}`;
}
function readRules() {
  return [...document.querySelectorAll("#rules .t-redit")].map((r) => ({
    kind: r.querySelector(".r-kind").value,
    match: r.querySelector(".r-match") ? r.querySelector(".r-match").value : "",
    target: r.querySelector(".r-target").value,
  }));
}
/** New data: the columns follow; a form being edited (rules, a group) is left alone unless we saved it. */
function refreshProxies(fromEvent) {
  ROOTS.proxies = proxiesRoot();
  if (V.section !== "proxies") return;
  V.root = ROOTS.proxies;
  render({ quiet: true, detail: false });
  const cur = current();
  if (!(fromEvent && ["rules", "pgroup"].includes(cur.type))) renderDetail(cur, { quietDetail: true });
}
async function egressDo(fn, ok) {
  try {
    const r = await fn();
    EG.data = r;
    snack("check", ok);
    refreshProxies();
    return r;
  } catch (e) {
    snack("warn", e.message, true);
    return null;
  }
}
const jsonPost = (url, method, body) => api(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
function openAddProxy() {
  const canLogin = (EG.data || {}).canStoreLogins;
  const ovpnSlot = ((EG.data || {}).proxies || []).find((x) => x.type === "openvpn");
  dialog(`<div class="dlg-head">${svg("alt_route")}<b>Add a proxy</b></div>
    <div class="tabs" role="tablist"><button class="tab" data-ap="link" aria-selected="true">Paste a link</button><button class="tab" data-ap="fields" aria-selected="false">Fields</button><button class="tab" data-ap="ovpn" aria-selected="false">OpenVPN</button><span class="ink"></span></div>
    <form id="ap" class="pform" data-mode="link">
      <div class="pk" data-ap="link">
        <label class="field area">${svg("link")}<textarea id="ap-link" rows="3" placeholder="vless://…  trojan://…  ss://…  hysteria2://…  socks5://…&#10;or a subscription URL (fetched once, through the egress)" spellcheck="false"></textarea></label>
        <div class="snip-note">The link is taken apart and its secret parts stored encrypted; it is never shown again.</div>
      </div>
      <div class="pk" data-ap="fields" hidden>
        <div class="row3"><label class="field">${svg("shield")}<select id="ap-type">${["http", "socks5", "vless", "trojan", "ss", "vmess", "hysteria2"].map((t) => `<option>${t}</option>`).join("")}</select></label>
          <label class="field">${svg("tag")}<input id="ap-name" placeholder="name" spellcheck="false"></label></div>
        <div class="row3"><label class="field">${svg("dns")}<input id="ap-server" placeholder="server" spellcheck="false"></label>
          <label class="field">${svg("tag")}<input id="ap-port" placeholder="port" inputmode="numeric"></label></div>
        <div class="row3"><label class="field">${svg("person")}<input id="ap-user" placeholder="user (http, socks5)" autocomplete="off"></label>
          <label class="field">${svg("lock")}<input id="ap-secret" type="password" placeholder="password / uuid: write-only" autocomplete="new-password"></label></div>
      </div>
      <div class="pk" data-ap="ovpn" hidden>${ovpnSlot ? `<div class="warnbox info">${svg("info")}<span>One OpenVPN slot, and <b>${esc(ovpnSlot.name)}</b> has it: change its config there, or delete it first.</span></div>` : `
        <label class="filepick" id="ap-ovpn-pick">${svg("upload")}<span class="fp-t"><b>Choose an .ovpn file</b><small>or drop it here, or paste it below</small></span><span class="pbtn tonal">Browse</span><input id="ap-ovpn-file" type="file" accept=".ovpn,.conf,text/plain"></label>
        <label class="field area">${svg("lock")}<textarea id="ap-ovpn" rows="4" placeholder="client&#10;remote vpn.example.com 1194&#10;<ca>…</ca>" spellcheck="false"></textarea></label>
        <div class="row3"><label class="field">${svg("tag")}<input id="ap-oname" placeholder="name, e.g. corp-vpn" spellcheck="false"></label>
          <label class="field">${svg("person")}<input id="ap-ouser" placeholder="user (if it asks)" autocomplete="off"></label></div>
        <label class="field">${svg("lock")}<input id="ap-opass" type="password" placeholder="password (if it asks): write-only" autocomplete="new-password"></label>
        <div class="snip-note">Certificates inline (&lt;ca&gt;…&lt;/ca&gt;). Scripts and plugins in it are removed. It runs in its own container: when the tunnel is down, nothing goes out around it.</div>`}
      </div>
      <label class="field">${svg("edit_note")}<input id="ap-notes" placeholder="notes, e.g. family VPN: fallback only" spellcheck="false"></label>
      ${canLogin ? "" : `<div class="warnbox">${svg("warn")}<span>PANEL_SECRET_KEY is not set: only proxies without a login can be added.</span></div>`}
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="ap-no">Cancel</button><button class="pbtn primary">${svg("plus")}Add</button></div>
    </form>`, (dlg) => {
    const form = $("ap");
    dlg.querySelectorAll(".tab[data-ap]").forEach((t) => (t.onclick = () => {
      form.dataset.mode = t.dataset.ap;
      dlg.querySelectorAll(".tab[data-ap]").forEach((x) => x.setAttribute("aria-selected", String(x === t)));
      form.querySelectorAll(".pk[data-ap]").forEach((p) => (p.hidden = p.dataset.ap !== t.dataset.ap));
      placeInk(dlg.querySelector(".tabs"));
    }));
    placeInk(dlg.querySelector(".tabs"));
    $("ap-no").onclick = () => dlg.close();
    if ($("ap-ovpn-pick")) ovpnPicker($("ap-ovpn-pick"), $("ap-ovpn"));
    form.onsubmit = async (e) => {
      e.preventDefault();
      const notes = $("ap-notes").value;
      let body;
      if (form.dataset.mode === "ovpn") {
        if (ovpnSlot) return;
        body = { type: "openvpn", name: $("ap-oname").value.trim(), notes, options: { username: $("ap-ouser").value.trim() },
          secret: { ovpn: $("ap-ovpn").value, ...($("ap-opass").value ? { password: $("ap-opass").value } : {}) } };
      } else if (form.dataset.mode === "link") body = { link: $("ap-link").value, notes };
      else {
        const type = $("ap-type").value, secret = $("ap-secret").value;
        body = { type, name: $("ap-name").value, server: $("ap-server").value, port: Number($("ap-port").value), notes,
          options: $("ap-user").value ? { username: $("ap-user").value } : {},
          secret: secret ? { [["vless", "vmess"].includes(type) ? "uuid" : "password"]: secret } : {} };
      }
      try {
        EG.data = await jsonPost("/api/proxies", "POST", body);
        dlg.close();
        snack("check", `added: ${EG.data.result.join(", ")}`);
        refreshProxies();
        if (V.section === "proxies") select(["proxies", EG.data.result[0]]);
      } catch (err) { const box = dlg.querySelector("#dlg-err"); box.hidden = false; box.querySelector("span").textContent = err.message; }
    };
  });
}
function openGroup(g) {
  dialog(`<div class="dlg-head">${svg("alt_route")}<b>${g ? esc(g.name) : "Add a group"}</b></div>${groupForm(g || { members: ["direct"] }, !g)}`, (dlg) => wireGroupForm(dlg, g));
}
function wireGroupForm(root, g) {
  const form = root.querySelector("#gf");
  const list = form.querySelector("#gf-members");
  form.querySelector("#gf-add").onchange = (e) => { if (e.target.value) { list.insertAdjacentHTML("beforeend", memberRow(e.target.value)); e.target.value = ""; } };
  list.onclick = (e) => {
    const b = e.target.closest("[data-mv]");
    if (!b) return;
    const row = b.closest("[data-m]");
    if (b.dataset.mv === "rm") row.remove();
    else if (row.previousElementSibling) row.parentNode.insertBefore(row, row.previousElementSibling);
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const name = g ? g.name : form.querySelector("#gf-name").value.trim();
    const body = { new: !g, mode: form.querySelector("#gf-mode").value, url: form.querySelector("#gf-url").value, members: [...list.querySelectorAll("[data-m]")].map((r) => r.dataset.m) };
    try {
      EG.data = await jsonPost(`/api/groups/${encodeURIComponent(name)}`, "PUT", body);
      if ($("dlg").open) $("dlg").close();
      snack("check", "saved and applied");
      refreshProxies();
      if (V.section === "proxies") select(["groups", name]);
    } catch (err) {
      const box = form.querySelector("#dlg-err");
      box.hidden = false;
      box.querySelector("span").textContent = err.message;
    }
  };
}
/** A drop zone that reads an .ovpn into a textarea (it never leaves the browser until saved). */
function ovpnPicker(pick, area) {
  const input = pick.querySelector("input[type=file]");
  const take = async (f) => {
    if (!f) return;
    area.value = await f.text();
    pick.classList.add("has");
    pick.querySelector(".fp-t").innerHTML = `<b>${esc(f.name)}</b><small>${fmtSize(f.size)} · read here, sent when saved</small>`;
  };
  input.onchange = () => take(input.files[0]);
  pick.ondragover = (e) => { e.preventDefault(); pick.classList.add("over"); };
  pick.ondragleave = () => pick.classList.remove("over");
  pick.ondrop = (e) => { e.preventDefault(); pick.classList.remove("over"); take(e.dataTransfer.files[0]); };
}
function openEditOvpn(p) {
  const o = p.options || {};
  dialog(`<div class="dlg-head">${svg("lock")}<b>${esc(p.name)}</b></div>
    <form id="eo" class="pform">
      <label class="filepick" id="eo-pick">${svg("upload")}<span class="fp-t"><b>A new .ovpn file</b><small>or keep the stored one (never shown)</small></span><span class="pbtn tonal">Browse</span><input type="file" accept=".ovpn,.conf,text/plain"></label>
      <label class="field area">${svg("lock")}<textarea id="eo-ovpn" rows="3" placeholder="paste a new config, or leave empty to keep it" spellcheck="false"></textarea></label>
      <div class="row3"><label class="field">${svg("person")}<input id="eo-user" placeholder="user" autocomplete="off" value="${esc(o.username || "")}"></label>
        <label class="field">${svg("lock")}<input id="eo-pass" type="password" placeholder="${p.loginSet ? "password set: type to replace it" : "password"}" autocomplete="new-password"></label></div>
      <label class="field">${svg("edit_note")}<input id="eo-notes" value="${esc(p.notes || "")}" placeholder="notes" spellcheck="false"></label>
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="eo-no">Cancel</button><button class="pbtn primary">${svg("check")}Save and reconnect</button></div>
    </form>`, (dlg) => {
    ovpnPicker($("eo-pick"), $("eo-ovpn"));
    $("eo-no").onclick = () => dlg.close();
    $("eo").onsubmit = async (e) => {
      e.preventDefault();
      const secret = {};
      if ($("eo-ovpn").value.trim()) secret.ovpn = $("eo-ovpn").value;
      if ($("eo-pass").value) secret.password = $("eo-pass").value;
      const body = { notes: $("eo-notes").value, options: { username: $("eo-user").value.trim() }, ...(Object.keys(secret).length ? { secret } : {}) };
      const r = await egressDo(() => jsonPost(`/api/proxies/${encodeURIComponent(p.name)}`, "PUT", body), "saved; reconnecting");
      if (r) dlg.close();
    };
  });
}
function openEditProxy(p) {
  if (p.type === "openvpn") return openEditOvpn(p);
  dialog(`<div class="dlg-head">${svg("edit_note")}<b>${esc(p.name)}</b></div>
    <form id="ep" class="pform">
      <label class="field">${svg("edit_note")}<input id="ep-notes" value="${esc(p.notes || "")}" placeholder="notes" spellcheck="false"></label>
      <label class="field">${svg("lock")}<input id="ep-secret" type="password" placeholder="${p.loginSet ? "login set: type to replace it" : "password / uuid"}" autocomplete="new-password"></label>
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="ep-no">Cancel</button><button class="pbtn primary">${svg("check")}Save</button></div>
    </form>`, (dlg) => {
    $("ep-no").onclick = () => dlg.close();
    $("ep").onsubmit = async (e) => {
      e.preventDefault();
      const s = $("ep-secret").value;
      const body = { notes: $("ep-notes").value, ...(s ? { secret: { [["vless", "vmess"].includes(p.type) ? "uuid" : "password"]: s } } : {}) };
      const r = await egressDo(() => jsonPost(`/api/proxies/${encodeURIComponent(p.name)}`, "PUT", body), "saved and applied");
      if (r) dlg.close();
    };
  });
}
async function onEgressClick(e) {
  const b = e.target.closest("[data-eg]");
  if (!b) return false;
  const what = b.dataset.eg, name = b.dataset.name;
  const p = name && EG.data && EG.data.proxies.find((x) => x.name === name);
  if (what === "add-proxy") openAddProxy();
  else if (what === "add-group") openGroup(null);
  else if (what === "check") {
    try { const r = await jsonPost(`/api/proxies/${encodeURIComponent(name)}/check`, "POST", {}); snack(r.result.delay ? "check_circle" : "warn", r.result.delay ? `${name}: ${r.result.delay} ms` : `${name}: no answer`, !r.result.delay); }
    catch (err) { snack("warn", err.message, true); }
  } else if (what === "toggle" && p) egressDo(() => jsonPost(`/api/proxies/${encodeURIComponent(name)}`, "PUT", { enabled: !p.enabled }), p.enabled ? "turned off" : "turned on");
  else if (what === "edit" && p) openEditProxy(p);
  else if (what === "delete-proxy") { if (await egressDo(() => api(`/api/proxies/${encodeURIComponent(name)}`, { method: "DELETE" }), "deleted")) select(["proxies"]); }
  else if (what === "delete-group") { if ($("dlg").open) $("dlg").close(); if (await egressDo(() => api(`/api/groups/${encodeURIComponent(name)}`, { method: "DELETE" }), "deleted")) select(["groups"]); }
  else if (what === "rule-add") {
    const rows = $("rules");
    rows.lastElementChild.insertAdjacentHTML("beforebegin", ruleRow({ kind: "host", match: "", target: "direct" }));
  } else if (what === "rules-save") {
    const box = $("rules-err");
    try { EG.data = await jsonPost("/api/rules", "PUT", { rules: readRules() }); box.hidden = true; snack("check", "saved and applied"); refreshProxies(); }
    catch (err) { box.hidden = false; box.querySelector("span").textContent = err.message; }
  } else if (what === "rule-test") {
    try {
      const r = (await jsonPost("/api/rules/test", "POST", { url: $("rule-test").value })).result;
      const rule = r.rule ? (r.rule.kind === "default" ? "everything else" : `${r.rule.kind} ${r.rule.match}`) : "no rule";
      $("rule-out").textContent = `${r.host} → ${rule} → ${r.target}${r.now ? ` (now ${r.now})` : ""}${r.status !== undefined ? ` · HEAD ${r.status ?? r.error}${r.ms ? ` in ${r.ms} ms` : ""}` : ""}`;
    } catch (err) { $("rule-out").textContent = err.message; }
  }
  return true;
}
function onRulesChange(e) {
  const k = e.target.closest(".r-kind");
  if (k) {
    const row = k.closest(".t-redit");
    row.outerHTML = ruleRow({ kind: k.value, match: k.value === "upstream" ? Object.keys(EG.data.upstreams)[0] : "", target: row.querySelector(".r-target").value });
  }
}
function onRulesClick(e) {
  const b = e.target.closest("[data-rv]");
  if (!b) return;
  const row = b.closest(".t-redit");
  if (row.dataset.kind === "default") return;
  if (b.dataset.rv === "rm") row.remove();
  else if (row.previousElementSibling) row.parentNode.insertBefore(row, row.previousElementSibling);
}
/** Live numbers: rows and the open proxy's detail, without re-rendering. */
function applyEgressLive(d) {
  // the OpenVPN slot changed its state (connecting, up, down): its card says so
  const ov = EG.data && EG.data.proxies.find((x) => x.type === "openvpn");
  if (ov && d.vpn && ((ov.vpn || {}).state !== d.vpn.state || (ov.vpn || {}).since !== d.vpn.since)) {
    loadEgress().then(() => refreshProxies(true));
  }
  for (const [k, v] of Object.entries(d.live || {})) {
    const p = EG.data && EG.data.proxies.find((x) => x.name === k);
    const s = EG.live[k] || (EG.live[k] = { spark: ((p && p.live) || {}).spark || [] });
    Object.assign(s, v);
    s.spark = (s.spark || []).concat(v.speed || 0).slice(-300);
  }
  if (EG.data) {
    EG.data.status = d.status || EG.data.status;
    for (const g of EG.data.groups) if (d.now && d.now[g.name]) g.now = d.now[g.name];
  }
  if (V.section !== "proxies" || !EG.data) return;
  document.querySelectorAll("#tree .row").forEach((r) => {
    const n = r._node;
    if (!n || n.type !== "proxy") return;
    const h = proxyHealth(n.raw);
    r.querySelector(".sz").textContent = h.text;
    const dot = r.querySelector(".dotx");
    if (dot) dot.className = `dotx ${h.dot === "ok" ? "" : h.dot === "off" ? "warn" : "bad"}`;
  });
  for (const [k, s] of Object.entries(EG.live)) {
    const sel1 = (a) => document.querySelectorAll(`[${a}="${CSS.escape(k)}"]`);
    const p = EG.data.proxies.find((x) => x.name === k);
    if (p) sel1("data-egl").forEach((e) => (e.textContent = proxyHealth(p).text));
    sel1("data-egc").forEach((e) => (e.textContent = s.conns || 0));
    sel1("data-egs").forEach((e) => (e.textContent = fmtSpeed(s.speed || 0)));
    sel1("data-egt").forEach((e) => (e.textContent = fmtSize(s.today || 0)));
    sel1("data-egspark").forEach((e) => (e.innerHTML = spark(s.spark, 280, 44)));
  }
}

// ======================================================================
// our own upstreams. A Python index becomes a devpi mirror; a container registry is served by
// the panel's own pull-through. Both cache like the built-in ones and show in the tree.

const UP = { data: null };
const UP_GLYPH = { python: "data_object", registry: "deployed_code", hf: "neurology" };
const UP_KIND = { python: "Python index", registry: "container registry", hf: "Hugging Face" };
async function loadUpstreams() {
  try { UP.data = await api("/api/upstreams"); } catch (e) { UP.data = null; }
  return UP.data;
}
const upNames = (kind) => ((UP.data || {}).upstreams || []).filter((u) => u.kind === kind && u.enabled).map((u) => u.name);
const upDot = (u) => (!u.enabled ? "off" : u.ok === false ? "bad" : u.ok ? "ok" : "off");
const upWords = (u) => (!u.enabled ? "off" : u.ok === false ? "check failed" : u.ok ? "answers" : u.checked ? "not reachable" : "not checked");
function upstreamsRoot() {
  const d = UP.data || { upstreams: [], builtin: [] };
  const root = mk(null, "", { type: "uproot", name: "upstreams", glyph: "link" });
  const add = mk(root, "+add", { type: "uadd", name: "Add an upstream", glyph: "plus", sub: "Python index · registry", sizeText: "" });
  const mine = d.upstreams.map((u) => mk(root, u.name, { type: "upstream", name: u.name, glyph: UP_GLYPH[u.kind], sub: UP_KIND[u.kind], info: u, health: upDot(u), sizeText: upWords(u) }));
  const built = mk(root, "~builtin", { type: "ubuiltin", name: "Built in", glyph: "storage", sizeText: String(d.builtin.length) });
  withKids(built, d.builtin.map((b) => mk(built, b.name, { type: "ubuilt", name: b.name, glyph: UP_GLYPH[b.kind], sub: UP_KIND[b.kind], info: b, sizeText: "" })));
  return withKids(root, [add, ...mine, built]);
}
/** What an upstream cached (from the last scan): {size, items} or null. */
const upTreeNode = (u) => u.cached;
function upOverviewHtml() {
  const d = UP.data || { upstreams: [], builtin: [] };
  return `${head({ glyph: "link", name: "Upstreams" }, "Where the caches download from. Add your own: a Python index (a work Nexus, a private PyPI) or a container registry; they cache like the built-in ones.")}
    <div class="d-actions"><button class="pbtn primary" data-up="add">${svg("plus")}Add an upstream</button></div>
    <div class="facts">${d.canStoreLogins ? "" : fact("warn", "PANEL_SECRET_KEY is not set: upstreams with a login cannot be stored", "", "warnf wide")}
      ${d.upstreams.map((u) => fact(upDot(u) === "bad" ? "error" : UP_GLYPH[u.kind], `${esc(u.name)} · ${esc(upWords(u))}`, UP_KIND[u.kind], upDot(u) === "bad" ? "errf" : "")).join("")}
      ${d.upstreams.length ? "" : fact("info", "No custom upstreams configured.", "", "wide")}</div>
    <div class="snip-note">The cache server must reach an upstream itself: one behind a VPN that only a client runs is "not reachable from the server". Downloads go through the egress like every cache (a rule can pick a proxy per upstream).</div>`;
}
function upBuiltinHtml(n) {
  return `${head(n, "Part of the stack: changed in compose.yml and the Caddyfile (a deploy), not here.")}
    <div class="tbl">${(n.children || []).map((b) => `<div class="tr t-kv"><span class="k">${esc(b.name)}</span><span class="v">${esc(b.raw.url)}</span></div>`).join("")}</div>`;
}
function upBuiltHtml(n) {
  const b = n.raw;
  return `${head(n, `${UP_KIND[b.kind]} · built in`, ext(b.url, b.url.replace(/^https?:\/\//, "")))}
    ${routeSec(b)}${sec("Clients use", "link", snips([b.client]))}`;
}
/** Which proxy or group an upstream's downloads take: its own rule in the egress rules
 * ("<upstream> → <target>", first in the list), or none (the other rules decide). */
function routeSec(x) {
  const d = EG.data || {};
  if (!d.enabled) return "";
  const own = (d.rules || []).find((r) => r.kind === "upstream" && r.match === x.egress);
  const shared = x.egress !== x.name ? ` (the rule is for ${esc(x.egress)}${x.egress === "PyTorch" ? ": every PyTorch index" : ""})` : "";
  return sec("Route", "alt_route", `<div class="row3"><label class="field">${svg("alt_route")}<select data-route="${esc(x.egress)}">
      <option value="" ${own ? "" : "selected"}>as the rules say${!own && x.route ? ` (now ${esc(x.route)})` : ""}</option>
      ${targetsList().map((t) => `<option ${own && own.target === t ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
      <button class="pbtn" data-eg="add-proxy">${svg("plus")}New proxy</button></div>
    <div class="snip-note">${own ? `Its own rule: ${esc(x.egress)} → ${esc(own.target)}${x.route ? `, now through ${esc(x.route)}` : ""}.` : "No rule of its own: the Proxies rules decide."}${shared} All rules: Proxies.</div>`);
}
async function setRoute(sel) {
  const key = sel.dataset.route, target = sel.value;
  const rules = ((EG.data || {}).rules || []).filter((r) => !(r.kind === "upstream" && r.match === key));
  if (target) rules.unshift({ kind: "upstream", match: key, target });
  sel.disabled = true;
  try {
    EG.data = await jsonPost("/api/rules", "PUT", { rules });
    snack("check", target ? `${key} → ${target}: applied` : `${key}: as the rules say`);
    await loadUpstreams();
    refreshUpstreams();
    ROOTS.proxies = proxiesRoot();
  } catch (e) {
    snack("warn", e.message, true);
    sel.disabled = false;
  }
}
function upForm(u, isNew) {
  const d = UP.data || {};
  const kind = u.kind || "python";
  return `<form id="upf" class="pform" data-new="${isNew ? 1 : ""}">
      ${isNew ? `<div class="tabs" role="tablist">${[["python", "Python index"], ["registry", "Container registry"]].map(([k, l]) => `<button type="button" class="tab" data-uk="${k}" aria-selected="${k === kind}">${l}</button>`).join("")}<span class="ink"></span></div>
      <label class="field">${svg("link")}<input id="upf-name" placeholder="${kind === "python" ? "name, e.g. work-nexus (part of the client URL)" : "name with a dot, like a host: nexus.work"}" spellcheck="false" autocomplete="off"></label>` : ""}
      <label class="field">${svg("dns")}<input id="upf-url" placeholder="${kind === "python" ? "https://nexus.example.com/repository/pypi-proxy/simple/" : "https://registry.example.com"}" spellcheck="false" value="${esc(u.url || "")}"></label>
      <div class="row3"><label class="field">${svg("person")}<input id="upf-user" placeholder="user (optional)" spellcheck="false" autocomplete="off" value="${esc(u.user || "")}"></label>
      <label class="field">${svg("lock")}<input id="upf-token" type="password" placeholder="${u.loginSet ? "token set: type to replace it" : "token (optional)"}" autocomplete="new-password"></label></div>
      <label class="field area">${svg("edit_note")}<textarea id="upf-notes" rows="2" placeholder="notes, e.g. what it is for">${esc(u.notes || "")}</textarea></label>
      <div class="snip-note">Prefer a read-only token. It is checked online, stored encrypted${d.canStoreLogins ? "" : " (needs PANEL_SECRET_KEY)"} and never shown again.<span class="up-py" ${kind === "python" ? "" : "hidden"}> devpi keeps it in its index URL: never exposed to clients.</span></div>
      ${!isNew && u.loginSet ? `<label class="check"><input type="checkbox" id="upf-clear"><span>remove the stored login</span></label>` : ""}
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns">${isNew ? `<button type="button" class="pbtn" id="upf-no">Cancel</button>` : ""}<span class="spacer"></span><button class="pbtn primary">${svg("check")}${isNew ? "Check and add" : "Save and check"}</button></div>
    </form>`;
}
function upstreamHtml(n) {
  const u = n.raw;
  const t = upTreeNode(u);
  const f = [fact(upDot(u) === "bad" ? "error" : upDot(u) === "ok" ? "check_circle" : "info", esc(u.note || (u.enabled ? "not checked yet" : "off")), u.checked ? `checked ${new Date(u.checked).toLocaleString()}` : "", upDot(u) === "bad" ? "errf wide" : "wide"),
    fact("lock", u.loginSet ? `login: ${esc(u.user)} (token never shown)` : "anonymous"),
    fact("storage", t ? `${fmtSize(t.size)} cached · ${t.items} ${u.kind === "python" ? (t.items === 1 ? "project" : "projects") : (t.items === 1 ? "repository" : "repositories")}` : "nothing cached yet")];
  if (!u.enabled) f.push(fact("warn", "turned off: clients get 404, nothing is fetched", "", "warnf wide"));
  const tree = t ? `<button class="pbtn" data-up="tree" data-name="${esc(u.name)}">${svg("account_tree")}In the tree</button>` : "";
  const how = u.kind === "python"
    ? snips([`uv pip install --index-url ${u.client} <package>`, `pip install --index-url ${u.client} <package>`], "Or as an extra index next to PyPI: <code>--extra-index-url</code>.")
    : snips([`docker pull ${u.client}<image>:<tag>`], `Instead of ${esc(u.url.replace(/^https?:\/\//, ""))}/… pull ${esc(u.client)}…`);
  return `${head(n, `${UP_KIND[u.kind]} · ours`, ext(u.url, u.url.replace(/^https?:\/\//, "")))}
    <div class="d-actions"><button class="pbtn" data-up="check" data-name="${esc(u.name)}">${svg("refresh")}Check now</button>
      <button class="pbtn" data-up="toggle" data-name="${esc(u.name)}">${svg(u.enabled ? "close" : "check")}${u.enabled ? "Turn off" : "Turn on"}</button>${tree}
      <span class="spacer"></span><button class="pbtn danger" data-up="remove" data-name="${esc(u.name)}">${svg("del")}Remove</button></div>
    ${u.notes ? `<div class="warnbox info">${svg("info")}<span>${esc(u.notes)}</span></div>` : ""}
    <div class="facts">${f.join("")}</div>
    ${routeSec(u)}${sec("Clients use", "link", how)}
    ${sec("Settings", "edit_note", upForm(u, false))}`;
}
function readUpForm(f) {
  return { name: f.querySelector("#upf-name") ? f.querySelector("#upf-name").value : undefined, kind: f.dataset.kind,
    url: f.querySelector("#upf-url").value, user: f.querySelector("#upf-user").value, token: f.querySelector("#upf-token").value,
    notes: f.querySelector("#upf-notes").value, clearLogin: !!(f.querySelector("#upf-clear") || {}).checked };
}
async function upstreamDo(fn, ok) {
  try {
    const r = await fn();
    UP.data = r;
    const res = r.result || {};
    snack(res.ok === false ? "warn" : "check", [ok, res.note].filter(Boolean).join(" · "), res.ok === false);
    refreshUpstreams();
    return r;
  } catch (e) {
    const box = $("dlg-err");
    if (box && box.closest("form")) { box.hidden = false; box.querySelector("span").textContent = e.message; } else snack("warn", e.message, true);
    return null;
  }
}
/** New data: the columns follow; a settings form someone is typing into is left alone. */
function refreshUpstreams(fromEvent) {
  ROOTS.upstreams = upstreamsRoot();
  if (V.section !== "upstreams") return;
  V.root = ROOTS.upstreams;
  render({ quiet: true, detail: false });
  const f = $("upf");
  if (!(fromEvent && f && f.dataset.dirty)) renderDetail(current(), { quietDetail: true });
}
function wireUpstreamForm(d, u) {
  const f = d.querySelector("#upf");
  if (!f) return;
  f.dataset.kind = u.kind;
  f.oninput = () => (f.dataset.dirty = "1");
  f.onsubmit = async (e) => {
    e.preventDefault();
    const btn = f.querySelector("button.primary");
    btn.disabled = true;
    await upstreamDo(() => jsonPost(`/api/upstreams/${encodeURIComponent(u.name)}`, "PUT", readUpForm(f)), "saved");
    btn.disabled = false;
  };
}
function openAddUpstream(kind = "python") {
  dialog(`<div class="dlg-head">${svg("link")}<b>Add an upstream</b></div>${upForm({ kind }, true)}`, (dlg) => wireAddUpstream(dlg, kind, dlg));
}
/** The add form, in the dialog (dlg) or in the detail pane (the column's first row). Every lookup
 * goes through the form: both can be on the page at once. */
function wireAddUpstream(box, kind, dlg) {
  const f = box.querySelector("#upf");
  const q = (sel) => f.querySelector(sel);
  const show = (k) => {
    f.dataset.kind = k;
    f.querySelectorAll(".tab[data-uk]").forEach((t) => t.setAttribute("aria-selected", String(t.dataset.uk === k)));
    q("#upf-url").placeholder = k === "python" ? "https://nexus.example.com/repository/pypi-proxy/simple/" : "https://registry.example.com";
    q("#upf-name").placeholder = k === "python" ? "name, e.g. work-nexus (part of the client URL)" : "name with a dot, like a host: nexus.work";
    q(".up-py").hidden = k !== "python";
    placeInk(f.querySelector(".tabs"));
  };
  f.querySelectorAll(".tab[data-uk]").forEach((t) => (t.onclick = () => show(t.dataset.uk)));
  show(kind);
  if (dlg) q("#upf-name").focus();
  q("#upf-no").onclick = () => (dlg ? dlg.close() : select([]));
  f.onsubmit = async (e) => {
    e.preventDefault();
    const btn = q("button.primary");
    btn.disabled = true;
    const body = readUpForm(f);
    const err = q("#dlg-err");
    try {
      UP.data = await jsonPost("/api/upstreams", "POST", body);
      const res = UP.data.result || {};
      snack("check", ["added", res.note].filter(Boolean).join(" · "));
      if (dlg) dlg.close();
      if (V.section !== "upstreams") await setSection("upstreams", []);
      refreshUpstreams();
      select([body.name.trim().toLowerCase()]);
    } catch (ex) {
      err.hidden = false;
      err.querySelector("span").textContent = ex.message;
    }
    btn.disabled = false;
  };
}
function openRemoveUpstream(u) {
  const t = upTreeNode(u);
  dialog(`<div class="dlg-head">${svg("del")}<b>Remove ${esc(u.name)}</b></div>
    <form id="upr" class="pform">
      ${u.kind === "python"
        ? `<div class="warnbox err">${svg("warn")}<span>devpi's index root/${esc(u.name)} goes with it, and with it every file it cached${t ? ` (${fmtSize(t.size)})` : ""}. To keep them, turn it off instead.</span></div>`
        : `<label class="check"><input type="checkbox" id="upr-purge" ${t ? "" : "disabled"}><span>also delete what it cached${t ? ` (${fmtSize(t.size)})` : " (nothing)"}</span></label>
           <div class="snip-note">Kept, the images stay in the tree under Images / ${esc(u.name)} until deleted there; clients get 404.</div>`}
      <div class="warnbox err" id="dlg-err" hidden>${svg("error")}<span></span></div>
      <div class="dlg-btns"><button type="button" class="pbtn" id="upr-no">Cancel</button><button class="pbtn danger">${svg("del")}Remove</button></div>
    </form>`, (dlg) => {
    $("upr-no").onclick = () => dlg.close();
    $("upr").onsubmit = async (e) => {
      e.preventDefault();
      const purge = !!($("upr-purge") || {}).checked;
      const r = await upstreamDo(() => api(`/api/upstreams/${encodeURIComponent(u.name)}${purge ? "?purge=true" : ""}`, { method: "DELETE" }), "removed");
      if (r) { dlg.close(); select([]); if (purge) loadJobs(); }
    };
  });
}
async function onUpstreamClick(e) {
  const b = e.target.closest("[data-up]");
  const what = b.dataset.up, name = b.dataset.name;
  const u = name && UP.data && UP.data.upstreams.find((x) => x.name === name);
  if (what === "add") openAddUpstream();
  else if (what === "open") setSection("upstreams", [name]);
  else if (what === "tree" && u) openPath("tree", [u.kind === "python" ? "python" : "containers", name]);
  else if (what === "check" && u) { b.disabled = true; await upstreamDo(() => jsonPost(`/api/upstreams/${encodeURIComponent(name)}/check`, "POST", {}), "checked"); b.disabled = false; }
  else if (what === "toggle" && u) upstreamDo(() => jsonPost(`/api/upstreams/${encodeURIComponent(name)}/enable`, "POST", { on: !u.enabled }), u.enabled ? "turned off" : "turned on");
  else if (what === "remove" && u) openRemoveUpstream(u);
}

// ======================================================================
// cleanup. What could go, from the last scan, the usage counts and the pins; each finding
// leads to its item, whose delete shows what it frees.

const CL = { data: null };
async function loadCleanup() {
  try { CL.data = await api("/api/cleanup"); } catch (e) { CL.data = null; }
  return CL.data;
}
function cleanupRoot() {
  const d = CL.data || { groups: [] };
  const root = mk(null, "", { type: "clroot", name: "cleanup", glyph: "mop" });
  return withKids(root, d.groups.map((g) => {
    const gn = mk(root, g.key, { type: "clgroup", name: g.title, glyph: g.glyph, info: g, size: g.total, sizeText: fmtSize(g.total) });
    return withKids(gn, g.items.map((it, i) => mk(gn, String(i), { type: "clitem", name: it.name, sub: it.sub, glyph: g.glyph, info: it, size: it.size, sizeText: fmtSize(it.size) })));
  }));
}
function cleanupOverviewHtml() {
  const d = CL.data || { groups: [] };
  const total = d.groups.reduce((s, g) => s + g.total, 0);
  return `${head({ glyph: "mop", name: "Cleanup" }, "What could go. Nothing is deleted here: open an item, its delete shows what it frees. Pinned items never show up.")}
    <div class="facts">${fact("storage", `${fmtSize(total)} in ${d.groups.reduce((s, g) => s + g.count, 0)} findings`, "", "wide")}
      ${fact("history", d.counted >= 7 ? `use counted for ${d.counted} days` : `use counted for ${d.counted || 0} days: "not used" shows from day 7`, "Caddy's access log")}
      ${d.groups.map((g) => fact(g.glyph, `${esc(g.title)} · ${fmtSize(g.total)}`)).join("")}</div>
    <div class="d-actions"><button class="pbtn" data-do="cl-refresh">${svg("refresh")}Look again</button></div>`;
}
function cleanupItemHtml(n) {
  const it = n.raw;
  const f = [fact("storage", fmtSize(it.size), "on disk (shared layers: the delete preview tells exactly)")];
  if (it.fetched) f.push(fact("cloud_download", `cached ${fmtAgo(it.fetched)}`));
  f.push(fact("history", it.used ? `last used ${fmtAgo(it.used)}` : "not used since counting started"));
  return `${head(n, it.sub)}<div class="warnbox info">${svg(n.parent.glyph)}<span>${esc(n.parent.raw.why)}</span></div>
    <div class="facts">${f.join("")}</div>
    <div class="d-actions"><button class="pbtn primary" data-do="cl-open">${svg("account_tree")}Open in the tree</button><button class="pbtn danger" data-do="cl-delete">${svg("del")}Delete…</button>
      <button class="pbtn" data-do="cl-pin">${svg("keep")}Keep it (pin)</button></div>`;
}
async function refreshCleanup() {
  await loadCleanup();
  ROOTS.cleanup = cleanupRoot();
  if (V.section !== "cleanup") return;
  V.root = ROOTS.cleanup;
  render({ quiet: true, detail: false });
  renderDetail(current(), { quietDetail: true });
}

// ---------- start ----------

async function start() {
  try {
    [ME, SUMMARY] = await Promise.all([api("/api/me"), api("/api/summary"), loadEgress(), loadUpstreams()]);
    applyPublicUrls(SUMMARY);
  } catch (e) {
    if (e.message !== "login") document.body.innerHTML = `<main class="plain-main"><h1>The panel is not answering</h1><pre>${esc(e.message)}</pre></main>`;
    return;
  }
  freshTree();
  renderBar();
  setupTips();
  setupProblems();
  setupActivity();
  setupSearch();
  setupTouch();
  $("tree").addEventListener("click", onTreeClick);
  $("tree").addEventListener("scroll", scheduleLinks, { passive: true });
  followColumns();
  $("detail").addEventListener("click", onDetailClick);
  document.addEventListener("keydown", onKey);
  window.addEventListener("resize", () => { layoutCols(); scheduleLinks(); placeSheet(current()); });
  NARROW.addEventListener("change", () => render({ detail: false }));
  $("crumbs").addEventListener("click", (e) => { const c = e.target.closest(".crumb"); if (c) select(V.path.slice(0, Number(c.dataset.depth))); });

  // the path in the address opens the tree there: /tree/<cache>/<level>/..., /proxies/..., /accounts/..., /setup/...
  const parts = location.pathname.split("/").filter(Boolean).map(decodeURIComponent);
  const sec0 = SECTIONS.some((s) => s[0] === parts[0]) ? parts[0] : "tree";
  await setSection(sec0, []);
  if (parts.length > 1) await openPath(sec0, parts.slice(1));
  loadProblems(false);
  connect();
  loadJobs();
  // "scanned 3 min ago" stays true
  setInterval(() => { if (current() && current().type === "root") renderDetail(current(), { quietDetail: true }); }, 60000);
}

start();
