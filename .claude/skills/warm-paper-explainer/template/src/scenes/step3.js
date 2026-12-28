// 第三步 逐帧出片：一帧帧截图 → 抽帧检查 → 画面加声音合成
import { h, Scene } from '../core.js'
import { card, pill, ic, C, title } from '../ui.js'

export function build(root, M) {
  const s = new Scene('step3', root)
  s.add(title('逐帧出片', 3, 3), s.cue(0, -.2), { anim: 'left' })
  const o1 = s.cue(2, -.35)
  // 第 0 句：九张小画面，一张张落下；第 1 句：抽查其中三张
  const picks = { 1: true, 3: true, 8: false }
  const shots = Array.from({ length: 9 }, (_, k) => {
    const good = picks[k], x = 480 + (k % 3) * 330, y = 290 + Math.floor(k / 3) * 200
    const bar = (w, c = '#ece8df') => h('div', { style: { height: '16px', width: w, borderRadius: '8px', background: c } })
    const c = card(x, y, 300, 170, [h('div', { style: { padding: '30px 34px', display: 'flex', flexDirection: 'column', gap: good === false ? '-8px' : '20px' } },
      bar('45%', C.coral), bar('90%'), bar(good === false ? '96%' : '70%', good === false ? '#d8d2c6' : undefined))], { borderRadius: '18px' })
    s.add(c, s.cue(0, .3 + k * .13), { out: o1, anim: 'pop' })
    return { c, good, at: s.word(1, '几帧', k * .06) }
  })
  s.add(pill(1530, 330, '这两帧没问题', 'green', [ic('check', 28, '#fff', 3)]), s.word(1, '看看'), { out: o1, anim: 'pop' })
  s.add(pill(1530, 600, '这帧字挤了，回去改', '', [ic('cross', 28, '#fff', 3)]), s.word(1, '挤'), { out: o1, anim: 'pop' })
  // 第 2 句：画面 + 声音 = 成片
  ;[['画面', 'film', C.blue, 480, '整片'], ['声音', 'speaker', C.purple, 960, '声音'], ['成片', 'play', C.coral, 1440, '就成']].forEach(([t, icon, col, x, w], k) => s.add(
    card(x, 440, 340, 300, [h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '22px' } }, ic(icon, 96, col, 1.8), h('div', { style: { font: '700 46px var(--cn)' } }, t))]),
    s.word(2, w, k === 2 ? -.3 : -.1), { anim: 'pop' }))
  ;[['+', 720, '声音'], ['=', 1200, '就成']].forEach(([t, x, w]) => s.add(h('div.num', { style: { position: 'absolute', left: x + 'px', top: '440px', fontSize: '110px', color: C.grey }, 'data-ax': 1 }, t), s.word(2, w, -.3), { anim: 'fade' }))

  M.key(s.start, 1530, 900, { look: -1 })
  M.key(s.word(1, '挤'), 1530, 900, { look: -1, hop: true })
  M.key(s.cue(2, .1), 960, 900, { look: 0 })
  M.key(s.word(2, '就成'), 960, 900, { look: 1, hop: true })
  return {
    update(t) {
      if (!s.update(t)) return
      shots.forEach(x => { x.c.style.outline = x.good !== undefined && t >= x.at ? `6px solid ${x.good ? C.green : C.coral}` : 'none' })
    },
  }
}
