// 开场：两样没用的东西划掉 → 卡片由代码画出 → 三步预告
import { h, Scene, prog, draw, svgLayer } from '../core.js'
import { card, pill, ic, C } from '../ui.js'

export function build(root, M) {
  const s = new Scene('hook', root)
  const o1 = s.cue(1, -.35), o2 = s.cue(2, -.35)
  // 第 0 句：两张卡片，说到“没用”时各划一道
  const strikes = [['剪辑软件', 'film', 640], ['视频模型', 'sparkle', 1280]].map(([t, icon, x]) => {
    const line = svgLayer(460, 300, `<path d="M40 250L420 50" pathLength="1" stroke="${C.coral}" stroke-width="12" stroke-linecap="round" fill="none"/>`)
    s.add(card(x, 440, 460, 300, [h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '22px' } },
      ic(icon, 92, C.grey, 1.6), h('div', { style: { font: '700 46px var(--cn)', color: C.grey } }, t)), line]), s.word(0, t, -.35), { out: o1, anim: 'pop' })
    return { path: line.querySelector('path'), at: s.word(0, t, .35) }
  })
  // 第 1 句：左边代码，右边画出来的卡片
  const code = ["<span class='k'>card</span>(960, 460, 520, 300, [", "  <span class='k'>ic</span>(<span class='s'>'pen'</span>, 80),", "  <span class='s'>'一张卡片'</span>,", '])']
  s.add(card(620, 440, 700, 330, [h('div.code', { style: { padding: '62px 56px', fontSize: '32px' }, html: code.join('\n') })]), s.cue(1, -.05), { out: o2, anim: 'left' })
  s.add(pill(1085, 440, '画出来', '', [ic('play', 24, '#fff')]), s.word(1, '代码', -.2), { out: o2, anim: 'pop' })
  s.add(card(1470, 440, 440, 330, [h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '24px' } },
    ic('pen', 100, C.coral, 1.7), h('div', { style: { font: '700 46px var(--cn)' } }, '一张卡片'))]), s.word(1, '画出来', -.1), { out: o2, anim: 'pop' })
  // 第 2 句：三步预告
  ;[['写稿', 'pen', C.coral], ['对时间', 'loop', C.blue], ['出片', 'film', C.teal]].forEach(([t, icon, col], k) => s.add(
    card(520 + k * 440, 440, 360, 300, [h('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '20px' } },
      h('div.icon-box', { style: { background: col, width: '96px', height: '96px', borderRadius: '26px' } }, ic(icon, 54, '#fff')), h('div', { style: { font: '700 44px var(--cn)' } }, t))]),
    s.cue(2, k * .22), { anim: 'up' }))

  M.key(0, 960, 860, { look: 0, dur: 0 })
  M.key(s.word(0, '剪辑软件'), 960, 860, { look: -1 })
  M.key(s.word(0, '视频模型'), 960, 860, { look: 1 })
  M.key(s.cue(1, .1), 1085, 860, { look: 1 })
  M.key(s.cue(2, .1), 960, 860, { look: 0, hop: true })
  return { update(t) { if (s.update(t)) strikes.forEach(x => draw(x.path, prog(t, x.at, .35))) } }
}
