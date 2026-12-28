"""教程视频 skill 的工具脚本：配音缓存、插入音频、时间轴、混音。用假配音，不联网、不开浏览器。"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parent.parent / ".claude/skills/warm-paper-explainer"
FAKE = """import subprocess, sys
text, out = sys.argv[1:]
open("calls.txt", "a", encoding="utf-8").write(open(text, encoding="utf-8").read() + "\\n")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=1.5", "-f", "wav", out], check=True)
"""

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("node")), reason="需要 ffmpeg 和 node")


@pytest.fixture
def video(tmp_path):
    """路径故意带空格和中文"""
    root = tmp_path / "我的 视频"
    shutil.copytree(SKILL / "template", root, ignore=shutil.ignore_patterns("node_modules", "out", "assets"))
    (root / "fake.py").write_text(FAKE, encoding="utf-8")
    return root


def run(root, *cmd):
    env = {**os.environ, "WPE_TTS_CMD": f"'{sys.executable}' fake.py {{text}} {{out}}"}
    done = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout + done.stderr


def write(root, lines):
    (root / "script.json").write_text(json.dumps({"scenes": [{"id": "a", "lines": lines}]}), encoding="utf-8")


def test_tts_only_redoes_changed_lines(video):
    lines = [{"text": "第一句"}, {"text": "有 80%", "say": "有百分之八十"}]
    calls = lambda: (video / "calls.txt").read_text(encoding="utf-8").split()
    write(video, lines)
    run(video, sys.executable, "tools/tts.py")
    assert calls() == ["第一句", "有百分之八十"]
    lines[0]["text"] = "改过的"
    write(video, lines)
    run(video, sys.executable, "tools/tts.py")
    assert calls()[2:] == ["改过的"]
    run(video, sys.executable, "tools/tts.py", "--only", "1")
    assert calls()[3:] == ["有百分之八十"]


def test_clip_timeline_and_mix(video):
    (video / "assets").mkdir()
    for name, sec in (("x.wav", 2), ("bgm.mp3", 1)):
        run(video, "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=d={sec}", f"assets/{name}")
    long = "这一句故意写得很长很长而且中间一个标点都没有"
    write(video, [{"clip": "assets/x.wav", "text": "", "nosub": True}, {"text": "先说这个，再说那个。"}, {"text": long}])
    run(video, sys.executable, "tools/tts.py")
    assert "加个标点" in run(video, "node", "tools/timeline.mjs")
    tl = json.loads((video / "out/timeline.json").read_text(encoding="utf-8"))
    first, second, _ = tl["lines"]
    assert first["end"] - first["start"] == pytest.approx(2, abs=0.05)
    assert second["start"] == pytest.approx(first["end"] + 0.32, abs=0.01)
    assert [s["text"] for s in tl["subs"]] == ["先说这个 再说那个", long]
    run(video, sys.executable, "tools/mix.py")
    probe = run(video, "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "out/mix.wav")
    assert float(probe) == pytest.approx(tl["duration"], abs=0.2)


def test_example_words_exist_in_script():
    """场景里 word(句, 词) 的词要真在稿子里，否则元素会提前到句首出现"""
    script = json.loads((SKILL / "template/script.json").read_text(encoding="utf-8"))
    for scene in script["scenes"]:
        code = (SKILL / f"template/src/scenes/{scene['id']}.js").read_text(encoding="utf-8")
        for i, word in re.findall(r"s\.word\((\d+), '([^']+)'", code):
            assert word in scene["lines"][int(i)]["text"], (scene["id"], i, word)
