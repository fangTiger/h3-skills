// 入口：加载时间轴 → 构建场景 → 暴露 window.seek(t) 供逐帧渲染；?t=秒 可直接预览某一时刻
import { setTimeline, TL } from './core.js'
import { Mascot } from './mascot.js'

const SCENES = ['hook', 'step1', 'step2', 'step3', 'recap']

async function boot() {
  const tl = window.__TL || await (await fetch('out/timeline.json')).json()
  setTimeline(tl)
  const host = document.getElementById('scenes')
  const mascot = new Mascot(document.getElementById('mascot-layer'))
  const scenes = []
  for (const id of SCENES) {
    let mod
    try { mod = await import(`./scenes/${id}.js`) } catch (e) { console.warn('场景缺失', id, e.message); continue }
    const root = document.createElement('div')
    root.className = 'scene'; root.dataset.id = id
    host.append(root)
    scenes.push(mod.build(root, mascot))
  }
  const sub = document.getElementById('sub')
  const media = [...document.querySelectorAll('video')]
  window.seek = async (t) => {
    for (const s of scenes) s.update(t)
    mascot.update(t)
    const cur = TL.subs.find(s => t >= s.start && t < s.end + .12)
    sub.textContent = cur ? cur.text : ''
    // 视频素材按全局时间定位
    const waits = []
    for (const v of media) {
      if (v.dataset.at == null || !(v.duration > 0) || v.closest('.scene').style.display === 'none') continue
      const want = Math.max(0, Math.min(v.duration - .05, (t - +v.dataset.at) * (+v.dataset.rate || 1) + (+v.dataset.from || 0)))
      if (Math.abs(v.currentTime - want) > 1 / 240) waits.push(new Promise(r => { v.addEventListener('seeked', r, { once: true }); v.currentTime = want }))
    }
    await Promise.all(waits)
    await document.fonts.ready
  }
  await Promise.all([...document.images].map(im => im.complete ? 0 : new Promise(r => { im.onload = im.onerror = r })))
  await Promise.all(media.map(v => v.readyState >= 2 ? 0 : new Promise(r => { v.addEventListener('loadeddata', r, { once: true }); v.addEventListener('error', r, { once: true }); v.load() })))
  window.DURATION = TL.duration
  const q = new URLSearchParams(location.search).get('t')
  await window.seek(q ? +q : 0)
  window.READY = true
}
boot()
