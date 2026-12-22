"""H3 短片工作流的离线测试：不联网、不扣费"""
import json
import subprocess

import pytest
from PIL import Image

from h3shorts import loras, runninghub, short
from tests.test_runninghub import GOOD


def make_short(tmp_path, **over):
    data = {"title": "测试", "seconds": 5, "style": "二维动画",
            "images": [{"id": "first", "prompt": "首帧", "refs": ["a"]}, {"id": "a", "name": "甲", "prompt": "甲"}],
            "h3_images": ["first", "a"],
            "variants": {"plain": [], "anime": [{"lora": "x", "weight": 0.6}]}, **over}
    (tmp_path / "short.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "images").mkdir(exist_ok=True)
    for i in ("first", "a"):
        Image.new("RGB", (90, 160)).save(tmp_path / "images" / f"{i}.png")
    (tmp_path / "h3.txt").write_text(GOOD, encoding="utf-8")
    return short.Short(tmp_path)


def make_loras(folder):
    folder.mkdir()
    (folder / "x.safetensors").write_bytes(b"abc")
    (folder / "loras.json").write_text(json.dumps({"x": {"file": "x.safetensors"}}))
    return folder


def h3_graph():
    g = {n: {"class_type": t, "inputs": {}} for n, t in runninghub.NODE_TYPES.items()}
    g["127"] = {"class_type": "UNETLoader", "inputs": {}}
    g["128"] = {"class_type": "CLIPLoader", "inputs": {}}
    g["135"] = {"class_type": "PathchSageAttentionKJ", "inputs": {"model": ["127", 0]}}
    return g


class FakeClient:
    def __init__(self):
        self.graphs, self.uploaded_loras = [], []

    def upload(self, path):
        return path.name

    def upload_lora(self, path, name, md5):
        self.uploaded_loras.append((name, md5))
        return "api-lora-cn/x.safetensors"

    def build_graph(self, prompt, names, seconds, ratio, seed, loras=None):
        return {"seed": seed, "loras": loras, "names": names}

    def submit(self, graph):
        self.graphs.append(graph)
        return f"t{len(self.graphs)}"

    def wait(self, task):
        return {"state": "done", "url": "u", "points": 40.0, "run_seconds": 200.0}

    def download(self, url, out):
        out.write_bytes(b"v")
        return out


def test_images_are_ordered_by_reference(tmp_path):
    s = make_short(tmp_path)
    assert short.image_batches(s, ["first", "a"]) == [["a"], ["first"]]
    assert "图1是甲" in short.image_prompt(s, "first")


def test_only_first_frame_is_cropped(tmp_path):
    import io
    s = make_short(tmp_path)

    class Client:
        def generate_image(self, model, prompt, size, refs):
            buf = io.BytesIO()
            Image.new("RGB", (1000, 1500)).save(buf, format="PNG")
            return buf.getvalue()

    short.run_images(Client(), s, force=True)
    assert Image.open(s.image_path("a")).size == (1000, 1500)
    w, h = Image.open(s.image_path("first")).size
    assert abs(w / h - 9 / 16) < 0.01


def test_missing_prompt_blocks_video(tmp_path):
    s = make_short(tmp_path)
    (tmp_path / "h3.txt").unlink()
    client = FakeClient()
    with pytest.raises(short.ShortError, match="缺少提示词"):
        short.run_video(client, s)
    assert client.graphs == []


def test_unknown_reference_is_rejected(tmp_path):
    with pytest.raises(short.ShortError, match="不存在的图"):
        make_short(tmp_path, h3_images=["nope"])


def test_variants_share_seeds_and_lora_uploads_once(tmp_path, monkeypatch):
    monkeypatch.setattr(short, "contact_sheet", lambda clip, out: out)
    s, client, folder = make_short(tmp_path), FakeClient(), make_loras(tmp_path / "loras")
    assert short.run_video(client, s, takes=2, lora_dir=folder) == []
    takes = s.load_state()["takes"]
    assert takes["plain_1"]["seed"] == takes["anime_1"]["seed"] != takes["anime_2"]["seed"]
    assert sorted(len(g["loras"]) for g in client.graphs) == [0, 0, 1, 1]
    assert len(client.uploaded_loras) == 1
    assert loras.load_registry(folder)["x"]["remote"] == "api-lora-cn/x.safetensors"
    short.run_video(client, s, takes=2, lora_dir=folder)   # 已有的版本不重拍
    assert len(client.graphs) == 4


def test_resume_does_not_resubmit(tmp_path, monkeypatch):
    monkeypatch.setattr(short, "contact_sheet", lambda clip, out: out)
    s, client = make_short(tmp_path, variants={"plain": []}), FakeClient()
    s.save_state({"seeds": [1], "takes": {"plain_1": {"seed": 1, "task_id": "old"}}, "upscale": {}})
    assert short.run_video(client, s) == []
    assert client.graphs == [] and s.take_path("plain_1").exists()


def test_lora_node_sits_between_model_and_users(tmp_path):
    client = runninghub.RunningHubClient("k" * 32, cache_dir=tmp_path)
    client._graph = h3_graph()
    g = client.build_graph("p", ["a.jpg"], 15, "9:16", 1, loras=[("r1", 0.6), ("r2", 0.3)])
    assert g["9001"]["inputs"]["model"] == ["127", 0]
    assert g["9002"]["inputs"]["model"] == ["9001", 0]
    assert g["135"]["inputs"]["model"] == ["9002", 0]
    assert g["9001"]["inputs"]["file_name"] == "r1" and g["9001"]["inputs"]["strength_model"] == 0.6
    assert "9001" not in client.build_graph("p", ["a.jpg"], 15, "9:16", 1)


def test_no_balance_is_not_queue_full(tmp_path):
    from types import SimpleNamespace
    client = runninghub.RunningHubClient("k" * 32, cache_dir=tmp_path, runner=lambda *a, **k: SimpleNamespace(
        stdout='{"code": 605, "msg": "NOT_ENOUGH_BALANCE"}', stderr="", returncode=0))
    with pytest.raises(runninghub.NotEnoughBalance):
        client.submit({})


def test_compose_fills_frame_at_24fps(tmp_path):
    s = make_short(tmp_path, finish={"trim": 1, "cards": [{"text": "拳", "start": 0, "end": 1, "style": "move"},
                                                          {"text": "好", "start": 0, "end": 1}]})
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=720x1270:r=24:d=2",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", str(src)], check=True)
    out = short.compose(s, src, tmp_path / "output" / "o.mp4")
    info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                           "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(out)],
                          capture_output=True, text=True).stdout.strip()
    assert info == "720,1280,24/1"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-frames:v", "1", str(tmp_path / "f.png")],
                   check=True)
    img = Image.open(tmp_path / "f.png").convert("L")
    assert img.getpixel((360, 1)) > 230 and img.getpixel((360, 1278)) > 230   # 上下没有黑边


def test_restore_colour_keeps_white(tmp_path):
    """放大版整体偏粉时，校色后白色要回到白色"""
    def clip(name, colour, size):
        path = tmp_path / name
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color={colour}:s={size}:r=24:d=0.5",
                        "-pix_fmt", "yuv420p", str(path)], check=True)
        return path
    out = short.restore_colour(clip("a.mp4", "0xF8F4EC", "90x160"), clip("b.mp4", "0xE8D0E0", "180x320"),
                               tmp_path / "o.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-frames:v", "1", str(tmp_path / "o.png")],
                   check=True)
    r, g, b = Image.open(tmp_path / "o.png").convert("RGB").getpixel((90, 160))
    assert abs(r - 0xF8) < 8 and abs(g - 0xF4) < 8 and abs(b - 0xEC) < 8


def test_music_is_allowed_only_when_enabled(tmp_path):
    s = make_short(tmp_path)
    (tmp_path / "h3.txt").write_text(GOOD.replace("N/A", "Fast war drums."), encoding="utf-8")
    with pytest.raises(short.ShortError, match="non_diegetic_music"):
        short.load_prompt(s)
    s.music = True
    assert "Fast war drums." in short.load_prompt(s)


def test_trigger_words_go_into_description(tmp_path):
    folder = make_loras(tmp_path / "loras")
    reg = loras.load_registry(folder)
    reg["x"]["trigger"] = "prfight1"
    (folder / "loras.json").write_text(json.dumps(reg))
    assert "detailed_description:\nprfight1. The target" in short.with_triggers(GOOD, [{"lora": "x"}], folder)
    assert short.with_triggers(GOOD, [], folder) == GOOD


def test_speed_shortens_output(tmp_path):
    s = make_short(tmp_path, finish={"trim": 2, "speed": 1.25})
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=544x960:r=24:d=2",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", str(src)], check=True)
    out = short.compose(s, src, tmp_path / "output" / "o.mp4")
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout)
    assert abs(d - 1.6) < 0.1


def test_patch_replaces_only_chosen_frames(tmp_path):
    s = make_short(tmp_path, patches={"a_1": [{"from": "b_1", "from_frame": 0, "at_frame": 10, "frames": 5}]})
    (tmp_path / "takes").mkdir()
    for name, colour in (("a_1", "black"), ("b_1", "white")):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color={colour}:s=64x64:r=24:d=1",
                        "-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", "yuv420p", str(s.take_path(name))], check=True)
    assert short.patch_take(s, "b_1") == "b_1"
    out = s.take_path(short.patch_take(s, "a_1"))
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-vf", "scale=1:1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    assert len(raw) == 24 and [i for i, v in enumerate(raw) if v > 128] == [10, 11, 12, 13, 14]


def test_concat_parts_keeps_every_frame_and_syncs_audio(tmp_path):
    clips = []
    for colour in ("black", "white"):
        clips.append(tmp_path / f"{colour}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color={colour}:s=64x64:r=24:d=1",
                        "-f", "lavfi", "-i", "sine=d=0.8", "-pix_fmt", "yuv420p", str(clips[-1])], check=True)
    out = short.concat_parts(clips, tmp_path / "out.mp4")
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-vf", "scale=1:1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    assert [v > 128 for v in raw] == [False] * 24 + [True] * 24


def test_tag_card_pops_then_holds(tmp_path):
    cards = short.expand_tags([{"text": "墨斗·断城", "who": "鲁班", "style": "tag", "start": 1.61, "end": 2}])
    hits = [sum(c["start"] <= f / short.FPS <= c["end"] for c in cards) for f in range(39, 48)]
    assert hits == [1] * 9      # 从起始帧起每帧恰好一张，不漏不叠
    assert len(cards) == len(short.TAG_POP) + 1 and cards[-1]["end"] == 2
    assert all(a["end"] < b["start"] for a, b in zip(cards, cards[1:]))
    short.render_card(cards[0], tmp_path / "a.png")
    assert short.Image.open(tmp_path / "a.png").getbbox()


def test_patch_can_fill_black_at_the_end(tmp_path):
    s = make_short(tmp_path, patches={"a_1": [{"from": "black", "at_frame": 20}]})
    (tmp_path / "takes").mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=64x64:r=24:d=1",
                    "-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", "yuv420p", str(s.take_path("a_1"))], check=True)
    out = s.take_path(short.patch_take(s, "a_1"))
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-vf", "scale=1:1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    assert [v > 128 for v in raw] == [True] * 20 + [False] * 4


def test_chain_cuts_last_frames_and_joins_without_duplicate(tmp_path):
    (tmp_path / "s1").mkdir(), (tmp_path / "s2").mkdir()
    a = make_short(tmp_path / "s1")
    b = make_short(tmp_path / "s2", continue_from={"dir": "../s1", "take": "a_1"}, h3_images=[short.PREV_LAST])
    with pytest.raises(short.ShortError):
        short.prepare_chain(b)          # 上一段还没拍
    (tmp_path / "s1" / "takes").mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=24:d=2.5", "-f", "lavfi",
                    "-i", "color=white:s=64x64:r=24:d=0.5", "-f", "lavfi", "-i", "sine=d=3", "-filter_complex",
                    "[0][1]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", "-pix_fmt", "yuv420p",
                    str(a.take_path("a_1"))], check=True)
    clip = short.prepare_chain(b)
    assert short.frame_count(clip) == short.CHAIN_FRAMES and short.CHAIN_FRAMES % 17 == 5
    assert short.Image.open(b.image_path(short.PREV_LAST)).convert("L").getpixel((30, 30)) > 200
    out = short.concat_parts([a.take_path("a_1"), a.take_path("a_1")], tmp_path / "o.mp4", [False, True])
    assert short.frame_count(out) == 72 + 71


def test_build_graph_accepts_reference_video(tmp_path):
    graph = {"1": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {}}}
    client = runninghub.RunningHubClient.__new__(runninghub.RunningHubClient)
    client.workflow_graph = lambda: {**{n: {"class_type": "x", "inputs": {}} for n in
                                        [runninghub.PROMPT, runninghub.LENGTH, runninghub.SIZE, runninghub.STEPS,
                                         runninghub.SEED, *runninghub.IMAGES, *runninghub.AUDIO]}, "ref": graph["1"]}
    g = client.build_graph("p", ["a.png"], 10, "9:16", 1, videos=["v.mp4"])
    assert g["ref"]["inputs"]["ref_videos.ref_video_0"] == ["9101", 0] and g["9101"]["inputs"]["video"] == "v.mp4"


def test_retime_shortens_only_marked_frames(tmp_path):
    s = make_short(tmp_path, retime={"a_1": [{"from_frame": 0, "to_frame": 24, "speed": 2}]})
    (tmp_path / "takes").mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=24:d=1", "-f", "lavfi",
                    "-i", "color=white:s=64x64:r=24:d=1", "-f", "lavfi", "-i", "sine=d=2", "-filter_complex",
                    "[0][1]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", "-pix_fmt", "yuv420p", str(s.take_path("a_1"))],
                   check=True)
    out = s.take_path(short.retime_take(s, "a_1"))
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-vf", "scale=1:1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    assert [v > 128 for v in raw] == [False] * 12 + [True] * 24
    assert short.retime_take(s, "b_1", "b_1_fix") == "b_1_fix"


def test_retime_skip_cuts_frames(tmp_path):
    s = make_short(tmp_path, retime={"a_1": [{"from_frame": 12, "to_frame": 48, "skip": True}]})
    (tmp_path / "takes").mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=24:d=2", "-f", "lavfi", "-i",
                    "sine=d=2", "-pix_fmt", "yuv420p", str(s.take_path("a_1"))], check=True)
    assert short.frame_count(s.take_path(short.retime_take(s, "a_1"))) == 12


def test_zoom_pushes_in_smoothly(tmp_path):
    keys = [{"frame": 0, "z": 1}, {"frame": 10, "z": 2, "cx": 0.0, "cy": 0.5}]
    assert short.zoom_window(keys, 0) == (1, 0.5, 0.5)
    assert short.zoom_window(keys, 5)[0] == pytest.approx(1.5)
    assert short.zoom_window(keys, 99) == (2, 0.25, 0.5)       # 中心被限制在画面内
    s = make_short(tmp_path, zoom={"a_1": keys})
    (tmp_path / "takes").mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=32x64:r=24:d=1", "-f", "lavfi", "-i",
                    "color=black:s=32x64:r=24:d=1", "-f", "lavfi", "-i", "sine=d=1", "-filter_complex", "[0][1]hstack[v]", "-map",
                    "[v]", "-map", "2:a", "-pix_fmt", "yuv420p", str(s.take_path("a_1"))], check=True)
    out = s.take_path(short.zoom_take(s, "a_1"))
    assert short.frame_count(out) == 24
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-vf", "scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt",
                          "gray", "-"], capture_output=True).stdout
    assert 100 < raw[0] < 155 and raw[-1] > 220                 # 推到左半边后全白
    assert short.zoom_take(s, "b_1") == "b_1"


def test_compose_mixes_separate_music(tmp_path):
    src, song = tmp_path / "v.mp4", tmp_path / "m.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=90x160:r=24:d=3", "-f", "lavfi",
                    "-i", "sine=f=200:d=3", "-pix_fmt", "yuv420p", str(src)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=3000:d=6", str(song)], check=True)
    film = short.SimpleNamespace(root=tmp_path, seconds=3, finish={"music": {"file": "m.mp3", "start": 1}})
    out = short.compose(film, src, tmp_path / "out" / "o.mp4")
    assert short.frame_count(out) == 72
    high = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "highpass=f=2000,volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    assert float(high.split("mean_volume:")[1].split("dB")[0]) > -40      # 高频的配乐确实混进来了


def test_music_can_stop_before_the_end(tmp_path):
    src, song = tmp_path / "v.mp4", tmp_path / "m.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=90x160:r=24:d=4", "-f", "lavfi",
                    "-i", "sine=f=200:d=4", "-pix_fmt", "yuv420p", str(src)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=3000:d=6", str(song)], check=True)
    film = short.SimpleNamespace(root=tmp_path, seconds=4, finish={"music": {"file": "m.mp3", "end": 2}})
    out = short.compose(film, src, tmp_path / "out" / "o.mp4")

    def high(start):
        log = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(start), "-t", "1", "-i", str(out), "-af",
                              "highpass=f=2000,highpass=f=2000,volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        return float(log.split("mean_volume:")[1].split("dB")[0])
    assert high(0.5) - high(2.6) > 20
