// 第二步 画面跟着旁白走：时间轴铺开 → 播放头扫过 → 说到哪个词，哪个元素出来
import { h, Scene, prog, lerp } from '../core.js'
import { card, pill, ic, arrow, C, title } from '../ui.js'

export function build(root, M) {
  const s = new Scene('step2', root)
  s.add(title('画面跟着旁白走', 2, 3), s.cue(0, -.2), { anim: 'left' })
  // 时间轴：用本场景三句话真实的起止时间画出来
  const X = 330, W = 1260, t0 = s.cue(0), t1 = s.cueEnd(2)
  const at = t => X + W * (t - t0) / (t1 - t0)
  s.add(card(960, 700, 1380, 170), s.cue(0, .2), { anim: 'up' })
  const bars = s.lines.map((l, k) => {
    const x0 = at(l.start), w = at(l.end) - x0
    const el = h('div', { style: { position: 'absolute', left: x0 + 'px', top: '670px', width: w + 'px', height: '60px', borderRadius: '16px', color: '#fff', font: '600 28px var(--cn)', display: 'flex', alignItems: 'center', justifyContent: 'center' } }, `第 ${k + 1} 句`)
    s.add(el, s.cue(0, .5 + k * .2), { anim: 'pop' })
    return { el, l }
  })
  const head = h('div', { style: { position: 'absolute', top: '640px', width: '6px', height: '120px', borderRadius: '3px', background: C.coral } })
  s.add(head, s.cue(0, .5), { anim: 'fade' })
  // 第 1 句：这一句真实的开始和结束秒数
  const o1 = s.cue(2, -.35), l1 = s.lines[1]
  ;[['开始', l1.start, 700, '几秒到'], ['结束', l1.end, 1220, '到几秒']].forEach(([n, v, x, w]) => s.add(
    card(x, 400, 400, 230, [h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '8px' } },
      h('div.muted', { style: { font: '600 32px var(--cn)' } }, '这句' + n), h('div.num', { style: { fontSize: '92px', lineHeight: 1 } }, v.toFixed(1) + 's'))]), s.word(1, w), { out: o1, anim: 'pop' }))
  // 第 2 句：说到卡片出卡片，说到箭头出箭头
  s.add(card(660, 400, 360, 220, [h('div.row', { style: { height: '100%', justifyContent: 'center', font: '700 48px var(--cn)' } }, ic('layout', 60, C.blue), '卡片')]), s.word(2, '卡片'), { anim: 'pop' })
  s.add(arrow(870, 400, 1080, 400), s.word(2, '箭头'), { anim: 'fade' })
  s.add(pill(1270, 400, '说到才出现', '', [ic('check', 30, '#fff', 3)]), s.word(2, '箭头出来', .2), { anim: 'pop' })

  M.key(s.start, 150, 900, { look: 1 })
  M.key(s.cue(1, .1), 1700, 600, { look: -1 })
  M.key(s.word(2, '箭头'), 1700, 600, { look: -1, hop: true })
  return {
    update(t) {
      if (!s.update(t)) return
      head.style.left = lerp(X, X + W, prog(t, t0, t1 - t0)) - 3 + 'px'
      bars.forEach(({ el, l }) => { el.style.background = t >= l.start && t < l.end ? C.coral : '#cfc8ba' })
    },
  }
}
