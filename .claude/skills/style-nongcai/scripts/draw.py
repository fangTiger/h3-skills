"""浓彩怪谈画风出图脚本：只用标准库，调用 Codex CLI 出图，用的是 ChatGPT 订阅额度

用法：python3 ~/.claude/skills/style-nongcai/scripts/draw.py 清单.json [图名 ...]
不写图名就补齐没出的图；写了图名就重出，会覆盖旧图。图片存到清单旁边的 images/ 目录。

清单格式：
{"images": {"图名": {"prompt": "画什么", "palette": "配色和光源", "refs": ["图名或图片路径"]}}}
画风词自动取 skill 自带的 style.json；清单里写了 "style" 就用清单的，写空字符串表示不加（局部修改时用）。
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
GENERATED = Path.home() / ".codex" / "generated_images"
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def find_ref(ref: str, base: Path) -> Path:
    """参考图可以写图名（在 images/ 里找），也可以写图片路径"""
    for p in (base / "images" / f"{ref}.png", base / ref, Path(ref).expanduser()):
        if p.is_file():
            return p.resolve()
    raise FileNotFoundError(f"找不到参考图：{ref}")


def generate(prompt: str, refs: list[Path]) -> bytes:
    """调用 Codex 出一张图，返回图片内容"""
    with tempfile.TemporaryDirectory(prefix="nongcai_") as tmp:
        out = Path(tmp) / "out.png"
        cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--sandbox", "workspace-write", "-C", tmp]
        for r in refs:
            cmd += ["-i", str(r)]
        text = f"使用图像生成工具生成一张竖版图片，并把生成的图片保存为 {out}。\n不要做其他任何事，不要创建或修改其他文件。\n"
        if refs:
            text += f"已按顺序附上 {len(refs)} 张参考图（依次为图1、图2……），生成时请把它们作为参考图输入。\n"
        res = subprocess.run(cmd + ["-"], input=text + f"图片内容：{prompt}", capture_output=True, text=True, timeout=300)
        if res.returncode != 0:
            raise RuntimeError(f"codex 执行失败：{res.stderr[-300:]}")
        if out.exists():
            return out.read_bytes()
        # Codex 没按路径存盘时，只到本次会话自己的目录里找，避免并行时拿错别人的图
        for sid in dict.fromkeys(UUID.findall(res.stderr + res.stdout)):
            files = sorted((GENERATED / sid).glob("*.png"), key=lambda p: p.stat().st_mtime)
            if files:
                return files[-1].read_bytes()
        raise RuntimeError(f"没找到生成的图片：{res.stdout[-300:]}")


def draw(name: str, item: dict, style: str, base: Path) -> tuple[bool, str]:
    """出一张图，失败重试一次，互不影响"""
    prompt = "\n".join(filter(None, [item["prompt"], style and f"画风：{style}", item.get("palette")]))
    out = base / "images" / f"{name}.png"
    err = ""
    for _ in range(2):
        try:
            data = generate(prompt, [find_ref(r, base) for r in item.get("refs", [])])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            return True, f"{name} 完成：{out}"
        except Exception as e:  # noqa: BLE001  单张失败不影响其他图
            err = str(e)
    return False, f"{name} 失败：{err}"


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    cfg_path = Path(sys.argv[1]).resolve()
    cfg, base = json.loads(cfg_path.read_text(encoding="utf-8")), cfg_path.parent
    style = cfg.get("style", json.loads((SKILL / "style.json").read_text(encoding="utf-8"))["style"])
    names = sys.argv[2:] or [n for n in cfg["images"] if not (base / "images" / f"{n}.png").exists()]
    unknown = [n for n in names if n not in cfg["images"]]
    if unknown:
        print(f"清单里没有：{'、'.join(unknown)}")
        return 1
    ok, seen = True, {}
    with ThreadPoolExecutor(4) as pool:
        for good, msg in pool.map(lambda n: draw(n, cfg["images"][n], style, base), names):
            ok &= good
            print(msg, flush=True)
    for n in names:
        p = base / "images" / f"{n}.png"
        if p.exists():
            key = hashlib.md5(p.read_bytes()).hexdigest()
            if key in seen:
                ok = False
                print(f"串图：{n} 和 {seen[key]} 是同一张，单独重出其中一张")
            seen.setdefault(key, n)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
