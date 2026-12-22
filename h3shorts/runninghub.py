"""RunningHub 客户端：通过工作流 API 调用 MiniMax H3 加速版参考生视频

做法借鉴 github.com/garycaogan/h3-ref-video（MIT）：
- 工作流是 RunningHub 用户 user_3ww6n2yr 发布的公开工作流「加速版-MiniMax H3｜多参图像音频极速生视频」，
  节点图归原作者，不随仓库分发；本地缓存在 ~/.cache/h3shorts/，提交任务时必须带上整张图（只给 ID 会返回 810）。
- 按机器时间计费：实测 32 次出片都是每机器秒 0.17 积分；免费积分不能用于 API（错误码 821），余额接口只给总数。
- 全部 HTTP 走 curl：curl 使用系统钥匙串证书，本机 Python 的证书链校验会失败。
- Key 只放在请求里，日志与异常信息中一律替换为 [key]。
"""
import json
import logging
import os
import subprocess
import time
from pathlib import Path

logger = logging.getLogger(__name__)

BASE = os.getenv("RUNNINGHUB_BASE", "https://www.runninghub.cn")
H3_WORKFLOW_ID = os.getenv("RH_H3_WORKFLOW_ID", "2113525277564424193")
CACHE_DIR = Path(os.getenv("H3SHORTS_CACHE", str(Path.home() / ".cache/h3shorts")))

# 工作流里需要填写的节点号及其类型（加载节点图时逐个核对，作者改过工作流就停下）
PROMPT, LENGTH, SIZE, STEPS, SEED = "250", "205", "230", "124", "129"
IMAGES = ["231", "232", "233", "234", "235", "236", "237", "238", "239"]  # 对应 <Picture 1>…<Picture 9>
AUDIO = ["247", "248", "249"]
NODE_TYPES = {PROMPT: "CR Prompt Text", LENGTH: "ImpactSwitch", SIZE: "MiniMaxH3ReferenceToVideo",
              STEPS: "BasicScheduler", SEED: "RandomNoise",
              **{n: "LoadImage" for n in IMAGES}, **{n: "LoadAudio" for n in AUDIO}}
# 放大：RunningHub 用户 C-KIRIN 的公开工作流「视频高清放大+补帧：SeedVR2」
SEEDVR_WORKFLOW_ID = os.getenv("RH_SEEDVR_WORKFLOW_ID", "1989896719183867905")
SEEDVR_NODES = {"16": "VHS_LoadVideo", "65": "SeedVR2", "71": "Int"}
# 配音：RunningHub 公开工作流「IndexTTS2」（音色克隆 + 情绪描述），13=音色参考、15=情绪参考、14=文本
TTS_WORKFLOW_ID = os.getenv("RH_TTS_WORKFLOW_ID", "1986387550254333953")
TTS_NODES = {"12": "IndexTTS2Run", "13": "LoadAudio", "14": "PrimitiveStringMultiline", "15": "LoadAudio",
             "37": "AudioCrop", "38": "AudioCrop"}
SIZES = {"9:16": (544, 960), "16:9": (960, 544), "1:1": (736, 736)}
MAX_IMAGES = len(IMAGES)
MIN_SECONDS, MAX_SECONDS = 5, 15
DEFAULT_STEPS = int(os.getenv("H3_STEPS", "20"))

# 计费估算：2026-12-02 实测 12 秒成片机器时间 204 秒、扣 34.68 积分（约 2.9 积分/秒成片），
# 机器时间随排队负载浮动，按 4 积分/秒留余量；入门版 35 元 = 3500 积分
POINTS_PER_OUTPUT_SECOND = float(os.getenv("RH_POINTS_PER_SECOND", "4.0"))
POINT_CNY = float(os.getenv("RH_POINT_CNY", "0.01"))


class RunningHubError(RuntimeError):
    pass


class QueueFull(RunningHubError):
    """并发已满（会员 Key 421），任务没有被接下，也没有扣费，可以稍后重交"""


class NotEnoughBalance(RunningHubError):
    """积分不足，重试没有意义，需要充值"""


def estimate_points(seconds: float, rate: float | None = None) -> float:
    return round(max(MIN_SECONDS, seconds) * (rate or POINTS_PER_OUTPUT_SECOND), 1)


class RunningHubClient:
    def __init__(self, api_key: str | None = None, runner=subprocess.run, cache_dir: Path = CACHE_DIR):
        self.key = api_key or os.getenv("RUNNINGHUB_API_KEY", "")
        if not self.key:
            raise RunningHubError("缺少 RUNNINGHUB_API_KEY：在项目根目录 .env 中配置（RunningHub 控制台「API 调用」）")
        self.run = runner
        self.cache_dir = Path(cache_dir)
        self._graph: dict | None = None

    # ---------------- 底层请求 ----------------
    def _redact(self, text: str) -> str:
        return text.replace(self.key, "[key]")

    def _post(self, path: str, body: dict, timeout: int = 60, tries: int = 3) -> dict:
        """JSON POST；网络错误重试（提交任务只试一次，避免重复提交）"""
        payload = json.dumps({"apiKey": self.key, **body}, ensure_ascii=False)
        cmd = ["curl", "-s", "-X", "POST", BASE + path, "--max-time", str(timeout),
               "-H", "Content-Type: application/json", "-H", "Authorization: Bearer " + self.key,
               "--data-binary", "@-"]
        last = ""
        for attempt in range(tries):
            res = self.run(cmd, input=payload, capture_output=True, text=True, timeout=timeout + 30)
            try:
                return json.loads(res.stdout)
            except (ValueError, TypeError):
                last = self._redact((res.stdout or res.stderr or "")[:200])
                time.sleep(4 * (attempt + 1))
        raise RunningHubError(f"RunningHub {path} 无响应：{last}")

    # ---------------- 账户与节点图 ----------------
    def account(self) -> dict:
        return self._post("/uc/openapi/accountStatus", {"apikey": self.key}).get("data") or {}

    def workflow_graph(self) -> dict:
        """H3 工作流节点图：本地缓存优先，没有再用 API 取；节点对不上就报错"""
        if self._graph is not None:
            return self._graph
        cache = self.cache_dir / f"rh-workflow-{H3_WORKFLOW_ID}.json"
        if cache.is_file():
            g = json.loads(cache.read_text(encoding="utf-8"))
        else:
            out = self._post("/api/openapi/getJsonApiFormat", {"workflowId": H3_WORKFLOW_ID})
            data = out.get("data")
            prompt = data.get("prompt") if isinstance(data, dict) else None
            if out.get("code") != 0 or not prompt:
                raise RunningHubError(
                    f"取不到 H3 工作流节点图（{out.get('code')} {out.get('msg')}）。请在 "
                    f"https://www.runninghub.cn/post/{H3_WORKFLOW_ID} 下载 API 格式节点图，保存为 {cache}")
            g = json.loads(prompt) if isinstance(prompt, str) else prompt
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
        bad = [n for n, t in NODE_TYPES.items() if g.get(n, {}).get("class_type") != t]
        if bad:
            raise RunningHubError(f"H3 工作流节点对不上（{', '.join(bad)}），作者可能改过工作流；"
                                  f"删除 {cache} 重取，仍不行需改 runninghub.py 的节点表")
        self._graph = g
        return g

    def build_graph(self, prompt: str, image_names: list[str], seconds: int, ratio: str, seed: int,
                    steps: int | None = None, loras: list[tuple[str, float]] | None = None,
                    videos: list[str] | None = None, audios: list[str] | None = None) -> dict:
        """填好本次任务的节点图；时长按秒选档（5–15 秒），工作流自动对齐到 17k+5 帧

        loras 为 [(RunningHub 上的文件名, 权重)]，依次串在主模型加载节点之后；
        videos 为参考视频（24 帧、2–15 秒，最多 3 段），对应提示词里的 <Video N>，用于续拍；
        audios 为音色参考（最多 3 段），对应 <Audio N>。"""
        if not 1 <= len(image_names) <= MAX_IMAGES:
            raise RunningHubError(f"H3 参考图要 1 到 {MAX_IMAGES} 张，这一段有 {len(image_names)} 张")
        if ratio not in SIZES:
            raise RunningHubError(f"H3 画幅只支持 {', '.join(SIZES)}，当前 {ratio}")
        g = json.loads(json.dumps(self.workflow_graph()))
        g[PROMPT]["inputs"]["prompt"] = prompt
        g[LENGTH]["inputs"]["select"] = max(1, min(11, round(float(seconds)) - 4))  # input1..11 = 5..15 秒
        g[SIZE]["inputs"]["width"], g[SIZE]["inputs"]["height"] = SIZES[ratio]
        g[STEPS]["inputs"]["steps"] = int(steps or DEFAULT_STEPS)
        g[SEED]["inputs"]["noise_seed"] = int(seed)
        for node, name in zip(IMAGES, image_names + ["None"] * MAX_IMAGES):
            g[node]["inputs"]["image"] = name
        if len(audios or []) > len(AUDIO):
            raise RunningHubError(f"H3 音色参考最多 {len(AUDIO)} 段")
        for node, name in zip(AUDIO, (audios or []) + ["None"] * len(AUDIO)):
            g[node]["inputs"]["audio"] = name
        if loras:
            self._insert_loras(g, loras)
        if videos:
            if len(videos) > 3:
                raise RunningHubError("H3 参考视频最多 3 段")
            ref = [n for n, v in g.items() if v["class_type"] == "MiniMaxH3ReferenceToVideo"]
            if len(ref) != 1:
                raise RunningHubError("H3 工作流里找不到参考节点，无法接入参考视频")
            for i, name in enumerate(videos):
                node = str(9101 + i)
                g[node] = {"class_type": "VHS_LoadVideo",
                           "inputs": {"video": name, "force_rate": 24, "force_size": "Disabled", "custom_width": 0,
                                      "custom_height": 0, "frame_load_cap": 0, "skip_first_frames": 0,
                                      "select_every_nth": 1, "format": "AnimateDiff"}}
                g[ref[0]]["inputs"][f"ref_videos.ref_video_{i}"] = [node, 0]
        return g

    @staticmethod
    def _insert_loras(g: dict, loras: list[tuple[str, float]]) -> None:
        """把 RHLoraLoader 串在主模型（UNETLoader）和它的下游节点之间"""
        unet = [n for n, v in g.items() if v["class_type"] == "UNETLoader"]
        clip = [n for n, v in g.items() if v["class_type"] == "CLIPLoader"]
        if len(unet) != 1 or len(clip) != 1:
            raise RunningHubError("H3 工作流里主模型或文本编码器加载节点不是一个，无法接入 LoRA")
        source = [unet[0], 0]
        users = [(n, k) for n, v in g.items() for k, x in v["inputs"].items() if x == source]
        for i, (name, weight) in enumerate(loras):
            node = str(9001 + i)
            # 官方截图里参数叫 file_name，第三方文档写 lora_name，两个都填；这些 LoRA 不含文本编码器权重
            g[node] = {"class_type": "RHLoraLoader",
                       "inputs": {"model": source, "clip": [clip[0], 0], "file_name": name, "lora_name": name,
                                  "strength_model": float(weight), "strength_clip": 0.0}}
            source = [node, 0]
        for n, k in users:
            g[n]["inputs"][k] = source

    def build_seedvr_graph(self, video_name: str, short_side: int = 720) -> dict:
        """SeedVR2 直接读原视频（去掉工作流自带的 0.3MP 预缩小节点 68/69），节点 71 设输出短边"""
        g = json.loads(json.dumps(self.fetch_graph(SEEDVR_WORKFLOW_ID, SEEDVR_NODES)))
        g["16"]["inputs"]["video"] = video_name
        g["65"]["inputs"]["images"] = ["16", 0]
        g["65"]["inputs"]["seed"] = 42
        g["71"]["inputs"]["value"] = int(short_side)
        g.pop("68", None)
        g.pop("69", None)
        return g

    def build_tts_graph(self, voice_name: str, voice_seconds: float, text: str, emotion: str = "") -> dict:
        """IndexTTS2：音色和情绪参考都用同一段角色原声；给了情绪描述就按描述控制语气；只留 MP3 输出"""
        g = json.loads(json.dumps(self.fetch_graph(TTS_WORKFLOW_ID, TTS_NODES)))
        end = f"0:{min(59, int(voice_seconds) + 1):02d}"
        for load, crop in (("13", "37"), ("15", "38")):
            g[load]["inputs"]["audio"] = voice_name
            g[crop]["inputs"]["start_time"], g[crop]["inputs"]["end_time"] = "0:00", end
        g["14"]["inputs"]["value"] = text
        g["12"]["inputs"]["use_emo_text"] = bool(emotion)
        g["12"]["inputs"]["emo_text"] = emotion
        g.pop("17", None)  # 另一个 SaveAudio（flac），避免一次任务两份输出
        return g

    # ---------------- 任务 ----------------
    def upload(self, path: Path) -> str:
        """上传输入文件，返回 RunningHub 给的文件名（原样填进 LoadImage 节点）"""
        cmd = ["curl", "-s", "-X", "POST", BASE + "/task/openapi/upload", "--max-time", "300",
               "-H", "Authorization: Bearer " + self.key,
               "-F", "apiKey=" + self.key, "-F", "fileType=input", "-F", f"file=@{path}"]
        last = ""
        for attempt in range(4):  # 上传接口偶尔断连
            res = self.run(cmd, capture_output=True, text=True, timeout=330)
            try:
                out = json.loads(res.stdout)
                if out.get("code") == 0 and (out.get("data") or {}).get("fileName"):
                    return out["data"]["fileName"]
                last = self._redact(json.dumps(out, ensure_ascii=False)[:200])
            except (ValueError, TypeError):
                last = self._redact((res.stdout or "")[:200])
            time.sleep(5 * (attempt + 1))
        raise RunningHubError(f"上传 {Path(path).name} 失败：{last}")

    def upload_lora(self, path: Path, name: str, md5: str) -> str:
        """上传 LoRA 权重，返回 RHLoraLoader 节点要填的文件名（平台按 MD5 缓存）"""
        out = self._post("/api/openapi/getLoraUploadUrl", {"loraName": name, "md5Hex": md5})
        data = out.get("data") or {}
        if out.get("code") != 0 or not data.get("fileName"):
            raise RunningHubError("取不到 LoRA 上传地址：" + self._redact(json.dumps(out, ensure_ascii=False)[:300]))
        if data.get("url"):
            res = self.run(["curl", "-s", "-X", "PUT", "-T", str(path), "--max-time", "1200",
                            "-H", "Content-Type: application/octet-stream", "-o", "/dev/null",
                            "-w", "%{http_code}", data["url"]], capture_output=True, text=True, timeout=1230)
            if res.stdout.strip() not in ("200", "201", "204"):
                raise RunningHubError(f"LoRA {name} 上传失败，HTTP {res.stdout.strip()[:20]}")
        return data["fileName"]

    def fetch_graph(self, workflow_id: str, nodes: dict) -> dict:
        """任意公开工作流的 API 节点图（缓存到本地），并核对需要填写的节点类型"""
        cache = self.cache_dir / f"rh-workflow-{workflow_id}.json"
        if cache.is_file():
            g = json.loads(cache.read_text(encoding="utf-8"))
        else:
            out = self._post("/api/openapi/getJsonApiFormat", {"workflowId": workflow_id})
            data = out.get("data")
            prompt = data.get("prompt") if isinstance(data, dict) else None
            if out.get("code") != 0 or not prompt:
                raise RunningHubError(f"取不到工作流 {workflow_id} 的节点图：{out.get('code')} {out.get('msg')}")
            g = json.loads(prompt) if isinstance(prompt, str) else prompt
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
        bad = [n for n, t in nodes.items() if g.get(n, {}).get("class_type") != t]
        if bad:
            raise RunningHubError(f"工作流 {workflow_id} 节点对不上（{', '.join(bad)}），删除 {cache} 重取")
        return g

    def submit(self, graph: dict, workflow_id: str = H3_WORKFLOW_ID) -> str:
        out = self._post("/task/openapi/create",
                         {"workflowId": workflow_id, "workflow": json.dumps(graph, ensure_ascii=False),
                          "addMetadata": False}, tries=1)
        msg = str(out.get("msg") or "")
        if out.get("code") == 821:
            raise NotEnoughBalance("付费积分不足：免费积分不能用于 API，要充值付费积分后重跑（已提交的任务不受影响）")
        if out.get("code") == 605 or "NOT_ENOUGH_BALANCE" in msg:
            raise NotEnoughBalance("RunningHub 积分不足，请充值后重跑：" + self._redact(msg[:200]))
        if out.get("code") in (421, 415) or "QUEUE_MAXED" in msg:
            raise QueueFull(self._redact(json.dumps(out, ensure_ascii=False)[:200]))
        task = (out.get("data") or {}).get("taskId")
        if out.get("code") != 0 or not task:
            raise RunningHubError("RunningHub 没有接下任务：" + self._redact(json.dumps(out, ensure_ascii=False)[:300]))
        return str(task)

    def poll(self, task: str) -> dict:
        """返回 {state: running|done|failed, url, points, money, run_seconds, error}"""
        out = self._post("/task/openapi/outputs", {"taskId": task})
        code = out.get("code")
        if code in (804, 813):  # 运行中 / 排队中
            return {"state": "running", "queued": code == 813}
        if code == 805:
            reason = (out.get("data") or {}).get("failedReason") or out.get("msg")
            if isinstance(reason, dict):
                reason = f"{reason.get('node_name', '')} {reason.get('exception_type', '')}: " \
                         f"{str(reason.get('exception_message', ''))[:200]}"
            return {"state": "failed", "error": str(reason)[:300]}
        if code != 0 or not out.get("data"):
            return {"state": "running", "note": f"{code} {out.get('msg', '')}"[:60]}
        items = out["data"]
        item = next((d for d in items if str(d.get("fileType", "")).lower() in ("mp4", "mov", "webm", "mp3", "wav", "flac")),
                    items[0])
        return {"state": "done", "url": item.get("fileUrl"),
                # 积分账户（settleMode=POINT）扣费在 chargedPoint，币账户在 consumeCoins
                "points": float(item.get("chargedPoint") or item.get("consumeCoins") or 0),
                "money": float(item.get("consumeMoney") or 0),
                "run_seconds": float(item.get("taskCostTime") or 0)}

    def wait(self, task: str, interval: float = 20, timeout: float = 3600) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            res = self.poll(task)
            if res["state"] != "running":
                return res
            time.sleep(interval)
        # 用抛错而不是“失败”：调用方遇到失败会清掉任务号，重跑就会再交一次、再扣一次
        raise RunningHubError(f"等了 {timeout:.0f} 秒还没出结果，任务 {task} 还在跑；重跑同一条命令会接着取，不重复扣费")

    def download(self, url: str, out: Path) -> Path:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".part")
        res = self.run(["curl", "-s", "-L", "--retry", "6", "--retry-all-errors", "--retry-delay", "5",
                        "-o", str(tmp), url], capture_output=True, text=True, timeout=900)
        if res.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 1000:
            raise RunningHubError(f"下载失败：{url[:120]}")
        tmp.replace(out)
        return out
