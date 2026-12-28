// 通用界面零件：卡片、胶囊、标题、线性图标
import { h, place } from './core.js'

export const C = { coral: '#d9644a', blue: '#4f7fd6', purple: '#8f63d2', teal: '#2a9d86', mustard: '#d6a23a', ink: '#1f1e1c', grey: '#8a867d', green: '#3f9c6d' }

const P = {
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  cross: '<path d="M6 6l12 12M18 6L6 18"/>',
  doc: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 12h6M10 16h6"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  warn: '<path d="M12 3.5L2.8 20h18.4z"/><path d="M12 10v4.5M12 17.3v.2"/>',
  hand: '<path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V12m0-6.5V4a1.5 1.5 0 0 1 3 0v8m0-6a1.5 1.5 0 0 1 3 0v8.5A6.5 6.5 0 0 1 10.5 21 5.5 5.5 0 0 1 6 18.5L3.8 14a1.4 1.4 0 0 1 2.4-1.4L8 15"/>',
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7 14h10"/>',
  camera: '<path d="M4 7h3.5L9 5h6l1.5 2H20a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1z"/><circle cx="12" cy="12.5" r="3.6"/>',
  gavel: '<path d="M13.5 4.5l6 6M11 7l6 6M12.2 5.8l-3.4 3.4 6 6 3.4-3.4zM9.8 11.2L3 18"/><path d="M12 21h9"/>',
  helmet: '<path d="M3 17h18M4.5 17a7.5 7.5 0 0 1 15 0M10 6.6V10M14 6.6V10"/><path d="M10 6.6a6 6 0 0 1 4 0"/>',
  clipboard: '<rect x="5" y="4.5" width="14" height="17" rx="2"/><path d="M9 4.5V3h6v1.5M8.5 10h7M8.5 14h7M8.5 18h4"/>',
  nonet: '<path d="M2 8.5a15 15 0 0 1 20 0M5.5 12a10 10 0 0 1 13 0M9 15.5a5 5 0 0 1 6 0M12 19h.01"/><path d="M3 3l18 18" stroke="#d9644a"/>',
  image: '<rect x="3" y="4.5" width="18" height="15" rx="2"/><circle cx="8.5" cy="9.5" r="1.8"/><path d="M21 16l-5-5-9 8.5"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  download: '<path d="M12 4v11M7 10.5l5 5 5-5M4.5 19.5h15"/>',
  loop: '<path d="M20 12a8 8 0 0 1-14.3 4.9M4 12A8 8 0 0 1 18.3 7.1"/><path d="M18.5 3v4.3h-4.3M5.5 21v-4.3h4.3"/>',
  bolt: '<path d="M13 2.5L4.5 13.5H12l-1 8 8.5-11H12z"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7.5 4v16M16.5 4v16M3 9h4.5M3 15h4.5M16.5 9H21M16.5 15H21"/>',
  speaker: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  layout: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/>',
  cube: '<path d="M12 2.8l8 4.6v9.2l-8 4.6-8-4.6V7.4z"/><path d="M4 7.4l8 4.6 8-4.6M12 12v9.4"/>',
  test: '<path d="M9 3h6M10 3v6.5L4.8 18.5A1.7 1.7 0 0 0 6.3 21h11.4a1.7 1.7 0 0 0 1.5-2.5L14 9.5V3"/><path d="M7.5 14.5h9"/>',
  eye: '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/>',
  tool: '<path d="M14.5 6.5a4 4 0 0 0 5 5L12 19a2.1 2.1 0 0 1-3-3l7.5-7.5"/><path d="M14.5 6.5L17 4l3 3-2.5 2.5"/>',
  folder: '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>',
  pen: '<path d="M4 20l4.2-1 10.6-10.6a2.1 2.1 0 0 0-3-3L5.2 16z"/><path d="M14 7l3 3"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>',
  fire: '<path d="M12 21c-4 0-7-2.6-7-6.4 0-3.4 2.6-5.5 4-8.6.9 1.8 2 2.9 3.3 3.6C12.6 7 13.4 4.6 15 3c.6 3.6 4 6.2 4 11.1C19 18.2 16 21 12 21z"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  shield: '<path d="M12 3l7.5 3v5.5c0 4.6-3.2 8.3-7.5 9.5-4.3-1.2-7.5-4.9-7.5-9.5V6z"/>',
  grid: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>',
  coin: '<circle cx="12" cy="12" r="9"/><path d="M8.5 8l3.5 4.5L15.5 8M8.5 13h7M8.5 16h7M12 12.5V19"/>',
  ban: '<circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/>',
  play: '<path d="M7 4.5v15l12-7.5z"/>',
  ear: '<path d="M7 9a5 5 0 0 1 10 0c0 3-3 4-3 7a3 3 0 0 1-6 0"/><path d="M10 9.5a2 2 0 0 1 4 0"/>',
  crown: '<path d="M3.5 18h17l-1.5-10-4.5 4-2.5-6-2.5 6-4.5-4z"/>',
  users: '<circle cx="9" cy="8.5" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><circle cx="17" cy="9.5" r="2.8"/><path d="M16.5 14.6A5.5 5.5 0 0 1 21.5 20"/>',
  sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
}
export function ic(name, size = 34, color = 'currentColor', sw = 2) {
  const s = document.createElement('span')
  s.style.display = 'inline-flex'
  s.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${P[name] || ''}</svg>`
  return s
}

/** 白色卡片（中心锚点） */
export function card(x, y, w, hgt, kids = [], style = {}) {
  return place(h('div.card', { style: { width: w + 'px', height: hgt + 'px', ...style } }, kids), x, y)
}
/** 带彩色页签的身份卡：如 Agent */
export function idCard(x, y, w, hgt, color, en, cn, body = []) {
  const tab = h('div.tab', { style: { background: color, '--c': color } }, en, cn ? h('span.cn', {}, cn) : null)
  return card(x, y, w, hgt, [tab, h('div', { style: { padding: '34px 30px 20px', height: (hgt - 62) + 'px', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '14px' } }, body)])
}
export function pill(x, y, text, cls = '', kids = []) {
  return place(h('div.pill' + (cls ? '.' + cls : ''), {}, ...kids, text), x, y)
}
export function txt(x, y, html, style = {}) {
  return place(h('div', { html, style: { whiteSpace: 'nowrap', ...style } }), x, y)
}
/** 箭头：从 (x1,y1) 到 (x2,y2) */
export function arrow(x1, y1, x2, y2, color = '#2b2a28') {
  const len = Math.hypot(x2 - x1, y2 - y1), ang = Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI
  const el = h('div.arrow', { style: { left: x1 + 'px', top: y1 + 'px', width: (len - 14) + 'px', background: color } })
  el.style.setProperty('--ac', color)
  el.dataset.tf = ` rotate(${ang}deg)`
  el.style.transformOrigin = '0 50%'
  if (color !== '#2b2a28') el.classList.add('colored')
  el.style.setProperty('border-left-color', color)
  return el
}
/** 小节标题；给了 step 就在上方显示 STEP step / total */
export function title(text, step, total) {
  const wrap = h('div')
  if (step) wrap.append(h('div.step-no', {}, `STEP ${step} / ${total}`))
  wrap.append(h('div.title', {}, text))
  return wrap
}
