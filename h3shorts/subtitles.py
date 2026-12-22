"""字幕对齐与台词质检

整场一次生成时，台词在段内的说出时间只能从音频得知：
- 主方案：Whisper（mlx-whisper）识别逐字时间戳 → 与剧本台词做字符级全局对齐 → 每句起止时间
  显示文字一律用剧本原文，识别只借时间；同时按匹配率给出"可能念错 / 漏读"质检
- 兜底：ffmpeg 静音检测找出发声区间，按字数比例依次分配台词（无质检能力）
结果写入 clips/<镜头ID>.subs.json，供 compose 使用。
"""
import difflib
import json
import logging
import os
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "mlx-community/whisper-large-v3-turbo"   # 首次使用自动下载，约 1.6 GB
_STRIP = re.compile(r"[\s，。！？、；：…—,.!?;:'\"“”‘’（）()《》\-]")
LOW_MATCH = 0.5  # 匹配率低于此值视为可能念错 / 漏读


@dataclass
class LineTiming:
    text: str
    start: float
    end: float
    match: float          # 0–1，识别结果与剧本台词的字符匹配率；兜底方案为 -1
    flag: str = ""        # 质检标记


def normalize(text: str) -> str:
    """去掉标点与空白，只保留可发声字符"""
    return _STRIP.sub("", text)


def align(lines: list[str], chars: list[tuple[str, float, float]], total: float) -> list[LineTiming]:
    """把剧本台词与识别出的逐字时间戳做全局对齐

    lines: 剧本台词（按说出顺序）
    chars: 识别结果的逐字序列 (字, 开始秒, 结束秒)
    total: 片段总时长，用于给未匹配到的台词插值
    """
    script = "".join(normalize(l) for l in lines)
    heard = "".join(c for c, _, _ in chars)
    # 剧本每个字符 → 所属台词序号
    owner = [i for i, l in enumerate(lines) for _ in normalize(l)]
    first = [sum(len(normalize(l)) for l in lines[:i]) for i in range(len(lines))]   # 每句首字在 script 中的位置
    hits: dict[int, list[int]] = {i: [] for i in range(len(lines))}
    lead: dict[int, int] = {}                     # 每句开头有几个字没对上（被听错）
    matcher = difflib.SequenceMatcher(None, script, heard, autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for k in range(size):
            i = owner[a + k]
            hits[i].append(b + k)
            lead.setdefault(i, a + k - first[i])

    result: list[LineTiming] = []
    for i, line in enumerate(lines):
        n = max(len(normalize(line)), 1)
        idx = sorted(hits[i])
        if idx:
            # 幻听会在别处多出一份同样的字（常见于片头 0 秒），按时间断开取字数最多的一簇，同样多取靠后的
            groups = [[idx[0]]]
            for k in idx[1:]:
                if chars[k][1] - chars[groups[-1][-1]][2] > 1.2:
                    groups.append([])
                groups[-1].append(k)
            best = max(reversed(groups), key=len)
            start = chars[best[0]][1]
            if best[0] == idx[0] and lead.get(i):   # 句首几个字被听错：按每字 0.3 秒往前补，不压上一句
                floor = result[-1].end + 0.05 if result and result[-1].end > 0 else 0.0
                start = max(floor, start - 0.3 * lead[i])
            result.append(LineTiming(line, round(start, 2), chars[best[-1]][2], round(len(idx) / n, 2)))
        else:
            result.append(LineTiming(line, -1, -1, 0.0))
    _fill_gaps(result, total)
    for t in result:
        if t.match < LOW_MATCH:
            t.flag = "未识别到，可能漏读" if t.match == 0 else "匹配率低，可能念错"
    return result


def _fill_gaps(result: list[LineTiming], total: float) -> None:
    """未匹配的台词按前后已知时间插值，保证字幕顺序连续"""
    for i, t in enumerate(result):
        if t.start >= 0:
            continue
        prev_end = next((r.end for r in reversed(result[:i]) if r.start >= 0), 0.0)
        nxt = next((r.start for r in result[i + 1:] if r.start >= 0), total)
        gap = max(nxt - prev_end, 0.6)
        # 按字数给一个合理显示时长（每字约 0.4 秒，至少 1 秒），不铺满整个空档
        want = min(gap - 0.1, max(1.0, len(normalize(t.text)) * 0.4))
        t.start = round(prev_end + 0.3 if gap - want > 0.4 else prev_end + 0.05, 2)
        t.end = round(t.start + want, 2)


def transcribe(clip: Path, model: str | Path | None = None,
               prompt: str | None = "以下是普通话的句子。") -> list[tuple[str, float, float]]:
    """Whisper 识别，返回逐字 (字, 开始, 结束)；中文词按字均分时间"""
    import mlx_whisper  # 延迟导入：只在需要时加载

    model = str(model or os.getenv("H3SHORTS_WHISPER_MODEL") or DEFAULT_MODEL)
    res = mlx_whisper.transcribe(str(clip), path_or_hf_repo=model, language="zh",
                                 word_timestamps=True, initial_prompt=prompt,
                                 condition_on_previous_text=False)
    chars = []
    for seg in res.get("segments", []):
        for w in seg.get("words", []):
            text = normalize(w["word"])
            if not text:
                continue
            step = (w["end"] - w["start"]) / len(text)
            chars += [(ch, w["start"] + k * step, w["start"] + (k + 1) * step) for k, ch in enumerate(text)]
    return chars


def voiced_intervals(clip: Path, noise_db: int = -30, min_silence: float = 0.25) -> list[tuple[float, float]]:
    """ffmpeg 静音检测，返回发声区间"""
    res = subprocess.run(["ffmpeg", "-i", str(clip), "-af",
                          f"silencedetect=noise={noise_db}dB:d={min_silence}", "-f", "null", "-"],
                         capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", res.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", res.stderr)]
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", res.stderr)
    total = int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else 0.0
    voiced, cursor = [], 0.0
    for s, e in zip(starts, ends + [total] * (len(starts) - len(ends))):
        if s - cursor > 0.2:
            voiced.append((cursor, s))
        cursor = e
    if total - cursor > 0.2:
        voiced.append((cursor, total))
    return voiced


def assign_by_voice(lines: list[str], voiced: list[tuple[float, float]], total: float) -> list[LineTiming]:
    """兜底方案：把台词按字数比例依次铺进发声区间"""
    if not voiced:
        voiced = [(0.2, max(total - 0.2, 0.5))]
    span = sum(e - s for s, e in voiced)
    weights = [max(len(normalize(l)), 1) for l in lines]
    unit = span / sum(weights)
    # 把发声区间拼成一条连续的"说话时间轴"，再按字数切分
    result, pos = [], 0.0
    for line, w in zip(lines, weights):
        want = w * unit
        start, end = _locate(voiced, pos), _locate(voiced, pos + want)
        result.append(LineTiming(line, round(start, 2), round(end, 2), -1))
        pos += want
    return result


def _locate(timeline: list[tuple[float, float]], offset: float) -> float:
    """在拼接后的发声时间轴上，把"第 offset 秒说话时间"换算回真实时间"""
    for s, e in timeline:
        if offset <= e - s:
            return s + offset
        offset -= e - s
    return timeline[-1][1]


def subs_path(clip: Path) -> Path:
    return clip.with_suffix(".subs.json")


def build(clip: Path, lines: list[str], total: float, use_whisper: bool = True) -> list[LineTiming]:
    """生成并保存一个片段的字幕时间轴，返回结果"""
    timings = None
    if use_whisper and lines:
        try:
            # 雨声、环境声里 Whisper 容易幻听出"请点赞订阅"之类的套话；用本段台词作提示更准，
            # 仍有句子没对上就换通用提示再识别一次，取对上句数多的那次
            timings = align(lines, transcribe(clip, prompt="，".join(lines)), total)
            if any(t.flag for t in timings):
                retry = align(lines, transcribe(clip), total)
                if sum(not t.flag for t in retry) > sum(not t.flag for t in timings):
                    timings = retry
        except Exception as e:  # 模型缺失或识别失败时退回兜底方案
            logger.warning("Whisper 对齐失败，改用静音检测兜底: %s", e)
    if timings is None:
        timings = assign_by_voice(lines, voiced_intervals(clip), total) if lines else []
    subs_path(clip).write_text(json.dumps([asdict(t) for t in timings], ensure_ascii=False, indent=2),
                               encoding="utf-8")
    return timings


def load(clip: Path) -> list[LineTiming] | None:
    p = subs_path(clip)
    if not p.exists():
        return None
    return [LineTiming(**d) for d in json.loads(p.read_text(encoding="utf-8"))]
