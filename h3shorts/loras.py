"""全局插件库：LoRA 权重放在 ~/.h3shorts/loras/，所有项目共用，不进仓库

loras.json 登记每个插件：{名称: {file, md5, weight, trigger, source, author, credit, remote}}。
remote 是上传到 RunningHub 后返回的文件名，首次使用时自动写入。
"""
import hashlib
import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

LORA_DIR = Path(os.getenv("H3SHORTS_LORA_DIR", str(Path.home() / ".h3shorts/loras")))


class LoraError(ValueError):
    pass


def load_registry(folder: Path = LORA_DIR) -> dict:
    path = Path(folder) / "loras.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def get(name: str, folder: Path = LORA_DIR) -> dict:
    reg = load_registry(folder)
    if name not in reg:
        raise LoraError(f"插件 {name} 没有登记在 {Path(folder) / 'loras.json'}（已登记：{'、'.join(reg) or '无'}）")
    if not reg[name].get("remote") and not (Path(folder) / reg[name]["file"]).is_file():
        raise LoraError(f"插件文件不存在：{Path(folder) / reg[name]['file']}")
    return reg[name]


def ensure_remote(client, name: str, folder: Path = LORA_DIR) -> str:
    """返回 RunningHub 上的文件名；没传过就先上传并登记"""
    rec = get(name, folder)
    if rec.get("remote"):
        return rec["remote"]
    path = Path(folder) / rec["file"]
    md5 = hashlib.md5(path.read_bytes()).hexdigest()
    logger.info("首次使用插件 %s，上传到 RunningHub（%.0f MB）", name, path.stat().st_size / 1e6)
    remote = client.upload_lora(path, name, md5)
    reg = load_registry(folder)
    reg[name].update(md5=md5, remote=remote)
    (Path(folder) / "loras.json").write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    return remote
