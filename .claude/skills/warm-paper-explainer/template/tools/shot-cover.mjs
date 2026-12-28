// 截取封面：out/cover_16x10.jpg（B站投稿封面）、out/cover_4x3.jpg（B站首页推荐位）与 out/cover_16x9.jpg（X 配图）
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
// Playwright 查找顺序：环境变量 WPE_PLAYWRIGHT（模块文件路径）→ 项目里安装的 playwright → @playwright/test
async function loadChromium() {
  const tries = [process.env.WPE_PLAYWRIGHT, 'playwright', '@playwright/test'].filter(Boolean)
  for (const m of tries) { try { return (await import(m)).chromium } catch {} }
  throw new Error('找不到 Playwright：先在工程目录运行 npm install && npx playwright install chromium，或设置 WPE_PLAYWRIGHT')
}
const chromium = await loadChromium()
const ROOT = path.resolve(fileURLToPath(new URL('..', import.meta.url)))
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.jpg': 'image/jpeg', '.woff': 'font/woff' }
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (!fs.existsSync(f)) { r.writeHead(404); return r.end() } r.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r) })
await new Promise(r => srv.listen(0, '127.0.0.1', r))
fs.mkdirSync(path.join(ROOT, 'out'), { recursive: true })
const b = await chromium.launch(); const p = await (await b.newContext({ viewport: { width: 1920, height: 1200 }, deviceScaleFactor: 1 })).newPage()
p.on('pageerror', e => console.log('页面错误', e.message))
await p.goto(`http://127.0.0.1:${srv.address().port}/cover.html`); await p.waitForFunction(() => window.READY)
await p.screenshot({ path: path.join(ROOT, 'out/cover_16x10.jpg'), type: 'jpeg', quality: 94 })
await p.screenshot({ path: path.join(ROOT, 'out/cover_16x9.jpg'), type: 'jpeg', quality: 94, clip: { x: 0, y: 60, width: 1920, height: 1080 } })
// B站首页推荐位 4:3
const p2 = await (await b.newContext({ viewport: { width: 1600, height: 1200 }, deviceScaleFactor: 1 })).newPage()
p2.on('pageerror', e => console.log('页面错误', e.message))
await p2.goto(`http://127.0.0.1:${srv.address().port}/cover43.html`); await p2.waitForFunction(() => window.READY)
await p2.screenshot({ path: path.join(ROOT, 'out/cover_4x3.jpg'), type: 'jpeg', quality: 94 })
await b.close(); srv.close(); console.log('封面完成')
