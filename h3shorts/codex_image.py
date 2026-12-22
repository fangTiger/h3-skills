"""Codex CLI 出图后端（GPT Image 2）

通过 `codex exec` 调用 Codex 内置的图像生成工具，消耗 ChatGPT 订阅额度，不需要额外 API Key。
"""
import logging
import subprocess
import threading
import tempfile
import time
from pathlib import Path

logger = logging.getLogger(__name__)

GENERATED_DIR = Path.home() / ".codex" / "generated_images"

# 并发出图时，兜底查找可能拿到别的任务生成的图；用"已认领"集合避免串图
_claim_lock = threading.Lock()
_claimed: set[Path] = set()


class CodexImageError(RuntimeError):
    """Codex 出图失败"""


def orientation(size: str) -> str:
    w, h = (int(x) for x in size.split("x"))
    return "竖版" if h > w else "横版" if w > h else "方形"


def build_instruction(prompt: str, size: str, out: Path, n_refs: int) -> str:
    """构造给 Codex 的指令：只出图、只保存到指定路径"""
    parts = [f"使用图像生成工具生成一张{orientation(size)}图片，并把生成的图片保存为 {out}。",
             "不要做其他任何事，不要创建或修改其他文件。"]
    if n_refs:
        parts.append(f"已按顺序附上 {n_refs} 张参考图（依次为图1、图2……），生成时请把它们作为参考图输入。")
    parts.append(f"图片内容：{prompt}")
    return "\n".join(parts)


def _newest_generated(since: float) -> Path | None:
    """兜底：在 Codex 默认输出目录中查找本次调用后生成、且未被其他任务认领的最新图片"""
    if not GENERATED_DIR.exists():
        return None
    with _claim_lock:
        files = [p for p in GENERATED_DIR.rglob("*.png")
                 if p.stat().st_mtime >= since and p not in _claimed]
        newest = max(files, key=lambda p: p.stat().st_mtime, default=None)
        if newest is not None:
            _claimed.add(newest)
        return newest


class CodexImageClient:
    def __init__(self, codex_bin: str = "codex", timeout: int = 900, runner=subprocess.run):
        self.codex_bin, self.timeout, self.runner = codex_bin, timeout, runner

    def generate_image(self, model: str, prompt: str, size: str,
                       ref_images: list[Path] | None = None) -> bytes:
        """生成单张图片并返回字节内容（model 参数忽略，由 Codex 决定）"""
        refs = [Path(p).resolve() for p in ref_images or []]
        with tempfile.TemporaryDirectory(prefix="codex_img_") as tmp:
            out = Path(tmp) / "out.png"
            cmd = [self.codex_bin, "exec", "--skip-git-repo-check", "--ephemeral",
                   "--sandbox", "workspace-write", "-C", tmp]
            for r in refs:
                cmd += ["-i", str(r)]
            cmd.append("-")  # 指令走 stdin，避免被 -i 的多值参数吞掉
            start = time.time()
            logger.info("Codex 出图中（参考图 %d 张）……", len(refs))
            res = self.runner(cmd, input=build_instruction(prompt, size, out, len(refs)),
                              capture_output=True, text=True, timeout=self.timeout)
            if res.returncode != 0:
                raise CodexImageError(f"codex exec 失败: {res.stderr[-800:]}")
            src = out if out.exists() else _newest_generated(start)
            if src is None:
                raise CodexImageError(f"未找到 Codex 生成的图片，输出: {res.stdout[-800:]}")
            logger.info("Codex 出图完成，耗时 %.0fs", time.time() - start)
            return src.read_bytes()
