// 逐帧渲染：本地静态服务 + Playwright 无头 Chromium 截图 → FFmpeg 编码
// 用法：
//   node tools/render.mjs --stills 3,12.5,40           截取指定时刻 PNG 到 out/stills/
//   node tools/render.mjs --video [--fps 60] [--scale 2] [--from 0 --to 30] [--workers 4]
import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
// Playwright 查找顺序：环境变量 WPE_PLAYWRIGHT（模块文件路径）→ 项目里安装的 playwright → @playwright/test
async function loadChromium() {
  const tries = [process.env.WPE_PLAYWRIGHT, 'playwright', '@playwright/test'].filter(Boolean)
  for (const m of tries) { try { return (await import(m)).chromium } catch {} }
  throw new Error('找不到 Playwright：先在工程目录运行 npm install && npx playwright install chromium，或设置 WPE_PLAYWRIGHT')
}
const chromium = await loadChromium()

// ffmpeg 出错就停，不留半截文件冒充成片
const finish = p => new Promise((ok, no) => p.on('error', no).on('close', c => c ? no(new Error('ffmpeg 失败，退出码 ' + c)) : ok()))
const ROOT = path.resolve(fileURLToPath(new URL('..', import.meta.url)))
const args = Object.fromEntries(process.argv.slice(2).reduce((a, x, i, arr) => { if (x.startsWith('--')) a.push([x.slice(2), arr[i + 1] && !arr[i + 1].startsWith('--') ? arr[i + 1] : true]); return a }, []))
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.mp4': 'video/mp4', '.woff': 'font/woff', '.woff2': 'font/woff2', '.webm': 'video/webm' }
const server = http.createServer((req, res) => {
  const f = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]))
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end() }
  const stat = fs.statSync(f), type = MIME[path.extname(f)] || 'application/octet-stream'
  const range = req.headers.range
  if (range) {   // 视频拖动需要 Range 支持
    const [a, b] = range.replace('bytes=', '').split('-'); const start = +a, end = b ? +b : stat.size - 1
    res.writeHead(206, { 'Content-Type': type, 'Content-Range': `bytes ${start}-${end}/${stat.size}`, 'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1 })
    return fs.createReadStream(f, { start, end }).pipe(res)
  }
  res.writeHead(200, { 'Content-Type': type, 'Content-Length': stat.size, 'Accept-Ranges': 'bytes' }); fs.createReadStream(f).pipe(res)
})
await new Promise(r => server.listen(0, '127.0.0.1', r))
const URL0 = `http://127.0.0.1:${server.address().port}/index.html`
const scale = +(args.scale || 1)
const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required', '--force-color-profile=srgb'] })
async function openPage() {
  const page = await (await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: scale })).newPage()
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('[页面]', m.text()) })
  page.on('pageerror', e => console.log('[页面错误]', e.message))
  await page.goto(URL0); await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 })
  return page
}
if (args.stills) {
  fs.mkdirSync(path.join(ROOT, 'out/stills'), { recursive: true })
  const page = await openPage()
  for (const t of String(args.stills).split(',').map(Number)) {
    await page.evaluate(t => window.seek(t), t)
    const f = path.join(ROOT, `out/stills/t${t.toFixed(1).padStart(6, '0')}.png`)
    await page.screenshot({ path: f }); console.log(f)
  }
} else if (args.video) {
  const fps = +(args.fps || 60), workers = +(args.workers || 4)
  const page0 = await openPage(); const DUR = await page0.evaluate(() => window.DURATION); await page0.close()
  const from = +(args.from || 0), to = Math.min(+(args.to || DUR), DUR)
  const total = Math.round((to - from) * fps)
  const outDir = path.join(ROOT, 'out/parts'); fs.mkdirSync(outDir, { recursive: true })
  const per = Math.ceil(total / workers)
  const t0 = Date.now(); let done = 0
  await Promise.all(Array.from({ length: workers }, async (_, w) => {
    const a = w * per, b = Math.min(total, a + per); if (a >= b) return
    const page = await openPage()
    const out = path.join(outDir, `part${w}.mp4`)
    // 每段先编成高质量中间文件，最后拼接
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', '14', '-pix_fmt', 'yuv420p', '-r', String(fps), out], { stdio: ['pipe', 'inherit', 'inherit'] })
    for (let f = a; f < b; f++) {
      await page.evaluate(t => window.seek(t), from + f / fps)
      const buf = await page.screenshot({ type: 'jpeg', quality: 95 })
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r))
      if (++done % 300 === 0) { const sp = done / ((Date.now() - t0) / 1000); console.log(`进度 ${done}/${total} 帧，${sp.toFixed(1)} 帧/秒，剩余约 ${((total - done) / sp / 60).toFixed(1)} 分钟`) }
    }
    ff.stdin.end(); await finish(ff); await page.close()
  }))
  const list = Array.from({ length: workers }, (_, w) => `file 'part${w}.mp4'`).filter((_, w) => w * per < total).join('\n')
  fs.writeFileSync(path.join(outDir, 'list.txt'), list)
  await finish(spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', path.join(outDir, 'list.txt'), '-c', 'copy', path.join(ROOT, 'out/video_silent.mp4')], { stdio: 'inherit' }))
  console.log('画面完成 out/video_silent.mp4，用时', ((Date.now() - t0) / 60000).toFixed(1), '分钟')
}
await browser.close(); server.close()
