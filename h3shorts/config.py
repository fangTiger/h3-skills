"""配置：密钥从仓库根目录的 .env 读取，其余可用环境变量覆盖"""
import logging
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "log"


def _load_dotenv(path: Path) -> None:
    """读取项目根目录 .env（KEY=VALUE），不覆盖已有环境变量"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")

def first_font(*paths: str) -> str:
    """第一个存在的字体；都没有就返回第一个，出错时能看到缺什么"""
    return next((p for p in paths if Path(p).is_file()), paths[0])


# 字幕字体：macOS 黑体、Linux 思源黑体、Windows 雅黑，H3SHORTS_FONT 可指定
SUBTITLE_FONT = os.getenv("H3SHORTS_FONT") or first_font(
    "/System/Library/Fonts/STHeiti Medium.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "C:/Windows/Fonts/msyhbd.ttc")
TITLE_FONT = first_font("/System/Library/Fonts/Supplemental/Songti.ttc", SUBTITLE_FONT)   # 招式名、标签用的粗宋体


def setup_logging() -> None:
    """日志同时输出到终端与 log/h3shorts_{日期}.log"""
    LOG_DIR.mkdir(exist_ok=True)
    log_file = LOG_DIR / f"h3shorts_{date.today():%Y%m%d}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")],
    )
