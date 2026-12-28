// 回顾：三级台阶升起，吉祥物逐级跳上去 → 换成你的内容
import { h, Scene } from '../core.js'
import { card, pill, ic, C } from '../ui.js'

export function build(root, M) {
  const s = new Scene('recap', root)
  const o1 = s.cue(1, -.35), BOT = 900
  const steps = [['写稿', '一句一件事', 'pen', '写稿'], ['对时间', '说到才出现', 'loop', '对时间'], ['出片', '先抽帧再渲', 'film', '出片']]
  const tops = steps.map(([n, d, icon, w], k) => {
    const hgt = 330 + k * 120, x = 560 + k * 400
    s.add(h('div.card', { style: { left: (x - 180) + 'px', top: (BOT - hgt) + 'px', width: '360px', height: hgt + 'px', borderTop: '10px solid ' + C.coral } },
      h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '14px', paddingTop: '34px' } },
        ic(icon, 56, C.coral), h('div', { style: { font: '700 44px var(--cn)' } }, n), h('div.muted', { style: { font: '500 30px var(--cn)' } }, d))), s.word(0, w, -.3), { out: o1, anim: 'up', dist: 60 })
    return { x, y: BOT - hgt, at: s.word(0, w) }
  })
  s.add(pill(420, 180, '回顾 · 三步', 'dark', [ic('loop', 28, '#fff')]), s.cue(0, .1), { out: o1, anim: 'pop' })
  // 第 1 句
  s.add(card(960, 420, 900, 280, [h('div.row', { style: { height: '100%', justifyContent: 'center', gap: '34px', font: '700 60px var(--cn)' } }, ic('doc', 90, C.coral, 1.8), '换成你的内容')]), s.word(1, '换成', -.2), { anim: 'pop' })
  s.add(pill(960, 640, '就是你的视频', '', [ic('play', 28, '#fff')]), s.word(1, '就是'), { anim: 'pop' })

  M.key(s.start, 220, 900, { look: 1 })
  tops.forEach(p => M.key(p.at + .15, p.x, p.y + 2, { look: 1, dur: .55 }))
  M.key(s.cue(1, .1), 960, 900, { look: 0 })
  M.key(s.word(1, '就是'), 960, 900, { look: 0, wave: true })
  return { update: t => s.update(t) }
}
