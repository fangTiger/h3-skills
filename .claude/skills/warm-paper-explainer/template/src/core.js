// 动画核心：时间轴、缓动、元素工具。全片是 t（秒）的纯函数，便于逐帧确定性渲染
export const W = 1920, H = 1080
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x))
export const lerp = (a, b, k) => a + (b - a) * k
export const easeOut = x => 1 - Math.pow(1 - clamp(x), 3)
export const easeInOut = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2 }
export const back = x => { x = clamp(x); const c = 1.6; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2) }

export let TL = null
export function setTimeline(tl) { TL = tl }

/** 创建元素：h('div.card.big', {style}, children) */
export function h(sel, attrs = {}, ...kids) {
  const [tag, ...cls] = sel.split('.')
  const el = document.createElement(tag || 'div')
  if (cls.length) el.className = cls.join(' ')
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'style' && typeof v === 'object') Object.assign(el.style, v)
    else if (k === 'html') el.innerHTML = v
    else el.setAttribute(k, v)
  }
  for (const c of kids.flat()) if (c != null) el.append(c.nodeType ? c : document.createTextNode(c))
  return el
}
/** 绝对定位放置（以中心点为锚） */
export function place(el, x, y, extra = {}) {
  Object.assign(el.style, { position: 'absolute', left: x + 'px', top: y + 'px' }, extra)
  el.dataset.ax = 1
  return el
}

/** 场景上下文：cue(i) = 本场景第 i 句开始时间（全局秒） */
export class Scene {
  constructor(id, root) {
    this.id = id
    this.meta = TL.scenes.find(s => s.id === id)
    this.lines = this.meta.lines.map(i => TL.lines[i])
    this.root = root
    this.items = []
  }
  cue(i, off = 0) { const l = this.lines[Math.min(i, this.lines.length - 1)]; return l.start + off }
  /** 说到第 i 句里的某个词时的时间（按字数比例估算） */
  word(i, sub, off = 0) { const l = this.lines[i]; const k = l.text.indexOf(sub); return l.start + (l.end - l.start) * (k < 0 ? 0 : k / l.text.length) + off }
  cueEnd(i, off = 0) { return this.lines[Math.min(i, this.lines.length - 1)].end + off }
  get start() { return this.meta.start }
  get end() { return this.meta.end }
  /** 注册元素：在 at 秒入场，可选 out 秒退场；anim: 'up'|'pop'|'fade'|'left'|'right' */
  add(el, at, { out = null, anim = 'up', dur = .55, dist = 26 } = {}) {
    this.root.append(el)
    this.items.push({ el, at, out, anim, dur, dist })
    return el
  }
  /** 只注册动画、不移动节点（用于卡片内部的子元素） */
  fx(el, at, opts = {}) { const r = this.root; this.root = { append() {} }; this.add(el, at, opts); this.root = r; return el }
  /** 每帧刷新：场景整体在结束前 0.5s 淡出 */
  update(t) {
    const vis = t >= this.start - .05 && t <= this.end + .05
    this.root.style.display = vis ? 'block' : 'none'
    if (!vis) return false
    const sceneOut = 1 - easeInOut((t - (this.end - .55)) / .5)
    for (const it of this.items) {
      const pin = clamp((t - it.at) / it.dur)
      let pout = 1
      if (it.out != null) pout = 1 - easeInOut((t - it.out) / .4)
      const a = Math.min(easeOut(pin), pout, sceneOut)
      const base = it.el.dataset.ax ? 'translate(-50%,-50%) ' : ''
      let tf = ''
      if (it.anim === 'up') tf = `translateY(${(1 - easeOut(pin)) * it.dist}px)`
      else if (it.anim === 'pop') tf = `scale(${lerp(.6, 1, back(pin))})`
      else if (it.anim === 'left') tf = `translateX(${(1 - easeOut(pin)) * -it.dist * 2}px)`
      else if (it.anim === 'right') tf = `translateX(${(1 - easeOut(pin)) * it.dist * 2}px)`
      it.el.style.opacity = a.toFixed(3)
      it.el.style.transform = base + tf + (it.el.dataset.tf || '')
      it.el.style.visibility = a <= 0.001 ? 'hidden' : 'visible'
    }
    return true
  }
}

/** 数字滚动 */
export function countUp(el, from, to, t, at, dur = 1.2, fmt = v => Math.round(v)) {
  el.textContent = fmt(lerp(from, to, easeOut((t - at) / dur)))
}
/** 0..1 进度 */
export const prog = (t, at, dur = .5) => clamp((t - at) / dur)

/** SVG 描线进度（path 需设 pathLength=1） */
export function draw(path, p) { path.style.strokeDasharray = '1 1'; path.style.strokeDashoffset = String(1 - clamp(p)) }
/** 创建 SVG 覆盖层 */
export function svgLayer(w = 1920, hgt = 1080, inner = '') {
  const d = document.createElement('div')
  d.innerHTML = `<svg width="${w}" height="${hgt}" viewBox="0 0 ${w} ${hgt}" style="position:absolute;left:0;top:0;overflow:visible">${inner}</svg>`
  return d.firstChild
}
