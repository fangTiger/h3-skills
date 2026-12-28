// 原创吉祥物「小场记板」：像素风场记板，顶部珊瑚色斜纹拍板会开合，石板上一对大眼睛 + 两条小短腿
import { clamp, easeInOut, lerp } from './core.js'
const PX = 12
const COLS = 10, ROWS = 14
// 拍板（可开合，铰链在左下角）：O 描边 W 白 C 珊瑚
const CLAP = [
  'OOOOOOOOOO',
  'OWWCCWWCCO',
  'OOOOOOOOOO',
]
// 固定部分：第 3–13 行；K 石板 L 粉笔线
const BODY = [
  'OCCWWCCWWO',
  'OOOOOOOOOO',
  'OKKKKKKKKO',
  'OKKKKKKKKO',
  'OKKKKKKKKO',
  'OKKKKKKKKO',
  'OKLLLLLLKO',
  'OKKKKKKKKO',
  'OKLLLKLLKO',
  'OKKKKKKKKO',
  'OOOOOOOOOO',
]
const COL = { O: '#1f1e1c', W: '#f6f1e6', C: '#d9644a', K: '#3a3632', L: '#8f887b' }
const rects = (rows, y0) => rows.map((row, y) => [...row].map((c, x) => COL[c] ? `<rect x="${x * PX}" y="${(y + y0) * PX}" width="${PX + .5}" height="${PX + .5}" fill="${COL[c]}"/>` : '').join('')).join('')
function svg() {
  let r = `<g class="clap">${rects(CLAP, 0)}</g>` + rects(BODY, 3)
  // 两侧小手
  r += `<rect class="armL" x="${-PX}" y="${9 * PX}" width="${PX}" height="${PX}" fill="#1f1e1c"/>`
  r += `<rect class="armR" x="${COLS * PX}" y="${9 * PX}" width="${PX}" height="${PX}" fill="#1f1e1c"/>`
  // 腿
  r += `<rect class="legL" x="${2 * PX}" y="${ROWS * PX}" width="${PX}" height="${2 * PX}" fill="#1f1e1c"/>`
  r += `<rect class="legR" x="${7 * PX}" y="${ROWS * PX}" width="${PX}" height="${2 * PX}" fill="#1f1e1c"/>`
  // 眼睛：白色眼白 + 黑瞳孔（瞳孔随视线偏移）
  r += `<g class="eyes"><rect x="${2 * PX}" y="${5.6 * PX}" width="${2 * PX}" height="${2.2 * PX}" rx="3" fill="#fff"/><rect x="${6 * PX}" y="${5.6 * PX}" width="${2 * PX}" height="${2.2 * PX}" rx="3" fill="#fff"/>`
  r += `<g class="pupils"><rect x="${2.55 * PX}" y="${6.1 * PX}" width="${.95 * PX}" height="${1.3 * PX}" rx="2" fill="#1f1e1c"/><rect x="${6.55 * PX}" y="${6.1 * PX}" width="${.95 * PX}" height="${1.3 * PX}" rx="2" fill="#1f1e1c"/></g></g>`
  return `<svg width="${COLS * PX}" height="${(ROWS + 2) * PX}" viewBox="0 0 ${COLS * PX} ${(ROWS + 2) * PX}">${r}</svg>`
}

export class Mascot {
  constructor(layer) {
    this.el = document.createElement('div')
    this.el.className = 'mascot'
    this.el.innerHTML = '<div class="shadow"></div>' + svg()
    layer.append(this.el)
    this.eyes = this.el.querySelector('.eyes'); this.pupils = this.el.querySelector('.pupils')
    this.clap = this.el.querySelector('.clap')
    this.legL = this.el.querySelector('.legL'); this.legR = this.el.querySelector('.legR')
    this.armL = this.el.querySelector('.armL'); this.armR = this.el.querySelector('.armR')
    this.keys = []   // {t, x, y, s, look, hop, hide, wave}
  }
  /** 关键帧：在 t 秒开始走向 (x,y)；x,y 为脚底中心；hop 时拍板开合一次 */
  key(t, x, y, o = {}) { this.keys.push({ t, x, y, s: 1, look: 0, ...o }); this.keys.sort((a, b) => a.t - b.t) }
  update(t) {
    const ks = this.keys
    if (!ks.length) return
    let i = 0
    while (i + 1 < ks.length && ks[i + 1].t <= t) i++
    const k = ks[i], p = i > 0 ? ks[i - 1] : k
    const MOVE = Math.max(k.dur ?? .8, 1e-3)
    const m = k.t <= t ? clamp((t - k.t) / MOVE) : 1
    const e = easeInOut(m)
    const dist = Math.hypot(k.x - p.x, k.y - p.y)
    let x = lerp(p.x, k.x, e), y = lerp(p.y, k.y, e), s = lerp(p.s, k.s, e)
    let hopY = 0, tilt = 0, squash = 1, open = 0
    const moving = m > 0 && m < 1 && dist > 4
    if (moving) {
      const hops = Math.max(1, Math.round(dist / 160))
      hopY = -Math.abs(Math.sin(m * Math.PI * hops)) * 26
      tilt = Math.sign(k.x - p.x) * 6
      open = Math.abs(Math.sin(m * Math.PI * hops)) * 10
    }
    // 原地小跳（强调）：拍板张开再“啪”地合上
    if (k.hop) {
      const hp = clamp((t - k.t) / .45)
      hopY += -Math.sin(hp * Math.PI) * 34; squash = 1 + Math.sin(hp * Math.PI) * .06
      open = Math.max(open, Math.sin(Math.min(1, hp * 1.25) * Math.PI) * 30)
    }
    const breath = 1 + Math.sin(t * 2.6) * .018
    // 眨眼：约每 3.4 秒一次（绕眼睛中线压扁）
    const bp = (t % 3.4) / 3.4
    const blink = bp > .955 ? .12 : 1
    const look = lerp(p.look, k.look, e)
    this.eyes.setAttribute('transform', `translate(0 ${6.7 * PX * (1 - blink)}) scale(1 ${blink})`)
    this.pupils.setAttribute('transform', `translate(${look * 5} 0)`)
    this.clap.setAttribute('transform', `rotate(${-open} 0 ${3 * PX})`)
    // 走路摆腿
    const step = moving ? Math.sin(t * 22) * 4 : 0
    this.legL.setAttribute('y', ROWS * PX + Math.max(0, step))
    this.legR.setAttribute('y', ROWS * PX + Math.max(0, -step))
    // 挥手
    const wave = k.wave && t >= k.t ? Math.sin((t - k.t) * 12) * 6 - 8 : 0
    this.armR.setAttribute('y', 9 * PX + wave)
    const alpha = k.hide ? 1 - clamp((t - k.t) / .4) : (p.hide ? clamp((t - k.t) / .4) : 1)
    this.el.style.opacity = alpha
    this.el.style.left = (x - COLS * PX / 2) + 'px'
    this.el.style.top = (y - (ROWS + 2) * PX) + 'px'
    this.el.style.transform = `translateY(${hopY}px) rotate(${tilt}deg) scale(${s * breath / squash}, ${s * squash * (2 - breath)})`
  }
}
