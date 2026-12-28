# -*- coding: utf-8 -*-
"""逐句配音：读 script.json，生成 out/audio/NN.wav（48k 单声道）和 out/audio/manifest.json

    python3 tools/tts.py              只做新的和改过的句子
    python3 tools/tts.py --only 3,7   重做指定序号

默认用 macOS 自带的 say，零安装，适合先跑通。换成别的配音工具：
    WPE_TTS_CMD   一条命令，{text} 换成稿子文件的路径，{out} 换成要写出的音频路径
                  例：edge-tts --voice zh-CN-YunxiNeural -f {text} --write-media {out}
    WPE_SAY_VOICE say 的音色，默认 Tingting；say -v '?' 能看到全部
"""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "out" / "audio"


def to_wav(src: Path, wav: Path) -> float:
    """统一成 48k 单声道 16 位，返回秒数"""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "48000",
                    "-c:a", "pcm_s16le", str(wav)], check=True)
    return round(float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                                "-of", "csv=p=0", str(wav)])), 3)


def command() -> str:
    """要用的配音命令；没设 WPE_TTS_CMD 就用 macOS 的 say"""
    cmd = os.environ.get("WPE_TTS_CMD")
    if cmd:
        if "{text}" not in cmd or "{out}" not in cmd:
            raise SystemExit("WPE_TTS_CMD 里要写 {text} 和 {out}")
        return cmd
    if not shutil.which("say"):
        raise SystemExit("这台电脑没有 say，请设置 WPE_TTS_CMD，写法见本文件开头")
    return f"say -v {shlex.quote(os.environ.get('WPE_SAY_VOICE', 'Tingting'))} -f {{text}} -o {{out}}"


def speak(cmd: str, say: str, wav: Path) -> float:
    with tempfile.TemporaryDirectory() as tmp:
        text = Path(tmp) / "say.txt"
        # say 只认 aiff 这类扩展名，其他工具写什么格式都行，后面由 ffmpeg 统一转
        raw = Path(tmp) / "raw.aiff"
        text.write_text(say, encoding="utf-8")
        subprocess.run([a.replace("{text}", str(text)).replace("{out}", str(raw)) for a in shlex.split(cmd)], check=True)
        return to_wav(raw, wav)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="只重做指定序号，逗号分隔")
    only = {int(x) for x in ap.parse_args().only.split(",") if x}
    script = json.loads((HERE / "script.json").read_text(encoding="utf-8"))
    lines = [(s["id"], line) for s in script["scenes"] for line in s["lines"]]
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "manifest.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    cmd, manifest = command(), {}
    for i, (scene, line) in enumerate(lines):
        key, clip = f"{i:02d}", line.get("clip")
        wav = OUT / f"{key}.wav"
        item = {"scene": scene, "text": line["text"], "say": line.get("say", line["text"]), "by": clip or cmd}
        prev = old.get(key, {})
        same = all(prev.get(k) == item[k] for k in ("say", "by")) and wav.exists()
        if (only and i not in only and prev) or (same and i not in only):
            manifest[key] = {**prev, "scene": scene, "text": line["text"]}
            continue
        item["dur"] = to_wav(HERE / clip, wav) if clip else speak(cmd, item["say"], wav)
        if clip:
            item["clip"] = clip
        manifest[key] = item
        # 每句都存一次，中断后接着做
        path.write_text(json.dumps({**old, **manifest}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{key} {item['dur']:5.2f}s  {line['text'] or clip}", flush=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("配音完成，共", len(manifest), "句")


if __name__ == "__main__":
    main()
