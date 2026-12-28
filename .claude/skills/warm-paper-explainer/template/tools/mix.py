# -*- coding: utf-8 -*-
"""混音：逐句配音按时间轴放好，有 assets/bgm.mp3 就垫在底下并在说话时压低，整体 -16 LUFS

输出 out/mix.wav；如果画面 out/video_silent.mp4 已渲好，再合成 out/final.mp4
"""
import json
import subprocess
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "out"
SR = 48000


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


tl = json.loads((OUT / "timeline.json").read_text(encoding="utf-8"))
dur = tl["duration"]
voice = bytearray(int(dur * SR) * 2)  # 16 位单声道
for line in tl["lines"]:
    with wave.open(str(HERE / line["wav"])) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (SR, 1, 2), line["wav"]
        data = w.readframes(w.getnframes())
    at = int(line["start"] * SR) * 2
    data = data[:len(voice) - at]
    voice[at:at + len(data)] = data
with wave.open(str(OUT / "narration.wav"), "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
    w.writeframes(voice)

bgm, loud = HERE / "assets/bgm.mp3", "loudnorm=I=-16:TP=-1.5:LRA=11"
if bgm.exists():
    ffmpeg("-i", OUT / "narration.wav", "-stream_loop", "-1", "-i", bgm, "-filter_complex",
           f"[1:a]atrim=0:{dur},volume=0.16,afade=t=in:d=2,afade=t=out:st={dur - 3.5}:d=3.5[b];"
           "[0:a]asplit=2[v][sc];[b][sc]sidechaincompress=threshold=0.03:ratio=4:attack=40:release=500[bd];"
           f"[v][bd]amix=inputs=2:duration=first:normalize=0,{loud}[o]",
           "-map", "[o]", "-ar", SR, "-ac", "2", OUT / "mix.wav")
else:
    print("没有 assets/bgm.mp3，只出人声")
    ffmpeg("-i", OUT / "narration.wav", "-af", loud, "-ar", SR, "-ac", "2", OUT / "mix.wav")
print("混音完成", round(dur, 1), "秒")

if (OUT / "video_silent.mp4").exists():
    ffmpeg("-i", OUT / "video_silent.mp4", "-i", OUT / "mix.wav", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
           "-shortest", "-movflags", "+faststart", OUT / "final.mp4")
    print("成片", OUT / "final.mp4")
