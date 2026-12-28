// 由 script.json + 配音清单生成全片时间轴 out/timeline.json（画面与音轨共用）
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
const ROOT = fileURLToPath(new URL('..', import.meta.url))
const script = JSON.parse(fs.readFileSync(ROOT + 'script.json', 'utf8'))
const man = JSON.parse(fs.readFileSync(ROOT + 'out/audio/manifest.json', 'utf8'))
const LEAD = 1.2, GAP = 0.32, SCENE_GAP = 0.9, TAIL = 3.5
// 字幕切分：按标点断句，展示时去掉标点。没有标点的长句不会硬切，超过 MAX 字会提醒
const MAX = 18
function chunks(text) {
  const parts = text.split(/[，。：；？！、,.;:?!]/).map(s => s.replace(/[“”"]/g, '').trim()).filter(Boolean)
  const out = []
  for (const p of parts) {
    const last = out.at(-1)
    if (last && (last + ' ' + p).length <= MAX && last.length < 8) out[out.length - 1] = last + ' ' + p
    else out.push(p)
  }
  return out
}
let t = LEAD, idx = 0
const scenes = [], lines = [], subs = []
for (const [si, s] of script.scenes.entries()) {
  if (si > 0) t += SCENE_GAP
  const sc = { id: s.id, title: s.title || null, start: t - 0.6, lines: [] }
  for (const l of s.lines) {
    const key = String(idx).padStart(2, '0')
    const m = man[key]
    if (!m) throw new Error('缺少配音 ' + key)
    const line = { i: idx, scene: s.id, text: l.text, start: +t.toFixed(3), end: +(t + m.dur).toFixed(3), wav: `out/audio/${key}.wav` }
    lines.push(line); sc.lines.push(idx)
    const cs = l.nosub ? [] : chunks(l.text), total = cs.reduce((a, c) => a + c.length, 0)
    let ct = t
    for (const c of cs) { const d = m.dur * c.length / total; subs.push({ text: c, start: +ct.toFixed(3), end: +(ct + d).toFixed(3) }); ct += d }
    t += m.dur + GAP; idx++
  }
  scenes.push(sc)
}
for (let i = 0; i < scenes.length; i++) scenes[i].end = i + 1 < scenes.length ? scenes[i + 1].start : +(t + TAIL).toFixed(3)
for (const s of subs) if (s.text.length > MAX) console.warn(`字幕超过 ${MAX} 字，给稿子加个标点：${s.text}`)
const duration = +(t + TAIL).toFixed(3)
fs.writeFileSync(ROOT + 'out/timeline.json', JSON.stringify({ duration, scenes, lines, subs }, null, 1))
console.log('总时长', duration.toFixed(1), 's，场景', scenes.length, '，句', lines.length, '，字幕', subs.length)
