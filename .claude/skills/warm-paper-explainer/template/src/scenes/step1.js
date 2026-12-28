// 第一步 写口播稿：长句拆短句 → 字幕和配音两份 → 数字怎么念
import { h, Scene } from '../core.js'
import { card, idCard, pill, ic, C, title } from '../ui.js'

export function build(root, M) {
  const s = new Scene('step1', root)
  s.add(title('写口播稿', 1, 3), s.cue(0, -.2), { anim: 'left' })
  const o1 = s.cue(1, -.35)
  // 第 0 句：稿纸上三行，一行一件事
  const rows = ['先说这期解决什么', '再说怎么做', '最后说结果'].map((t, k) => {
    const r = h('div.row', { style: { font: '600 40px var(--cn)', margin: '30px 0', gap: '24px' } }, h('span.num', { style: { fontSize: '52px', color: C.coral, width: '44px' } }, String(k + 1)), t)
    s.fx(r, s.cue(0, .5 + k * .35), { out: o1, anim: 'left' })
    return r
  })
  s.add(card(960, 460, 760, 400, [h('div', { style: { padding: '34px 70px' } }, ...rows)]), s.cue(0, .1), { out: o1, anim: 'pop' })
  s.add(pill(960, 745, '一句一件事', '', [ic('check', 28, '#fff', 3)]), s.word(0, '一句', -.1), { out: o1, anim: 'pop' })
  // 第 1、2 句：两张身份卡，同一句话的两种写法
  const big = t => h('div', { style: { font: '700 76px var(--cn)', whiteSpace: 'nowrap' } }, t)
  const a = big('80%'), b = big('百分之八十')
  s.add(idCard(590, 460, 600, 360, C.blue, 'text', '当字幕', [ic('eye', 60, C.blue), a]), s.word(1, '一份当', -.1), { anim: 'left' })
  s.add(idCard(1330, 460, 600, 360, C.purple, 'say', '给配音念', [ic('mic', 60, C.purple), b]), s.word(1, '一份给', -.1), { anim: 'right' })
  s.fx(a, s.word(2, '数字', -.1), { anim: 'pop' })
  s.fx(b, s.word(2, '读法', -.2), { anim: 'pop' })

  M.key(s.start, 300, 880, { look: 1 })
  M.key(s.cue(1, .1), 960, 880, { look: -1 })
  M.key(s.word(1, '一份给'), 960, 880, { look: 1 })
  M.key(s.word(2, '读法'), 960, 880, { look: 1, hop: true })
  return { update: t => s.update(t) }
}
