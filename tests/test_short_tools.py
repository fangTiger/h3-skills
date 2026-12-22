"""短片工具的离线测试：审片、重演检查、放大缓存、提交前检查。不联网、不扣费"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from h3shorts import loras, runninghub, short
from tests.test_runninghub import GOOD
from tests.test_short import FakeClient, h3_graph, make_loras, make_short


def clip(path, source="testsrc=s=64x112:r=24:d=2", seconds=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", source, "-f", "lavfi", "-i",
                    f"sine=d={seconds}", "-pix_fmt", "yuv420p", "-shortest", str(path)], check=True)
    return path


def say(text):
    return GOOD.replace("走吧。", text)


# ---------------- 审片图 ----------------
@pytest.mark.parametrize("seconds", [5, 10])
def test_contact_sheet_has_no_empty_cells(tmp_path, seconds):
    src = clip(tmp_path / "a.mp4", f"color=white:s=90x160:r=24:d={seconds}", seconds)
    img = Image.open(short.contact_sheet(src, tmp_path / "a.jpg")).convert("L")
    cells = seconds * 2
    cols, w = min(6, cells), img.width // min(6, cells)
    rows = -(-cells // cols)
    h = img.height // rows
    for i in range(cells):
        assert img.getpixel((i % cols * w + w // 2, i // cols * h + h // 2)) > 200      # 每格都有画面
    assert min(img.crop((0, 0, w // 2, h // 6)).tobytes()) < 60                         # 左上角有帧号


# ---------------- 重演检查 ----------------
def moving(path, start, seconds):
    """匀速移动的画面：start 是从第几帧开始"""
    return clip(path, f"testsrc2=s=136x240:r=24:d={start / 24 + seconds},trim=start_frame={start},setpts=PTS-STARTPTS", seconds)


def test_replay_is_measured(tmp_path):
    ref = moving(tmp_path / "ref.mp4", 0, 56 / 24)
    assert short.replay_frames(ref, moving(tmp_path / "good.mp4", 55, 3)) == 0     # 从最后一帧接着走
    assert short.replay_frames(ref, moving(tmp_path / "bad.mp4", 35, 3)) == 20     # 倒回 20 帧重演


def test_video_keeps_reference_and_reports_replay(tmp_path, monkeypatch):
    make_short((tmp_path / "s1"), ) if (tmp_path / "s1").mkdir() is None else None
    (tmp_path / "s2").mkdir()
    s = make_short(tmp_path / "s2", variants={"plain": []}, continue_from={"dir": "../s1", "take": "a_1"},
                   h3_images=["prev_last", "a"])
    moving(tmp_path / "s1" / "takes" / "a_1.mp4", 0, 3)
    replayed = moving(tmp_path / "new.mp4", 72 - 1 - 20, 3)

    class Client(FakeClient):
        def build_graph(self, *a, videos=None, **k):
            return {}

        def download(self, url, out):
            return Path(shutil.copy(replayed, out))

    assert short.run_video(Client(), s) == []
    assert s.load_state()["takes"]["plain_1"]["replay"] == 20
    assert short.frame_count(tmp_path / "s2" / "takes" / "plain_1.ref.mp4") == short.CHAIN_FRAMES


# ---------------- 放大 ----------------
class Upscaler(FakeClient):
    def __init__(self, fail=()):
        super().__init__()
        self.fail = set(fail)

    def build_seedvr_graph(self, name, width):
        return {"name": name}

    def submit(self, graph, workflow_id=None):
        self.graphs.append(graph["name"])
        return graph["name"]

    def wait(self, task):
        return {"state": "failed", "error": "坏了"} if any(f in task for f in self.fail) else super().wait(task)


@pytest.fixture
def film(tmp_path, monkeypatch):
    monkeypatch.setattr(short, "restore_colour", lambda src, up, out: Path(shutil.copy(src, out)))
    for d in ("s1", "s2"):
        (tmp_path / d).mkdir()
        make_short(tmp_path / d)
        clip(tmp_path / d / "takes" / f"{d}_1.mp4", seconds=1, source="testsrc=s=64x112:r=24:d=1")
    (tmp_path / "film.json").write_text(json.dumps({"title": "片", "parts": [
        {"dir": "s1", "take": "s1_1"}, {"dir": "s2", "take": "s2_1"}]}), encoding="utf-8")
    return tmp_path


def edit(folder, **over):
    path = folder / "short.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **over}), encoding="utf-8")


def test_only_edited_part_is_upscaled_again(film):
    client = Upscaler()
    short.finish_parts(film, True, client)
    assert sorted(client.graphs) == ["s1_1.mp4", "s2_1.mp4"]
    short.finish_parts(film, True, client)
    assert len(client.graphs) == 2                              # 没改剪辑就不重复花钱
    edit(film / "s2", zoom={"s2_1": [{"frame": 0, "z": 1.5}]})
    short.finish_parts(film, True, client)
    edit(film / "s2", zoom={"s2_1": [{"frame": 0, "z": 1.8}]})   # 帧数和文件名都没变，也要认出来
    short.finish_parts(film, True, client)
    assert client.graphs[2:] == ["s2_1_zm.mp4", "s2_1_zm.mp4"]


def test_failed_upscale_does_not_block_others(film):
    with pytest.raises(short.RunningHubError, match="s1"):
        short.finish_parts(film, True, Upscaler(fail=["s1_1"]))
    assert (film / "s2" / "takes" / "s2_1_hd.mp4").exists()
    client = Upscaler()
    short.finish_parts(film, True, client)
    assert client.graphs == ["s1_1.mp4"]


def test_old_upscale_without_record_needs_confirmation(film):
    for d in ("s1", "s2"):
        shutil.copy(film / d / "takes" / f"{d}_1.mp4", film / d / "takes" / f"{d}_1_hd.mp4")
    client = Upscaler()
    with pytest.raises(short.ShortError, match="--keep-hd"):
        short.finish_parts(film, True, client)
    short.finish_parts(film, True, client, keep_hd=True)
    short.finish_parts(film, True, client)                      # 确认过一次就记住
    assert client.graphs == []


# ---------------- 预算 ----------------
def test_estimate_depends_on_kind_and_chain(tmp_path):
    fight = short.estimate_take(make_short(tmp_path, seconds=10))
    talk = short.estimate_take(make_short(tmp_path, seconds=10, kind="dialogue"))
    chained = short.estimate_take(make_short(tmp_path, seconds=10, continue_from={"dir": "x", "take": "y"}))
    assert talk < fight < chained and chained == pytest.approx(49)
    with pytest.raises(short.ShortError, match="kind"):
        make_short(tmp_path, kind="不存在")


def test_821_asks_for_paid_points(tmp_path):
    from types import SimpleNamespace
    client = runninghub.RunningHubClient("k" * 32, cache_dir=tmp_path, runner=lambda *a, **k: SimpleNamespace(
        stdout='{"code": 821, "msg": "免费积分不可用于 API 调用"}', stderr="", returncode=0))
    with pytest.raises(runninghub.NotEnoughBalance, match="付费积分"):
        client.submit({})


# ---------------- 触发词 ----------------
def test_final_trigger_only_on_finale(tmp_path):
    folder = make_loras(tmp_path / "loras")
    reg = loras.load_registry(folder)
    reg["x"].update(trigger="prfight1", trigger_final="prfin1")
    (folder / "loras.json").write_text(json.dumps(reg))
    assert "prfin1" not in short.with_triggers(GOOD, [{"lora": "x"}], folder)
    assert "\nprfight1, prfin1. The" in short.with_triggers(GOOD, [{"lora": "x"}], folder, finale=True)
    typed = GOOD.replace("The target video", "prfight1. The target video")
    assert short.with_triggers(typed, [{"lora": "x"}], folder).count("prfight1") == 1     # 手写过就不重复加
    with pytest.raises(short.ShortError, match="prfin1"):
        short.with_triggers(GOOD.replace("The target", "prfin1. The target"), [{"lora": "x"}], folder)


# ---------------- 提交前检查 ----------------
def test_too_much_dialogue_is_blocked(tmp_path):
    s = make_short(tmp_path)
    (tmp_path / "h3.txt").write_text(say("字" * 40 + "。"), encoding="utf-8")
    with pytest.raises(short.ShortError, match="台词 40 字"):
        short.load_prompt(s)
    s.dense_dialogue = True
    assert short.load_prompt(s)


def test_tight_dialogue_only_warns(tmp_path, caplog):
    s = make_short(tmp_path)
    (tmp_path / "h3.txt").write_text(say("字" * 15 + "。"), encoding="utf-8")
    short.load_prompt(s)
    assert "偏满" in caplog.text


def test_audio_reference_needs_a_file(tmp_path):
    s = make_short(tmp_path)
    (tmp_path / "h3.txt").write_text(GOOD.replace("summary:", "<Audio 1> is the voice-timbre reference.\n\nsummary:"), encoding="utf-8")
    with pytest.raises(short.ShortError, match="Audio 1"):
        short.load_prompt(s)
    s.h3_audio = ["voice.wav"]
    with pytest.raises(short.ShortError, match="voice.wav"):
        short.load_prompt(s)
    (tmp_path / "voice.wav").write_bytes(b"x")
    assert short.load_prompt(s)


def test_audio_goes_into_graph(tmp_path):
    client = runninghub.RunningHubClient("k" * 32, cache_dir=tmp_path)
    client._graph = h3_graph()
    g = client.build_graph("p", ["a.jpg"], 5, "9:16", 1, audios=["v.wav"])
    assert [g[n]["inputs"]["audio"] for n in runninghub.AUDIO] == ["v.wav", "None", "None"]


# ---------------- 屏幕文字、换画面、标识 ----------------
def test_missing_screen_text_blocks_final(film, caplog):
    data = json.loads((film / "film.json").read_text(encoding="utf-8"))
    data["screen_text"] = [{"where": "第 2 段", "text": "余额 3.86 亿"}]
    (film / "film.json").write_text(json.dumps(data), encoding="utf-8")
    short.finish_parts(film, False)
    assert "余额 3.86 亿" in caplog.text                        # 粗版只提醒
    client = Upscaler()
    with pytest.raises(short.ShortError, match="余额 3.86 亿"):
        short.finish_parts(film, True, client)
    assert client.graphs == []
    data["finish"] = {"cards": [{"text": "余额\n3.86亿", "start": 0, "end": 1}]}
    (film / "film.json").write_text(json.dumps(data), encoding="utf-8")
    assert short.finish_parts(film, True, client).exists()


def test_patch_shorter_than_gap_is_rejected(tmp_path):
    s = make_short(tmp_path, patches={"a_1": [{"from": "b_1", "from_frame": 10, "at_frame": 5, "frames": 20}]})
    clip(s.take_path("a_1")), clip(s.take_path("b_1"), seconds=1, source="testsrc=s=64x112:r=24:d=1")
    with pytest.raises(short.ShortError, match="差 6 帧"):
        short.patch_take(s, "a_1")


def test_chaining_from_patched_tail_warns(tmp_path, caplog):
    for d in ("s1", "s2"):
        (tmp_path / d).mkdir()
    a = make_short(tmp_path / "s1", patches={"a_1": [{"from": "b_1", "from_frame": 0, "at_frame": 60, "frames": 5}]})
    b = make_short(tmp_path / "s2", continue_from={"dir": "../s1", "take": "a_1"}, h3_images=["prev_last"])
    for t in ("a_1", "b_1"):
        clip(a.take_path(t), "testsrc=s=64x112:r=24:d=3", 3)
    short.prepare_chain(b)
    assert "续拍" in caplog.text


def test_no_label_by_default(tmp_path):
    s = make_short(tmp_path, finish={"trim": 1})
    src = clip(tmp_path / "v.mp4", "color=black:s=720x1280:r=24:d=1", 1)
    out = short.compose(s, src, tmp_path / "o.mp4")
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray",
                          "-"], capture_output=True).stdout
    assert max(raw) < 40


# ---------------- 审计发现的漏洞 ----------------
def test_timeout_keeps_task_id(tmp_path, monkeypatch):
    """等太久不等于失败：任务号要留着续取，重跑不能再交一次"""
    real = runninghub.RunningHubClient("k" * 32, cache_dir=tmp_path)
    monkeypatch.setattr(real, "poll", lambda task: {"state": "running"})
    with pytest.raises(runninghub.RunningHubError, match="重跑"):
        real.wait("t1", interval=0, timeout=0.01)
    s = make_short(tmp_path, variants={"plain": []})

    class Slow(FakeClient):
        def wait(self, task, **k):
            return real.wait(task, interval=0, timeout=0.01)

    client = Slow()
    assert short.run_video(client, s) == ["plain_1"]
    assert short.run_video(client, s) == ["plain_1"]
    assert len(client.graphs) == 1 and s.load_state()["takes"]["plain_1"]["task_id"]


def test_same_take_used_twice_is_upscaled_once(film):
    (film / "film.json").write_text(json.dumps({"title": "片", "parts": [{"dir": "s1", "take": "s1_1"}] * 2}), encoding="utf-8")
    client = Upscaler()
    out = short.finish_parts(film, True, client)
    assert client.graphs == ["s1_1.mp4"]
    assert abs(short.frame_count(out) - 48) <= 1


def test_reverting_an_edit_reuses_old_upscale(film):
    client = Upscaler()
    edit(film / "s2", zoom={"s2_1": [{"frame": 0, "z": 1.5}]})
    short.finish_parts(film, True, client)
    first = (film / "s2/takes/s2_1_zm_hd.mp4").read_bytes()
    edit(film / "s2", zoom={"s2_1": [{"frame": 0, "z": 1.8}]})
    short.finish_parts(film, True, client)
    paid = len(client.graphs)
    edit(film / "s2", zoom={"s2_1": [{"frame": 0, "z": 1.5}]})
    short.finish_parts(film, True, client)
    assert len(client.graphs) == paid == 3
    assert (film / "s2/takes/s2_1_zm_hd.mp4").read_bytes() == first
    rec = short.Short(film / "s2").load_state()["upscale"]["s2_1_zm"]
    assert rec["points"] == 2 * Upscaler().wait("x")["points"]        # 花过的都要记着


def test_keep_hd_rejects_wrong_length(film):
    clip(film / "s1/takes/s1_1_hd.mp4", seconds=2)
    with pytest.raises(short.ShortError, match="帧数"):
        short.finish_parts(film, True, Upscaler(), keep_hd=True)


def test_card_outside_film_does_not_count(film):
    data = json.loads((film / "film.json").read_text(encoding="utf-8"))
    data.update(screen_text=[{"text": "余额"}], finish={"cards": [{"text": "余额", "start": 50, "end": 52}]})
    (film / "film.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(short.ShortError, match="余额"):
        short.finish_parts(film, True, Upscaler())


def test_single_take_keeps_slowed_tail(tmp_path):
    s = make_short(tmp_path, seconds=5)
    src = clip(tmp_path / "slow.mp4", "testsrc=s=72x128:r=24:d=8", 8)
    assert abs(short.frame_count(short.compose(s, src, tmp_path / "o.mp4")) - 192) <= 1


def test_missing_reference_is_reported(tmp_path, caplog):
    s = make_short(tmp_path, continue_from={"dir": "x", "take": "y"})
    assert short.report_replay(s, "a_1") is None
    assert "没查" in caplog.text


# ---------------- 台词核对 ----------------
def test_speech_check_reports_missing_words(tmp_path, monkeypatch, caplog):
    s = make_short(tmp_path)
    clip(s.take_path("a_1"))
    s.take_path("a_1").with_suffix(".h3.txt").write_text(say("钥匙你忘拿了。"), encoding="utf-8")
    monkeypatch.setattr(short.subtitles, "transcribe", lambda c, **k: [(ch, i * .2, i * .2 + .2) for i, ch in enumerate("钥匙忘了")])
    assert short.check_speech(s, "a_1") == "钥匙忘了"
    assert "钥匙忘了" in caplog.text and "钥匙你忘拿了" in caplog.text
    caplog.clear()
    monkeypatch.setattr(short.subtitles, "transcribe", lambda c, **k: [(ch, i * .2, i * .2 + .2) for i, ch in enumerate("钥匙你忘拿了")])
    short.check_speech(s, "a_1")
    assert "对不上" not in caplog.text


def test_speech_check_survives_missing_model(tmp_path, monkeypatch, caplog):
    s = make_short(tmp_path)
    clip(s.take_path("a_1"))
    s.take_path("a_1").with_suffix(".h3.txt").write_text(say("走吧。"), encoding="utf-8")
    def boom(*a, **k):
        raise OSError("没有模型")
    monkeypatch.setattr(short.subtitles, "transcribe", boom)
    assert short.check_speech(s, "a_1") is None
    assert "没核对台词" in caplog.text


# ---------------- 自动字幕 ----------------
def test_subtitles_follow_the_edited_film(film, monkeypatch):
    """字幕按剪好的整片对时间，文字用剧本原文"""
    for d, line in (("s1", "钥匙你忘拿了。"), ("s2", "我没忘。")):
        (film / d / "takes" / f"{d}_1.h3.txt").write_text(say(line), encoding="utf-8")
    seen, heard = {}, {"s1_1": "钥匙你忘拿了", "s2_1": "我没忘"}
    monkeypatch.setattr(short.subtitles, "transcribe", lambda c, **k: [
        (ch, .2 + i * .1, .3 + i * .1) for i, ch in enumerate(heard[c.stem])])
    monkeypatch.setattr(short, "compose", lambda s, src, out: seen.update(cards=s.finish["cards"]) or out)
    data = json.loads((film / "film.json").read_text(encoding="utf-8"))
    data["finish"] = {"subtitles": True, "cards": [{"text": "三天前", "start": 0, "end": 1}]}
    (film / "film.json").write_text(json.dumps(data), encoding="utf-8")
    short.finish_parts(film, False)
    texts = [c["text"] for c in seen["cards"]]
    assert texts == ["三天前", "钥匙你忘拿了", "我没忘"]
    assert seen["cards"][2]["start"] == pytest.approx(1.2) and seen["cards"][2]["end"] <= 2.0   # 第 1 段 1 秒，加段内 0.2 秒
    monkeypatch.setattr(short.subtitles, "transcribe", lambda c, **k: [])
    short.finish_parts(film, False)
    assert [c["text"] for c in seen["cards"]] == ["三天前"]          # 认不出就不摆，不乱放
    client = Upscaler()
    with pytest.raises(short.ShortError, match="没认准"):
        short.finish_parts(film, True, client)
    assert client.graphs == []                                     # 正式版在花钱之前拦下


def test_subtitle_is_split_at_pauses():
    assert short.split_phrases("着火了？那，让它再烧会儿。") == ["着火了？", "那，让它再烧会儿。"]
    assert short.split_phrases("十分钟后打给我，就说我家着火了。") == ["十分钟后打给我，", "就说我家着火了。"]
    assert short.split_phrases("好。") == ["好。"]
    assert short.split_phrases("我不走了，真的。") == ["我不走了，真的。"]


def test_long_subtitle_wraps():
    assert short.wrap_subtitle("你今天要是再不把钥匙还给我我就换锁") .count("\n") == 1
    assert "\n" not in short.wrap_subtitle("钥匙你忘拿了")


# ---------------- 补音效、字号 ----------------
def loudness(path, at, seconds):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-t", str(seconds), "-i", str(path), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return float(short.np.abs(short.np.frombuffer(raw, short.np.int16).astype(float)).mean())


def test_extra_sound_lands_at_its_time(tmp_path):
    quiet = tmp_path / "q.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=72x128:r=24:d=4", "-f", "lavfi", "-i",
                    "sine=f=300:d=4,volume=0.02", "-pix_fmt", "yuv420p", "-shortest", str(quiet)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=900:d=1", str(tmp_path / "buzz.wav")], check=True)
    s = make_short(tmp_path, finish={"sfx": [{"file": "buzz.wav", "at": 2, "gain": 1}]})
    out = short.compose(s, quiet, tmp_path / "o.mp4")
    assert loudness(out, 2.2, 0.6) > 4 * loudness(out, 0.5, 1)
    assert abs(short.frame_count(out) - 96) <= 1


def test_card_size_can_be_set(tmp_path):
    def height(**extra):
        short.render_card({"text": "十分钟后", "start": 0, "end": 1, **extra}, tmp_path / "c.png")
        box = Image.open(tmp_path / "c.png").getbbox()
        return box[3] - box[1]
    assert height(size=92) > 1.6 * height()
