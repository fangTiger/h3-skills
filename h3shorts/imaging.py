"""参考图的裁切与上传前压缩"""
import io
from pathlib import Path

from PIL import Image

NO_TEXT = "画面中不要出现任何文字、字幕或水印。"


def fit_ratio(data: bytes, size: str) -> bytes:
    """居中裁切到 size 的宽高比（如 Codex 输出 2:3，首帧需要 9:16），比例一致时原样返回"""
    tw, th = (int(x) for x in size.split("x"))
    img = Image.open(io.BytesIO(data))
    w, h = img.size
    if abs(w / h - tw / th) < 0.01:
        return data
    if w / h > tw / th:  # 太宽，裁左右
        nw = round(h * tw / th)
        box = ((w - nw) // 2, 0, (w - nw) // 2 + nw, h)
    else:                # 太高，裁上下
        nh = round(w * th / tw)
        box = (0, (h - nh) // 2, w, (h - nh) // 2 + nh)
    buf = io.BytesIO()
    img.crop(box).save(buf, format="PNG")
    return buf.getvalue()


def shrink_for_upload(src: Path, out_dir: Path, max_side: int = 1024) -> Path:
    """长边缩到 1024 像素并转 JPEG，H3 会按 544p 重画，传大图只会拖慢上传"""
    img = Image.open(src).convert("RGB")
    img.thumbnail((max_side, max_side))
    out = out_dir / f"{src.stem}.jpg"
    img.save(out, quality=92)
    return out
