"""H3 短片工作流：一条 5–15 秒短片一个目录，从对战卡到成片

python -m h3shorts images shorts/<名称>              # 出定妆图、场景图、首帧（Codex，不花积分）
python -m h3shorts check  shorts/<名称>              # 检查提示词和参考图，预估积分
python -m h3shorts video  shorts/<名称> --takes 2    # H3 出片，每个对比组 2 版（花积分）
python -m h3shorts review shorts/<名称>              # 重出审片图、查续拍重演（不花积分）
python -m h3shorts finish shorts/<名称> --take anime_1   # 放大（花积分）、文字卡；--no-upscale 先看粗版

目录里手写的只有三个文件：
- card.md    对战卡，给人看
- h3.txt     六段式英文提示词，没有它不出片
- short.json {
    "title": "片名", "seconds": 15, "ratio": "9:16", "style": "画风，会拼进每张图的提示词",
    "images":  [{"id": "luban", "prompt": "…", "size": "2560x1440", "refs": ["其他图的 id"]}],
    "h3_images": ["first", "luban"],                                     # <Picture N> 的顺序
    "variants": {"plain": [], "anime": [{"lora": "bunny-2d-anime", "weight": 0.65}]},   # 对比组
    "music": true,                                                       # 允许 H3 直接生成配乐（写在 non_diegetic_music）
    "kind": "fight", "finale": false,                                    # 预估单价 fight/dialogue/still；终结段才写 finale
    "h3_audio": ["audio/a.wav"],                                         # 可选：音色参考，提示词用 <Audio 1>
    "screen_text": [{"where": "第 2 段", "text": "余额 3.86 亿"}],          # 必须出现的字，正式版前核对（多段时也可写在 film.json）
    "continue_from": {"dir": "../s1", "take": "fight_2"},                 # 续拍：h3_images 可用 prev_last，提示词可用 <Video 1>
    "zoom":    {"fight_2": [{"frame": 40, "z": 1}, {"frame": 52, "z": 1.5, "cx": 0.5, "cy": 0.3}]},   # 平滑推近，关键帧之间缓动
    "retime":  {"fight_2": [{"from_frame": 0, "to_frame": 54, "speed": 2}]},              # 局部变速，画面和声音一起压紧
    "patches": {"fight_2": [{"from": "fight_1", "from_frame": 245, "at_frame": 242, "frames": 26}]},   # 只换画面，声音不动
    "finish":  {"trim": 14.5, "speed": 1.2, "loudness": -16,                              # 先裁再整体提速；文字卡时间按提速后算
                "sfx": [{"file": "audio/buzz.wav", "at": 11.4, "gain": 1}],            # 补音效，at 是成片第几秒
                "subtitles": true,                                                    # 对白自动上字幕，按剪好的片子对时间
                "label": "",                                                          # 右上角小字，默认不加
                "hits": [3.2, 5.1],                                                  # 这些时刻加镜头震动
                "music": {"file": "music/b.mp3", "start": 15.1, "gain": 0.9},        # 可选：单独做的配乐，与音效混合
                "cards": [{"text": "机关拳", "start": 3, "end": 4.5, "style": "move", "side": "left"},
                          {"text": "你的招，用完了。", "start": 11, "end": 13, "style": "subtitle"}]}}
"""
import argparse
import hashlib
import json
import logging
import random
import re
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import h3prompt, loras, subtitles
from .config import SUBTITLE_FONT, TITLE_FONT, setup_logging
from .runninghub import (MAX_IMAGES, MAX_SECONDS, MIN_SECONDS, SEEDVR_WORKFLOW_ID, QueueFull, RunningHubClient,
                         RunningHubError, estimate_points)
from .imaging import NO_TEXT, fit_ratio, shrink_for_upload

logger = logging.getLogger(__name__)

WIDTH, HEIGHT, FPS = 720, 1280, 24
PORTRAIT = "1440x2560"
UPSCALE_POINTS_PER_SECOND = 3.3   # 实测 2.9–3.7，按剪辑后的时长算
POINTS_PER_SECOND = {"fight": 4.2, "dialogue": 2.9, "still": 2.3}   # 每秒素材的实测积分：打斗、对白日常、静物背影
CHAIN_RATE = 4.9 / 4.2            # 续拍多一段参考视频，实测贵约两成
CHARS_PER_SECOND, SPEECH_LEAD = 4.1, 3.0   # 中文自然语速和开口延迟（外部实测，拍过对白片后校正）
MOVE_FONT = (TITLE_FONT, 0)   # 宋体最粗的一档，用作招式名


CHAIN_FRAMES = 56        # 续拍参考取上一段最后 56 帧（约 2.3 秒）；H3 要求帧数 = 17k+5
PREV_LAST = "prev_last"  # h3_images 里的特殊名字：上一段的最后一帧
REPLAY_MIN = 3           # 重演到第几帧才算问题；真人版 9 个正常接缝都是 0，出问题的两处是 7 和 55


class ShortError(ValueError):
    pass


class Short:
    """一条短片的目录与配置"""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        path = self.root / "short.json"
        if not path.is_file():
            raise ShortError(f"找不到 {path}")
        d = json.loads(path.read_text(encoding="utf-8"))
        self.title, self.style = d["title"], d["style"]
        self.seconds, self.ratio = int(d.get("seconds", MAX_SECONDS)), d.get("ratio", "9:16")
        self.images = {i["id"]: i for i in d["images"]}
        self.h3_images = d["h3_images"]
        self.variants = d.get("variants") or {"plain": []}
        self.finish = d.get("finish") or {}
        self.music = bool(d.get("music"))
        self.patches = d.get("patches") or {}
        self.ref_note = d.get("ref_note", "造型、配色、线条画法与参考图保持一致")   # 真人实拍类要换掉“线条画法”
        self.retime = d.get("retime") or {}
        self.zoom = d.get("zoom") or {}
        self.kind = d.get("kind", "fight")                 # 决定预估单价：fight / dialogue / still
        self.finale = bool(d.get("finale"))               # 终结段才加插件的终结触发词
        self.h3_audio = d.get("h3_audio") or []           # 音色参考文件，<Audio N> 的顺序
        self.dense_dialogue = bool(d.get("dense_dialogue"))   # 总编确认过台词偏多也要拍
        self.screen_text = d.get("screen_text") or []     # 必须出现在成片里的字：[{"where": "第 2 段", "text": "…"}]
        self.continue_from = d.get("continue_from")   # {"dir": "../s1", "take": "fight_2"}：从上一段接着拍
        self.image_dir = self.root / d.get("image_dir", "images")   # 多段短片共用一套参考图时指到上级目录
        self._validate()

    def _validate(self) -> None:
        errors = []
        if not MIN_SECONDS <= self.seconds <= MAX_SECONDS:
            errors.append(f"时长 {self.seconds} 秒超出 {MIN_SECONDS}–{MAX_SECONDS} 秒")
        if self.kind not in POINTS_PER_SECOND:
            errors.append(f"kind 只能是 {'、'.join(POINTS_PER_SECOND)}，当前 {self.kind}")
        if self.ratio != "9:16":
            errors.append(f"目前只支持竖屏 9:16，当前 {self.ratio}")
        if not 1 <= len(self.h3_images) <= MAX_IMAGES:
            errors.append(f"h3_images 要 1–{MAX_IMAGES} 张，当前 {len(self.h3_images)} 张")
        for i in self.h3_images:
            if i not in self.images and not (i == PREV_LAST and self.continue_from):
                errors.append(f"h3_images 引用了不存在的图 {i}")
        for i, spec in self.images.items():
            errors += [f"图 {i} 引用了不存在的参考图 {r}" for r in spec.get("refs", []) if r not in self.images]
        for c in self.finish.get("cards", []):
            if not 0 <= c["start"] < c["end"] <= self.seconds:
                errors.append(f"文字卡「{c['text']}」时间 {c['start']}–{c['end']} 不对")
        if errors:
            raise ShortError("；".join(errors))

    def image_path(self, image_id: str) -> Path:
        if image_id == PREV_LAST:
            return self.root / "chain" / "last.png"
        return self.image_dir / f"{image_id}.png"

    def take_path(self, take: str) -> Path:
        return self.root / "takes" / f"{take}.mp4"

    # ---------------- 任务记录 ----------------
    @property
    def state_file(self) -> Path:
        return self.root / "state.json"

    def load_state(self) -> dict:
        state = json.loads(self.state_file.read_text(encoding="utf-8")) if self.state_file.is_file() else {}
        return {"seeds": [], "takes": {}, "upscale": {}, **state}

    def save_state(self, state: dict) -> None:
        self.state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------- 出图 ----------------
def image_prompt(short: Short, image_id: str) -> str:
    spec = short.images[image_id]
    refs = "；".join(f"图{n + 1}是{short.images[r].get('name', r)}" for n, r in enumerate(spec.get("refs", [])))
    return (f"{short.style}。{spec['prompt']}。" + (f"参考说明：{refs}，{short.ref_note}。" if refs else "")
            + NO_TEXT)


def image_batches(short: Short, ids: list[str]) -> list[list[str]]:
    """按参考关系分批：被引用的图先出，同一批可以并发"""
    left, done, batches = list(ids), set(short.images) - set(ids), []
    while left:
        batch = [i for i in left if all(r in done for r in short.images[i].get("refs", []))]
        if not batch:
            raise ShortError("参考图互相引用，排不出先后：" + "、".join(left))
        batches.append(batch)
        done |= set(batch)
        left = [i for i in left if i not in done]
    return batches


def run_images(client, short: Short, only: list[str] | None = None, force: bool = False, jobs: int = 3) -> None:
    ids = [i for i in (only or short.images) if force or not short.image_path(i).exists()]
    short.image_dir.mkdir(exist_ok=True)

    def work(i: str) -> None:
        spec = short.images[i]
        size = spec.get("size", PORTRAIT)
        data = client.generate_image("", image_prompt(short, i), size, [short.image_path(r) for r in spec.get("refs", [])])
        out = short.image_path(i)
        if out.exists():  # 重出时留着旧图，方便比较
            old = short.image_dir / "_old"
            old.mkdir(exist_ok=True)
            out.replace(old / f"{i}_{int(time.time())}.png")
        # 只有首帧、尾帧（frame: true）要严格 9:16；设定图裁切会丢头顶、丢道具，原样保存
        out.write_bytes(fit_ratio(data, size) if spec.get("frame") or i == short.h3_images[0] else data)
        logger.info("出图完成：%s", out)

    for batch in image_batches(short, ids):
        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            list(pool.map(work, batch))


# ---------------- 检查与预估 ----------------
def load_prompt(short: Short) -> str:
    path = short.root / "h3.txt"
    if not path.is_file():
        raise ShortError(f"缺少提示词 {path}，先写好并审过再出片")
    text = path.read_text(encoding="utf-8")
    issues = h3prompt.problems(text, len(short.h3_images))
    if short.music:
        issues = [i for i in issues if not i.startswith("non_diegetic_music")]
    issues += dialogue_issues(short, text) + audio_issues(short, text)
    if issues:
        raise ShortError("提示词没过检查：" + "；".join(issues))
    return text


def dialogue_lines(text: str) -> list[str]:
    """提示词里要念出来的台词，按先后"""
    return [re.sub(r"\[\w+\]", "", x).strip() for x in re.findall(r"<d>(.*?)</d>", text, re.S)]


def dialogue_issues(short: Short, text: str) -> list[str]:
    """台词说不完会漏字，而任务照样扣费，所以提交前先算字数"""
    count = sum(len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z]+|\d", x)) for x in dialogue_lines(text))
    safe, limit = int((short.seconds - SPEECH_LEAD) * CHARS_PER_SECOND), int(short.seconds * CHARS_PER_SECOND)
    if count > limit and not short.dense_dialogue:
        return [f"台词 {count} 字，{short.seconds} 秒最多说完约 {limit} 字，稳妥是 {safe} 字；"
                "删台词或拆段，确实要拍就在 short.json 写 dense_dialogue: true"]
    if count > safe:
        logger.warning("台词 %d 字偏满：%d 秒稳妥是 %d 字，可能赶词或漏字", count, short.seconds, safe)
    return []


def audio_issues(short: Short, text: str) -> list[str]:
    """提示词引用了音色参考，就必须真的传上去，否则不起作用还照样扣费"""
    used = max([int(n) for n in re.findall(r"<Audio (\d+)>", text)] or [0])
    out = [f"引用了 <Audio {used}>，short.json 的 h3_audio 只有 {len(short.h3_audio)} 个"] if used > len(short.h3_audio) else []
    return out + [f"音色参考文件不存在：{short.root / f}" for f in short.h3_audio if not (short.root / f).is_file()]


def estimate_take(short: Short) -> float:
    """一版出片的预估积分"""
    return estimate_points(short.seconds, POINTS_PER_SECOND[short.kind] * (CHAIN_RATE if short.continue_from else 1))


def check(short: Short, takes: int, variants: list[str]) -> float:
    """出片前检查；返回预估积分（出片 + 放大一版）"""
    load_prompt(short)
    prepare_chain(short)
    missing = [str(short.image_path(i)) for i in short.h3_images if not short.image_path(i).exists()]
    if missing:
        raise ShortError("缺少参考图，先运行 images：" + "、".join(missing))
    for v in variants:
        if v not in short.variants:
            raise ShortError(f"没有对比组 {v}（可用：{'、'.join(short.variants)}）")
        for item in short.variants[v]:
            loras.get(item["lora"])
    return estimate_take(short) * takes * len(variants) + UPSCALE_POINTS_PER_SECOND * short.seconds


def with_triggers(prompt: str, items: list[dict], lora_dir: Path = loras.LORA_DIR, finale: bool = False) -> str:
    """把所挂插件的触发词加到 detailed_description 开头；终结触发词只给终结段，免得中途就演出收势"""
    words = []
    for rec in (loras.get(x["lora"], lora_dir) for x in items):
        final = rec.get("trigger_final")
        if final and not finale and final in prompt:
            raise ShortError(f"提示词里有终结触发词 {final}，但这一段没有标 finale: true")
        words += [w for w in (rec.get("trigger"), final if finale else "") if w and w not in prompt]
    return prompt.replace("detailed_description:\n", f"detailed_description:\n{', '.join(words)}. ", 1) if words else prompt


# ---------------- 出片 ----------------
def prepare_chain(short: Short) -> Path | None:
    """续拍：从上一段选用版截出最后一帧和结尾片段，返回片段路径；不是续拍就返回 None"""
    if not short.continue_from:
        return None
    prev = Short(short.root / short.continue_from["dir"])
    take = short.continue_from["take"]
    if not prev.take_path(take).exists():
        raise ShortError(f"上一段 {prev.root} 没有 {take} 这一版，先拍好并选定")
    src = prev.take_path(patch_take(prev, take))
    total = frame_count(src)
    if any(x["at_frame"] + (x.get("frames") or total) > total - CHAIN_FRAMES for x in prev.patches.get(take) or []):
        logger.warning("%s 的 %s 最后 %d 帧换过画面，续拍会从换上去的画面接，确认这是你要的", prev.root, take, CHAIN_FRAMES)
    if total < CHAIN_FRAMES:
        raise ShortError(f"上一段只有 {total} 帧，不够续拍")
    out = short.root / "chain"
    out.mkdir(exist_ok=True)
    for vf, name, extra in ((f"trim=start_frame={total - CHAIN_FRAMES},setpts=PTS-STARTPTS", "prev.mp4",
                             ["-r", str(FPS), "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p"]),
                            (f"trim=start_frame={total - 1},setpts=PTS-STARTPTS", "last.png", ["-frames:v", "1"])):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-an", *extra, str(out / name)],
                       check=True)
    return out / "prev.mp4"


def submit(client, graph: dict, workflow_id: str | None = None) -> str:
    """并发满时等一分钟重交，最多等 30 分钟"""
    for _ in range(30):
        try:
            return client.submit(graph, workflow_id) if workflow_id else client.submit(graph)
        except QueueFull:
            logger.info("RunningHub 并发已满，60 秒后重交")
            time.sleep(60)
    raise RunningHubError("RunningHub 并发一直占满，稍后再跑")


def contact_sheet(clip: Path, out: Path, fps: int = 2, columns: int = 6) -> Path:
    """每秒 2 帧拼成一张图，左上角标帧号（和剪辑表同一套帧号），审片用"""
    out.parent.mkdir(parents=True, exist_ok=True)
    step, font = FPS // fps, ImageFont.truetype(SUBTITLE_FONT, 30)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), "-vf", f"select='not(mod(n,{step}))',scale=270:-2",
                        "-fps_mode", "vfr", str(Path(tmp) / "%04d.png")], check=True)
        cells = [Image.open(p).convert("RGB") for p in sorted(Path(tmp).glob("*.png"))]
    columns = min(columns, len(cells))
    w, h = cells[0].size
    sheet = Image.new("RGB", (w * columns, h * -(-len(cells) // columns)))
    for i, cell in enumerate(cells):
        ImageDraw.Draw(cell).text((8, 6), str(i * step), font=font, fill="white", stroke_width=4, stroke_fill="black")
        sheet.paste(cell, (i % columns * w, i // columns * h))
    sheet.save(out, quality=88)
    return out


def _small_frames(clip: Path, last: int | None = None, first: int | None = None) -> np.ndarray:
    """缩成小灰度图并去掉整体亮度，只比画面内容"""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(clip), "-vf", "scale=68:120:flags=area,format=gray",
                          *(["-frames:v", str(first)] if first else []), "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, 68 * 120).astype(float)
    a = a[-last:] if last else a
    return a - a.mean(1, keepdims=True)


def replay_frames(ref: Path, clip: Path) -> int:
    """续拍段开头重演了参考片段几帧：0 表示直接从参考片段的最后一帧往下走"""
    old, new = _small_frames(ref, last=CHAIN_FRAMES), _small_frames(clip, first=CHAIN_FRAMES)
    n = min(len(old), len(new))
    diff = np.abs(old[:, None] - new[None]).mean(2)
    best, gain = 0, 0.0
    for k in range(1, n):       # 假设新片第 k 帧才走到参考片段末尾，看整段是不是逐帧对得上
        idx = np.arange(k + 1)
        g = (diff[-1, idx].mean() - diff[len(old) - 1 - k + idx, idx].mean()) * (k + 1) ** 0.5
        if g > gain + 1e-6:
            best, gain = k, g
    return best if best >= REPLAY_MIN else 0


def report_replay(short: Short, take: str) -> int | None:
    """有参考片段留底的续拍版：查重演并给出剪法，不自动改"""
    ref = short.root / "takes" / f"{take}.ref.mp4"
    if not ref.exists():
        if short.continue_from:
            logger.warning("%s 没有参考片段留底，接缝没查重演，要自己逐帧看", take)
        return None
    k = replay_frames(ref, short.take_path(take))
    if k:
        logger.warning("%s 开头疑似重演上一段 %d 帧（%.1f 秒）。先逐帧看过（安静的画面会误报），确认后在 retime 里剪掉：{\"from_frame\": 0, \"to_frame\": %d, \"skip\": true}",
                       take, k, k / FPS, k)
    else:
        logger.info("%s 接缝正常，没有重演", take)
    return k


_SPEECH_LOCK = threading.Lock()


def check_speech(short: Short, take: str) -> str | None:
    """识别这一版实际念了什么，和台词逐字对；返回听到的文字。没有台词或识别不了返回 None"""
    lines = take_lines(short, take)
    if not lines:
        return None
    try:
        with _SPEECH_LOCK:      # 不把原台词提示给识别模型，否则漏掉的字会被它补上
            heard = "".join(c for c, _, _ in subtitles.transcribe(short.take_path(take)))
    except Exception as e:
        logger.warning("%s 没核对台词，要自己听一遍：%s", take, e)
        return None
    want = subtitles.normalize("".join(lines))
    if heard != want:
        logger.warning("%s 台词对不上，先听原声再定（同音字会误报）：应为「%s」，听到「%s」", take, want, heard)
    else:
        logger.info("%s 台词逐字对上", take)
    return heard


def run_video(client, short: Short, takes: int = 1, variants: list[str] | None = None, jobs: int = 3,
              lora_dir: Path = loras.LORA_DIR) -> list[str]:
    """每个对比组补到 takes 版；第 n 版在各组用同一个种子。返回失败的版本名"""
    variants = variants or list(short.variants)
    prompt, chain = load_prompt(short), prepare_chain(short)
    state, lock = short.load_state(), threading.Lock()
    while len(state["seeds"]) < takes:
        state["seeds"].append(random.randrange(10 ** 14, 10 ** 15))
    short.save_state(state)
    (short.root / "takes").mkdir(exist_ok=True)

    def save() -> None:
        with lock:
            short.save_state(state)

    todo = [(v, n) for n in range(takes) for v in variants if not short.take_path(f"{v}_{n + 1}").exists()]
    if any(not (state["takes"].get(f"{v}_{n + 1}") or {}).get("task_id") for v, n in todo):
        remote = {v: [(loras.ensure_remote(client, x["lora"], lora_dir), x["weight"]) for x in short.variants[v]]
                  for v in {v for v, _ in todo}}
        with tempfile.TemporaryDirectory() as tmp:
            names = [client.upload(shrink_for_upload(short.image_path(i), Path(tmp))) for i in short.h3_images]
        extra = {"videos": [client.upload(chain)]} if chain else {}
        if short.h3_audio:
            extra["audios"] = [client.upload(short.root / f) for f in short.h3_audio]

    def work(v: str, n: int) -> None:
        take = f"{v}_{n + 1}"
        rec = state["takes"].setdefault(take, {"variant": v, "seed": state["seeds"][n], "loras": short.variants[v]})
        if not rec.get("task_id"):
            text = with_triggers(prompt, short.variants[v], lora_dir, short.finale)
            graph = client.build_graph(text, names, short.seconds, short.ratio, rec["seed"], loras=remote[v], **extra)
            rec["task_id"] = submit(client, graph)
            save()  # 任务号立即落盘，中断续跑不重复扣费
            short.take_path(take).with_suffix(".h3.txt").write_text(text, encoding="utf-8")  # 留底，改提示词后仍能对照
            if chain:   # 留底：之后重截参考片段，也不会拿错的来比
                shutil.copy(chain, short.root / "takes" / f"{take}.ref.mp4")
            logger.info("已提交 %s -> %s", take, rec["task_id"])
        res = client.wait(rec["task_id"])
        if res["state"] != "done":
            rec.pop("task_id", None)
            save()
            raise RunningHubError(res.get("error") or "未知错误")
        clip = client.download(res["url"], short.take_path(take))
        rec.update(points=res.get("points"), run_seconds=res.get("run_seconds"))
        save()
        contact_sheet(clip, short.root / "review" / f"{take}.jpg")
        if (k := report_replay(short, take)) is not None:
            rec["replay"] = k
            save()
        if (heard := check_speech(short, take)) is not None:
            rec["heard"] = heard
            save()
        logger.info("完成 %s：扣 %s 积分，机器时间 %s 秒", take, res.get("points"), res.get("run_seconds"))

    failed = []
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {pool.submit(work, v, n): f"{v}_{n + 1}" for v, n in todo}
        for fut in as_completed(futures):
            try:
                fut.result()
            except Exception as e:  # 单版失败不影响其他版本
                logger.error("%s 生成失败：%s", futures[fut], e)
                failed.append(futures[fut])
    return sorted(failed)


# ---------------- 后期 ----------------
def frame_count(clip: Path) -> int:
    """视频总帧数"""
    out = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", str(clip)], capture_output=True, text=True, check=True)
    return int(out.stdout.strip().strip(","))


def patch_take(short: Short, take: str) -> str:
    """用其他版本的画面替换个别坏帧，声音保持原样；返回修补后的版本名，没有修补项就原样返回"""
    items = sorted(short.patches.get(take) or [], key=lambda x: x["at_frame"])
    if not items:
        return take
    out = short.take_path(f"{take}_fix")
    cmd, chain, parts, pos = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(short.take_path(take))], [], [], 0
    total = frame_count(short.take_path(take))
    for x in items:
        at, end = x["at_frame"], x["at_frame"] + x["frames"] if x.get("frames") else total   # 不写 frames 就到段尾
        if at < pos or end > total:
            raise ShortError(f"{take} 的修补区间互相重叠或超出片长（共 {total} 帧）")
        if at > pos:
            parts.append((0, pos, at, ""))
        if x["from"] == "black":            # 补黑场
            parts.append((0, at, end, ",drawbox=color=black:t=fill"))
        else:
            cmd += ["-i", str(short.take_path(x["from"]))]
            lack = x["from_frame"] + end - at - frame_count(short.take_path(x["from"]))
            if lack > 0:
                raise ShortError(f"{take} 第 {at} 帧起要换 {end - at} 帧，素材 {x['from']} 不够长，差 {lack} 帧")
            parts.append((cmd.count("-i") - 1, x["from_frame"], x["from_frame"] + end - at, ""))
        pos = end
    if pos < total:
        parts.append((0, pos, total, ""))
    for i, (src, a, b, extra) in enumerate(parts):
        chain.append(f"[{src}:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS{extra}[p{i}]")
    chain.append("".join(f"[p{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0,fps={FPS}[v]")
    subprocess.run(cmd + ["-filter_complex", ";".join(chain), "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
                          "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "copy", str(out)], check=True)
    return f"{take}_fix"


def zoom_window(keys: list[dict], frame: int) -> tuple[float, float, float]:
    """某一帧的取景：(倍数, 中心 x, 中心 y)，关键帧之间缓入缓出，中心限制在画面内"""
    keys = sorted(keys, key=lambda k: k["frame"])
    values = [(float(k["z"]), float(k.get("cx", 0.5)), float(k.get("cy", 0.5))) for k in keys]
    if frame <= keys[0]["frame"]:
        z, cx, cy = values[0]
    elif frame >= keys[-1]["frame"]:
        z, cx, cy = values[-1]
    else:
        i = next(i for i in range(len(keys) - 1) if frame < keys[i + 1]["frame"])
        t = (frame - keys[i]["frame"]) / (keys[i + 1]["frame"] - keys[i]["frame"])
        t = t * t * (3 - 2 * t)
        z, cx, cy = (a + (b - a) * t for a, b in zip(values[i], values[i + 1]))
    half = 0.5 / z
    return z, min(max(cx, half), 1 - half), min(max(cy, half), 1 - half)


def zoom_take(short: Short, take: str, source: str | None = None) -> str:
    """按 zoom 关键帧平滑推近画面（亚像素取景，不抖），声音不变；没有就原样返回"""
    source = source or take
    keys = short.zoom.get(take)
    if not keys:
        return source
    if any(not 1 <= float(k["z"]) <= 2 for k in keys):
        raise ShortError(f"{take} 的推近倍数限 1–2，再大画面会糊")
    src, name = short.take_path(source), f"{source}_zm"
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of",
                           "csv=p=0:s=x", str(src)], capture_output=True, text=True, check=True).stdout.strip()
    w, h = (int(v) for v in size.split("x")[:2])
    raw = ["-f", "rawvideo", "-pix_fmt", "rgb24"]
    reader = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(src), *raw, "-"], stdout=subprocess.PIPE)
    writer = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", *raw, "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-i",
                               str(src), "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
                               "-c:a", "copy", str(short.take_path(name))], stdin=subprocess.PIPE)
    frame = 0
    while len(data := reader.stdout.read(w * h * 3)) == w * h * 3:
        z, cx, cy = zoom_window(keys, frame)
        if z > 1:
            box = ((cx - 0.5 / z) * w, (cy - 0.5 / z) * h, (cx + 0.5 / z) * w, (cy + 0.5 / z) * h)
            box = (max(box[0], 0), max(box[1], 0), min(box[2], w), min(box[3], h))
            data = Image.frombytes("RGB", (w, h), data).resize((w, h), Image.LANCZOS, box=box).tobytes()
        writer.stdin.write(data)
        frame += 1
    writer.stdin.close()
    if reader.wait() or writer.wait():
        raise ShortError(f"{take} 推近画面失败")
    return name


def retime_take(short: Short, take: str, source: str | None = None) -> str:
    """按 retime 对指定帧段变速（speed>1 加快），画面声音同步；source 是修补后的版本名。没有变速项就原样返回"""
    source = source or take
    items = sorted(short.retime.get(take) or [], key=lambda x: x["from_frame"])
    if not items:
        return source
    src, name = short.take_path(source), f"{source}_rt"
    total, pos, parts = frame_count(src), 0, []
    for x in items:
        a, b, speed = x["from_frame"], x["to_frame"], float(x.get("speed", 1))
        if a < pos or b > total or a >= b or not 0.5 <= speed <= 4:
            raise ShortError(f"{take} 的变速区间不合法（共 {total} 帧，速度限 0.5–4）")
        if a > pos:
            parts.append((pos, a, 1.0))
        if not x.get("skip"):       # skip：整段剪掉，用于去掉续拍时重演的画面
            parts.append((a, b, speed))
        pos = b
    if pos < total:
        parts.append((pos, total, 1.0))
    if not parts:
        raise ShortError(f"{take} 的画面全被剪掉了")
    chain = []
    for i, (a, b, speed) in enumerate(parts):
        n = max(1, round((b - a) / speed))
        tempo = f"atempo={min(speed, 2):.4f}" + (f",atempo={speed / 2:.4f}" if speed > 2 else "")
        chain.append(f"[0:v]trim=start_frame={a}:end_frame={b},setpts=(PTS-STARTPTS)/{speed},fps={FPS},"
                     f"tpad=stop_mode=clone:stop=2,trim=end_frame={n},setpts=PTS-STARTPTS[v{i}];"
                     f"[0:a]aresample=48000,atrim={a / FPS:.5f}:{b / FPS:.5f},asetpts=PTS-STARTPTS,{tempo},apad,"
                     f"atrim=0:{n / FPS:.5f}[a{i}]")
    chain.append("".join(f"[v{i}][a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=1[v][a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-filter_complex", ";".join(chain), "-map", "[v]",
                    "-map", "[a]", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
                    str(short.take_path(name))], check=True)
    return name


def restore_colour(src: Path, upscaled: Path, out: Path) -> Path:
    """颜色取原片、细节取放大版：放大版 +（原片低频 − 放大版低频），并配回原片音轨

    短剧流水线按整幅均值校色，遇到大色块的二维画会把白色染粉，所以这里按局部低频校。"""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0:s=x", str(upscaled)], capture_output=True, text=True, check=True)
    w, h = probe.stdout.strip().split("x")[:2]
    chain = (f"[0:v]scale={w}:{h}:flags=bicubic,fps={FPS},format=gbrp,gblur=sigma=10[a];"
             f"[1:v]fps={FPS},format=gbrp,split[u][t];[t]gblur=sigma=10[b];"
             "[a][b]blend=all_mode=grainextract[d];[u][d]blend=all_mode=grainmerge,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-i", str(upscaled), "-filter_complex", chain,
                    "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "14", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", str(out)], check=True)
    return out


_STATE_LOCK = threading.Lock()


def edited_take(short: Short, take: str) -> str:
    """修补 → 推近 → 变速，返回剪好的版本名"""
    return retime_take(short, take, zoom_take(short, take, patch_take(short, take)))


def edit_fingerprint(short: Short, take: str) -> str:
    """原片加剪辑参数的指纹：任何一处改了，旧的放大版就不能再用"""
    patches = short.patches.get(take) or []
    files = [take] + sorted({x["from"] for x in patches if x["from"] != "black"})
    data = [patches, short.zoom.get(take), short.retime.get(take)]
    data += [hashlib.md5(short.take_path(f).read_bytes()).hexdigest() for f in files]
    return hashlib.md5(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _update_upscale(short: Short, name: str, **values) -> None:
    with _STATE_LOCK:
        state = short.load_state()
        rec = state["upscale"].setdefault(name, {})
        rec.update(values)
        for key in [k for k, v in rec.items() if v is None]:
            rec.pop(key)
        short.save_state(state)


def _hd_path(short: Short, name: str, edit: str = "") -> Path:
    """放大版的位置；带 edit 的是改剪辑前留下的旧版"""
    return short.root / "takes" / f"{name}_hd{'.' + edit[:12] if edit else ''}.mp4"


def upscale(client, short: Short, name: str, edit: str) -> Path:
    """SeedVR2 放大到短边 720 并校色；剪辑没变才沿用已有的放大版或未取回的任务"""
    out, rec = _hd_path(short, name), short.load_state()["upscale"].get(name, {})
    same = rec.get("edit") == edit
    if out.exists() and same:
        return out
    if out.exists() and rec.get("edit"):       # 剪辑改过：旧放大版改名留着，改回去时不用再花钱
        out.rename(_hd_path(short, name, rec["edit"]))
    if _hd_path(short, name, edit).exists():
        _hd_path(short, name, edit).rename(out)
        _update_upscale(short, name, edit=edit, task_id=None)
        return out
    task = rec.get("task_id") if same else None
    if not task:
        task = submit(client, client.build_seedvr_graph(client.upload(short.take_path(name)), WIDTH), SEEDVR_WORKFLOW_ID)
        _update_upscale(short, name, task_id=task, edit=edit)
        logger.info("已提交放大 %s/%s -> %s", short.root.name, name, task)
    res = client.wait(task)
    if res["state"] != "done":
        _update_upscale(short, name, task_id=None)
        raise RunningHubError(res.get("error") or "未知错误")
    with tempfile.TemporaryDirectory() as tmp:
        restore_colour(short.take_path(name), client.download(res["url"], Path(tmp) / "raw.mp4"), out)
    _update_upscale(short, name, points=round((rec.get("points") or 0) + (res.get("points") or 0), 2))   # 累计花费
    logger.info("放大完成 %s/%s：扣 %s 积分", short.root.name, name, res.get("points"))
    return out


def upscale_all(client, items: list[tuple[Short, str, str]], keep_hd: bool = False, jobs: int = 3) -> list[Path]:
    """并行放大 [(短片, 原版本名, 剪好的版本名)]；一段失败不影响其他段，重跑只补失败的"""
    plan, unknown, todo = [], [], []
    for short, take, name in items:
        edit, rec = edit_fingerprint(short, take), short.load_state()["upscale"].get(name, {})
        if any(p[0].root.resolve() == short.root.resolve() and p[1] == name for p in plan):
            plan.append((short, name, edit))    # 同一版在片里用了两次，只放大一次
            continue
        exists = _hd_path(short, name).exists()
        if exists and not rec.get("edit"):
            frames = [frame_count(_hd_path(short, name)), frame_count(short.take_path(name))]
            if keep_hd and abs(frames[0] - frames[1]) > 1:
                raise ShortError(f"{short.root.name}/{name} 的放大版帧数 {frames[0]}，当前剪辑是 {frames[1]}，不是同一版；先把旧的 _hd.mp4 移走")
            if keep_hd:
                _update_upscale(short, name, edit=edit)
            else:
                unknown.append(f"{short.root.name}/{name}")
        elif not (exists and rec.get("edit") == edit) and not _hd_path(short, name, edit).exists():
            todo.append(frame_count(short.take_path(name)) / FPS)
        plan.append((short, name, edit))
    if unknown:
        raise ShortError("这些放大版没有剪辑记录，不确定是不是当前剪辑：" + "、".join(unknown)
                         + "。确认没改过剪辑就加 --keep-hd 沿用；改过就先把对应的 _hd.mp4 移走")
    if todo:
        logger.info("要放大 %d 段共 %.1f 秒，约 %.0f 积分；其余 %d 段沿用", len(todo), sum(todo),
                    sum(todo) * UPSCALE_POINTS_PER_SECOND, len({(p[0].root.resolve(), p[1]) for p in plan}) - len(todo))
        client = client or RunningHubClient()
    done, errors = {}, []
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        unique = {(p[0].root.resolve(), p[1]): p for p in plan}
        futures = {pool.submit(upscale, client, *p): key for key, p in unique.items()}
        for fut in as_completed(futures):
            key = futures[fut]
            try:
                done[key] = fut.result()
            except Exception as e:
                errors.append(f"{key[0].name}/{key[1]}：{e}")
    if errors:
        raise RunningHubError("放大没全部完成，重跑同一条命令只补失败的：" + "；".join(sorted(errors)))
    return [done[p[0].root.resolve(), p[1]] for p in plan]


def check_screen_text(wanted: list[dict], cards: list[dict], hd: bool, length: float) -> None:
    """剧情靠它看懂的字，必须有对应字卡：粗版提醒，正式版拦下"""
    def plain(s: str) -> str:
        return re.sub(r"[\s!！]", "", s)
    shown = [plain(c["text"]) for c in cards if 0 <= float(c["start"]) < min(float(c["end"]), length)]    # 排在片长外的看不到
    missing = [f"{x.get('where', '')}「{x['text']}」" for x in wanted if not any(plain(x["text"]) in s for s in shown)]
    if missing and hd:
        raise ShortError("屏幕文字没加上：" + "、".join(missing))
    if missing:
        logger.warning("屏幕文字还没加上：%s", "、".join(missing))


TAG_FONT = (TITLE_FONT, 0)   # 0=宋体-简 黑体字重
TAG_THEMES = {"red": ((176, 34, 26, 240), (255, 246, 230)), "gold": ((14, 12, 10, 240), (240, 190, 84))}
TAG_POP = (1.7, 1.3, 1.1)      # 招式标签砸下来的头三帧放大倍数，之后停在原大小


def render_tag(card: dict) -> tuple[Image.Image, int, int]:
    """招式标签：竖排印章牌，上方小字是人名；返回（图，中心 x，中心 y）"""
    back, ink = TAG_THEMES[card.get("theme", "red")]
    size, small, pad = 78, 34, 20
    text, who = card["text"], card.get("who", "")
    font = ImageFont.truetype(TAG_FONT[0], size, index=TAG_FONT[1])
    font_s = ImageFont.truetype(TAG_FONT[0], small, index=TAG_FONT[1])
    head = small + 22 if who else 0
    step = int(size * 1.08)
    w, h = size + pad * 2, head + sum(step // 2 if ch == "·" else step for ch in text) + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, w - 1, h - 1), 10, fill=back)
    draw.rounded_rectangle((6, 6, w - 7, h - 7), 6, outline=ink, width=3)
    y = pad
    if who:
        draw.text((w / 2, y + small / 2), who, font=font_s, fill=ink, anchor="mm")
        y += head
    for ch in text:
        if ch == "·":
            draw.ellipse((w / 2 - 6, y + step / 4 - 6, w / 2 + 6, y + step / 4 + 6), fill=ink)
            y += step // 2
        else:
            draw.text((w / 2, y + step / 2), ch, font=font, fill=ink, anchor="mm")
            y += step
    scale = float(card.get("scale", 1))
    if scale != 1:
        w, h = round(w * scale), round(h * scale)
        img = img.resize((w, h), Image.LANCZOS)
    cx = 44 + w // 2 if card.get("side", "left") == "left" else WIDTH - 44 - w // 2
    return img, cx, int(HEIGHT * float(card.get("y", 0.12))) + h // 2


def expand_tags(cards: list[dict]) -> list[dict]:
    """把一个招式标签拆成“砸下来”的几帧加定格"""
    out = []
    for card in cards:
        if card.get("style") != "tag":
            out.append(card)
            continue
        n = round(float(card["start"]) * FPS)       # 对齐到帧，时间窗以帧为中心，保证每帧恰好命中一张
        for zoom in TAG_POP:
            out.append({**card, "zoom": zoom, "start": round((n - 0.4) / FPS, 4), "end": round((n + 0.4) / FPS, 4)})
            n += 1
        out.append({**card, "start": round((n - 0.4) / FPS, 4)})
    return out


def render_card(card: dict, dst: Path) -> None:
    """文字卡：move=竖排大字招式名，tag=招式标签，subtitle=底部台词，label=右上角标识"""
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    text, style = card["text"], card.get("style", "subtitle")
    if style == "tag":
        tag, cx, cy = render_tag(card)
        zoom = card.get("zoom", 1)
        tag = tag.resize((int(tag.width * zoom), int(tag.height * zoom)), Image.LANCZOS)
        img.alpha_composite(tag, (max(0, cx - tag.width // 2), max(0, cy - tag.height // 2)))
    elif style == "move":
        size = 96
        font = ImageFont.truetype(MOVE_FONT[0], size, index=MOVE_FONT[1])
        x = 48 if card.get("side", "left") == "left" else WIDTH - 48 - size
        y = int(HEIGHT * float(card.get("y", 0.16)))
        for ch in text:
            draw.text((x, y), ch, font=font, fill="white", stroke_width=8, stroke_fill=(20, 16, 14))
            y += int(size * 1.08)
    else:
        size, y = (22, 28) if style == "label" else (int(card.get("size", 46)), int(HEIGHT * float(card.get("y", 0.80))))
        font = ImageFont.truetype(SUBTITLE_FONT, size, index=1 if "STHeiti" in SUBTITLE_FONT else 0)  # 1=简体，标点靠左下
        lines = text.split("\n")
        w = max(draw.textlength(line, font=font) for line in lines)
        x = WIDTH - 24 - w if style == "label" else (WIDTH - w) / 2
        y -= (len(lines) - 1) * size        # 多行往上长，不压到平台按钮
        draw.multiline_text((x, y), text, font=font, align="center", fill=(255, 255, 255, 225 if style == "label" else 255),
                  stroke_width=2 if style == "label" else 4, stroke_fill=(0, 0, 0, 170 if style == "label" else 255))
    img.save(dst)


def shake_filter(hits: list[float]) -> str:
    """重击时的镜头震动：整体放大 5% 留出余量，命中后约 0.3 秒内衰减"""
    if not hits:
        return ""
    def wave(amp: int, freq: int) -> str:
        return "+".join(f"if(between(t,{h:.3f},{h + 0.3:.3f}),{amp}*exp(-9*(t-{h:.3f}))*cos({freq}*(t-{h:.3f})),0)" for h in hits)
    w, h = round(WIDTH * 1.05 / 2) * 2, round(HEIGHT * 1.05 / 2) * 2
    return (f",scale={w}:{h}:flags=lanczos,crop={WIDTH}:{HEIGHT}:x='(in_w-out_w)/2+{wave(14, 55)}'"
            f":y='(in_h-out_h)/2+{wave(26, 70)}'")


SUBTITLE_CHARS = 13     # 一行最多几个字，再多就折成两行


def wrap_subtitle(text: str) -> str:
    """去掉句末标点，太长就在中间附近的标点处折行，没有标点就对半折"""
    text = re.sub(r"[。，,.]+$", "", text.strip())
    if len(text) <= SUBTITLE_CHARS:
        return text
    mid = len(text) / 2
    cuts = [m.end() for m in re.finditer(r"[，。！？；：,!?]", text) if m.end() < len(text)]
    cut = min(cuts, key=lambda c: abs(c - mid), default=round(mid))
    if max(cut, len(text) - cut) > SUBTITLE_CHARS:
        cut = round(mid)
    return re.sub(r"[，。]$", "", text[:cut]) + "\n" + text[cut:]


def split_phrases(line: str) -> list[str]:
    """按标点分句，一句一张字幕，笑点不提前露出来；不到 3 个字的并进后一句"""
    out, held = [], ""
    for piece in re.findall(r"[^，。！？；,!?]+[，。！？；,!?]*", line):
        held += piece
        if len(subtitles.normalize(held)) >= 3:
            out.append(held)
            held = ""
    if held:
        out[-1:] = ["".join(out[-1:]) + held]
    return out


def subtitle_cards(clips: list[Path], lines: list[list[str]], chained: list[bool], hd: bool) -> list[dict]:
    """逐段识别台词时间再换算到整片，文字用剧本原文。整片一起识别时，长静默会让识别模型整段漏掉"""
    out, offset, bad = [], 0.0, []
    for clip, texts, skip in zip(clips, lines, chained):
        total, start = frame_count(clip) / FPS, offset - (1 / FPS if skip else 0)
        offset = start + total
        texts = [x for line in texts for x in split_phrases(line)]
        if not texts:
            continue
        timings = []
        for prompt in ("以下是普通话的句子。", "，".join(texts)):      # 先不给原台词，认不出再给
            got = subtitles.align(texts, subtitles.transcribe(clip, prompt=prompt), total)
            if not timings or sum(not x.flag for x in got) > sum(not x.flag for x in timings):
                timings = got
            if not any(x.flag for x in timings):
                break
        bad += [x.text for x in timings if x.flag]
        for i, x in enumerate(timings):
            if x.flag:          # 认不准就不摆，摆错位置比没有更糟
                continue
            limit = timings[i + 1].start if i + 1 < len(timings) else total
            out.append({"text": wrap_subtitle(x.text), "start": round(start + x.start, 2), "style": "subtitle",
                        "end": round(start + max(x.start + 0.3, min(x.end + 0.3, limit, total)), 2)})
    if bad:
        message = "这几句没认准时间，字幕没加，要手工写进 cards：" + "、".join(bad)
        if hd:
            raise ShortError(message)
        logger.warning(message)
    return out


def take_lines(short: Short, take: str) -> list[str]:
    prompt = short.take_path(take).with_suffix(".h3.txt")
    return dialogue_lines(prompt.read_text(encoding="utf-8")) if prompt.exists() else []


def film_length(finish: dict, seconds: float) -> float:
    """成片时长：指定了 trim 就按它，否则按剪完后的画面"""
    return round(float(finish.get("trim") or seconds) / float(finish.get("speed") or 1), 3)


def compose(short: Short, src: Path, out: Path) -> Path:
    """24 帧、不锐化、铺满裁边，叠加文字卡和 AI 标识"""
    fin = short.finish
    speed = float(fin.get("speed") or 1)
    length = film_length(fin, frame_count(src) / FPS)
    cards = expand_tags(fin.get("cards", []))
    label = fin.get("label")
    if label:       # 默认不加，由发布时的文案注明
        cards = [*cards, {"text": label, "start": 0, "end": length, "style": "label"}]
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src)]
        chain = [f"[0:v]setpts=PTS/{speed},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase:flags=lanczos,"
                 f"crop={WIDTH}:{HEIGHT},fps={FPS}{shake_filter(fin.get('hits') or [])},setsar=1[v0]"]
        for i, card in enumerate(cards):
            png = Path(tmp) / f"{i}.png"
            render_card(card, png)
            cmd += ["-i", str(png)]
            chain.append(f"[v{i}][{i + 1}:v]overlay=enable='between(t,{card['start']},{card['end']})'[v{i + 1}]")
        level = f"loudnorm=I={fin.get('loudness', -16)}:TP=-1.5"
        fade_out = min(float(fin.get("fade_out") or 0), length)
        if fade_out:                # 片尾淡出到黑，声音一起收
            chain[0] = chain[0].replace("[v0]", f",fade=t=out:st={length - fade_out:.3f}:d={fade_out:.3f}[v0]")
            level += f",afade=t=out:st={length - fade_out:.3f}:d={fade_out:.3f}"
        voice, sfx = "[0:a]", fin.get("sfx") or []
        if sfx:        # 补音效：原声太小、剧情又靠它听懂时用；at 是成片第几秒
            first = cmd.count("-i")
            chain.append("[0:a]aresample=48000[voice]")
            for i, x in enumerate(sfx):
                cmd += ["-i", str(short.root / x["file"])]
                delay = round(float(x["at"]) * speed * 1000)
                chain.append(f"[{first + i}:a]aresample=48000,volume={x.get('gain', 1)},adelay={delay}:all=1[x{i}]")
            chain.append("[voice]" + "".join(f"[x{i}]" for i in range(len(sfx)))
                         + f"amix=inputs={len(sfx) + 1}:normalize=0:duration=first[mixed]")
            voice = "[mixed]"
        music = fin.get("music")
        if music:      # 单独做的配乐：与音效各自拉平后混合；start 是从配乐第几秒开始用
            cmd += ["-ss", str(music.get("start", 0)), "-i", str(short.root / music["file"])]
            stop = min(float(music.get("end") or length), length)     # end：成片第几秒配乐骤停，之后只留音效
            fade = 0.12 if stop < length else min(0.4, length / 4)
            track = cmd.count("-i") - 1
            chain.append(f"{voice}atempo={speed},loudnorm=I=-15:TP=-2,aresample=48000,volume={music.get('sfx_gain', 1)}[s];"
                         f"[{track}:a]loudnorm=I=-15:TP=-2,aresample=48000,volume={music.get('gain', 0.9)},"
                         f"afade=t=out:st={stop - fade:.3f}:d={fade:.3f}[m];"
                         f"[s][m]amix=inputs=2:normalize=0:duration=first,{level}[a]")
        elif sfx:
            chain.append(f"{voice}atempo={speed},{level}[a]")
        sound = ["-map", "[a]"] if music or sfx else ["-map", "0:a?", "-af", f"atempo={speed},{level}"]
        cmd += ["-filter_complex", ";".join(chain), "-map", f"[v{len(cards)}]", *sound, "-t", str(length), "-ar", "48000", "-c:v", "libx264", "-crf", "17", "-preset", "medium",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
        subprocess.run(cmd, check=True)
    return out


def concat_parts(clips: list[Path], out: Path, chained: list[bool] | None = None, tints: list | None = None) -> Path:
    """多段首尾相接；续拍段（chained）的第一帧就是上一段最后一帧，丢掉以免卡顿；tints 给每段红绿蓝各加几级，抹平段间色差；画面音轨各自对齐到同样长度，接缝处声音做 20 毫秒淡入淡出防爆音"""
    cmd, chain = ["ffmpeg", "-y", "-loglevel", "error"], []
    for i, clip in enumerate(clips):
        skip = 1 if chained and chained[i] else 0
        d = (frame_count(clip) - skip) / FPS
        cmd += ["-i", str(clip)]
        r, g, b = (tints[i] if tints else None) or (0, 0, 0)
        tint = f",lutrgb=r=clip(val+{r}\\,0\\,255):g=clip(val+{g}\\,0\\,255):b=clip(val+{b}\\,0\\,255),format=yuv420p" if r or g or b else ""
        chain.append(f"[{i}:v]fps={FPS},trim=start_frame={skip},setpts=PTS-STARTPTS,setsar=1{tint}[v{i}];"
                     f"[{i}:a]aresample=48000,apad,atrim={skip / FPS:.4f}:{skip / FPS + d:.4f},"
                     f"asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st={d - 0.02:.4f}:d=0.02[a{i}]")
    chain.append("".join(f"[v{i}][a{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=1[v][a]")
    subprocess.run(cmd + ["-filter_complex", ";".join(chain), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "14",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", str(out)], check=True)
    return out


def finish_parts(root: Path, hd: bool, client=None, keep_hd: bool = False) -> Path:
    """多段短片：film.json 写明每段目录和选用版本，逐段修补、放大后拼接，再统一加标签和标识"""
    film = json.loads((root / "film.json").read_text(encoding="utf-8"))
    items, chained, total = [], [], 0.0
    screen_text = list(film.get("screen_text") or [])
    for part in film["parts"]:
        short = Short(root / part["dir"])
        if not short.take_path(part["take"]).exists():
            raise ShortError(f"{part['dir']} 段没有 {part['take']} 这一版")
        screen_text += [{"where": part["dir"], **x} for x in short.screen_text]
        take = edited_take(short, part["take"])
        items.append((short, part["take"], take))
        chained.append(bool(short.continue_from))
        total += frame_count(short.take_path(take)) / FPS - (1 / FPS if short.continue_from else 0)
    finish = film.get("finish") or {}
    check_screen_text(screen_text, finish.get("cards", []), hd, film_length(finish, total))     # 先查字，再花钱放大
    drafts = [short.take_path(name) for short, _, name in items]
    spoken = (subtitle_cards(drafts, [take_lines(short, take) for short, take, _ in items], chained, hd)
              if finish.get("subtitles") else [])             # 字幕也在花钱放大之前对好
    clips = upscale_all(client, items, keep_hd) if hd else drafts
    (root / "output").mkdir(exist_ok=True)
    whole = SimpleNamespace(root=root, finish=finish)
    with tempfile.TemporaryDirectory() as tmp:
        joined = concat_parts(clips, Path(tmp) / "joined.mp4", chained, [p.get("tint") for p in film["parts"]])
        if finish.get("subtitles"):
            whole.finish = {**finish, "cards": [*finish.get("cards", []), *spoken]}
        return compose(whole, joined, root / "output" / f"{film['title']}{'' if hd else '_粗版'}.mp4")


# ---------------- 命令行 ----------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m h3shorts", description="H3 短片工作流")
    parser.add_argument("stage", choices=["images", "check", "video", "review", "finish"])
    parser.add_argument("root", help="短片目录，如 examples/blind-date")
    parser.add_argument("--only", nargs="+", help="images：只出这几张图")
    parser.add_argument("--force", action="store_true", help="images：已有的图也重出（旧图留在 images/_old）")
    parser.add_argument("--takes", type=int, default=1, help="video：每个对比组补到几版")
    parser.add_argument("--variant", nargs="+", help="video：只跑这几个对比组")
    parser.add_argument("--take", help="finish：选用哪一版，如 anime_1")
    parser.add_argument("--no-upscale", action="store_true", help="finish：不放大，先看粗版（不花积分）")
    parser.add_argument("--keep-hd", action="store_true", help="finish：沿用没有剪辑记录的旧放大版")
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args(argv)
    setup_logging()
    try:
        if args.stage == "finish" and (Path(args.root) / "film.json").exists():
            print(finish_parts(Path(args.root), not args.no_upscale, keep_hd=args.keep_hd).resolve())
            return 0
        short = Short(args.root)
        if args.stage == "images":
            from .codex_image import CodexImageClient
            run_images(CodexImageClient(), short, args.only, args.force, args.jobs)
        elif args.stage in ("check", "video"):
            variants = args.variant or list(short.variants)
            points = check(short, args.takes, variants)
            print(f"《{short.title}》{short.seconds} 秒，{len(variants)} 组各 {args.takes} 版，"
                  f"含放大约 {points:.0f} 积分（约 {points / 100:.1f} 元）")
            if args.stage == "video":
                failed = run_video(RunningHubClient(), short, args.takes, variants, args.jobs)
                if failed:
                    print("失败：" + "、".join(failed) + "；重跑同一条命令即可补齐")
                    return 1
        elif args.stage == "review":
            for clip in sorted((short.root / "takes").glob("*.mp4")):
                if re.search(r"_\d+$", clip.stem) and (not args.take or args.take == clip.stem):
                    print(contact_sheet(clip, short.root / "review" / f"{clip.stem}.jpg").resolve())
                    report_replay(short, clip.stem)
                    check_speech(short, clip.stem)
        else:
            if not args.take or not short.take_path(args.take).exists():
                raise ShortError("finish 要用 --take 指定已生成的版本，如 --take anime_1")
            take = edited_take(short, args.take)
            check_screen_text(short.screen_text, short.finish.get("cards", []), not args.no_upscale,
                              film_length(short.finish, frame_count(short.take_path(take)) / FPS))
            if short.finish.get("subtitles"):
                short.finish["cards"] = [*short.finish.get("cards", []), *subtitle_cards(
                    [short.take_path(take)], [take_lines(short, args.take)], [False], not args.no_upscale)]
            src = (short.take_path(take) if args.no_upscale
                   else upscale_all(None, [(short, args.take, take)], args.keep_hd)[0])
            suffix = "_粗版" if args.no_upscale else ""
            print(compose(short, src, short.root / "output" / f"{short.title}{suffix}.mp4").resolve())
    except (ShortError, loras.LoraError, RunningHubError) as e:
        logger.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
