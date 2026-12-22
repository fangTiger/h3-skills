"""MiniMax H3 六段式提示词的格式检查

六段结构来自 MiniMax 官方提示词指南；否定句会把字幕、配乐招进来的经验参考
github.com/garycaogan/h3-ref-video（MIT）。
"""
import re

SECTIONS = ["subject_definitions", "summary", "retention_analysis", "detailed_description",
            "overall_soundscape", "non_diegetic_music"]
# 针对音乐/字幕/文字/水印/品牌等的否定句：工作流没有负面分支，写出来反而会招进画面
NEGATIVE = re.compile(
    r"\b(no|not|without|never|avoid|don't|do not|free of)\b[^.\n]{0,40}\b(music|soundtrack|score|subtitles?|"
    r"captions?|on-screen text|text overlays?|watermarks?|logos?|brands?|narration|voice-?over|singing)\b", re.I)

class H3PromptError(RuntimeError):
    pass


def sections(text: str) -> dict:
    """{段名: 正文}；缺段或顺序不对时报错"""
    found = [(m.start(), m.group(1)) for m in re.finditer(r"^\s*(" + "|".join(SECTIONS) + r")\s*:", text, re.M)]
    names = [n for _, n in found]
    if names != SECTIONS:
        raise H3PromptError("六段不全或顺序不对：" + "、".join(names))
    out = {}
    for k, (pos, name) in enumerate(found):
        end = found[k + 1][0] if k + 1 < len(found) else len(text)
        out[name] = text[pos:end].split(":", 1)[1].strip()
    return out


def problems(text: str, n_images: int) -> list[str]:
    """提交前的格式检查，返回问题清单（空 = 通过）"""
    try:
        parts = sections(text)
    except H3PromptError as e:
        return [str(e)]
    out = []
    for name in ("detailed_description", "overall_soundscape"):
        for m in NEGATIVE.finditer(parts[name]):
            out.append(f"{name} 含否定句「{m.group(0)}」，要改成只描述画面里有的东西")
    used = {int(n) for n in re.findall(r"<Picture (\d+)>", text)}
    if used and max(used) > n_images:
        out.append(f"只有 {n_images} 张参考图，却引用了 <Picture {max(used)}>")
    if "[Shot 1]" not in parts["detailed_description"]:
        out.append("detailed_description 缺少 [Shot 1]")
    if parts["non_diegetic_music"].strip().upper() != "N/A":
        out.append("non_diegetic_music 必须是 N/A")
    return out
