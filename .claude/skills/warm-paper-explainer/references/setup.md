# 配音、配乐和回听

## 换配音

默认用 macOS 的 `say`，`WPE_SAY_VOICE` 换音色，`say -v '?'` 看全部。Windows、Linux 没有 `say`，要接别的工具。

任何能用命令行调用的配音工具都能接：设 `WPE_TTS_CMD`，`{text}` 会换成稿子文件的路径，`{out}` 换成要写出的音频路径。例如 edge-tts（联网，稿子会发给微软）：

```bash
pip install edge-tts
export WPE_TTS_CMD="edge-tts --voice zh-CN-YunxiNeural -f {text} --write-media {out}"
npm run tts
```

- 换了命令或音色，全部句子会自动重做；只改稿子，只重做改过的句子。
- 对某一句不满意：`python3 tools/tts.py --only 7`，序号从 0 数。每次结果都一样的工具，要改 `say` 的写法才有用。
- 复刻别人的声音，要先得到本人同意。

也可以不用脚本：自己录好每一句，在 `script.json` 里写 `"clip": "assets/01.wav"`，字幕照常显示。

## 配乐

把曲子放到 `assets/bgm.mp3`，`npm run mix` 会循环铺满、说话时自动压低；没有就只出人声。用 CC BY 的曲子，发布时要署名。

## 回听核对（可选）

```bash
pip install faster-whisper
python3 tools/asr_check.py      # WPE_ASR_MODEL=small 更快，准确度低一些
```

## 其他

- 字体用 macOS 自带的苹方、Avenir Next Condensed、Menlo、楷体。别的系统会换成默认字体，版面可能变，改 `src/style.css` 开头的 `--cn`、`--num`、`--mono`。
- `out/`、`assets/`、`node_modules/` 已写进 `.gitignore`。
- 机器不够快就把 `package.json` 里的 `--workers` 调小。
