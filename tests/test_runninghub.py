"""RunningHub H3 后端的离线测试：网络调用全部 mock，不扣费"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from h3shorts import h3prompt, runninghub

GOOD = """subject_definitions:
<Subject 1> is the young man in <Picture 2>.
<Picture 1> is the first frame of [Shot 1].

summary:
[keyframe completion] A man waits.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - face retained.

detailed_description:
The target video is a photorealistic vertical 9:16 drama.
[Shot 1] The shot begins from <Picture 1>. <Subject 1> (S1) says, <d>[Chinese] 走吧。</d>

overall_soundscape:
Rain on the roof.

non_diegetic_music:
N/A
"""


def fake_graph() -> dict:
    g = {n: {"class_type": t, "inputs": {}} for n, t in runninghub.NODE_TYPES.items()}
    g["999"] = {"class_type": "Other", "inputs": {}}
    return g


def make_client(tmp_path, responses):
    """runner 按顺序返回 responses 里的 stdout，记录调用"""
    calls = []

    def runner(cmd, **kw):
        calls.append((cmd, kw))
        out = responses.pop(0) if responses else "{}"
        return SimpleNamespace(stdout=out if isinstance(out, str) else json.dumps(out), stderr="", returncode=0)

    (tmp_path / f"rh-workflow-{runninghub.H3_WORKFLOW_ID}.json").write_text(json.dumps(fake_graph()))
    return runninghub.RunningHubClient("k" * 32, runner=runner, cache_dir=tmp_path), calls


# ---------------- 提示词 ----------------
def test_good_prompt_passes():
    assert h3prompt.problems(GOOD, 2) == []


def test_negative_about_subtitles_is_flagged():
    bad = GOOD.replace("Rain on the roof.", "Rain on the roof, with no subtitles on screen.")
    assert any("否定句" in p for p in h3prompt.problems(bad, 2))


def test_picture_index_beyond_images_is_flagged():
    assert any("Picture 2" in p for p in h3prompt.problems(GOOD, 1))


def test_music_must_be_na():
    bad = GOOD.replace("non_diegetic_music:\nN/A", "non_diegetic_music:\nSoft piano.")
    assert any("N/A" in p for p in h3prompt.problems(bad, 2))


def test_missing_section_is_flagged():
    assert h3prompt.problems(GOOD.replace("summary:", "overview:"), 2)


def test_build_graph_fills_nodes(tmp_path):
    client, _ = make_client(tmp_path, [])
    g = client.build_graph("P", ["a.jpg", "b.jpg"], 12, "9:16", 7)
    assert g["250"]["inputs"]["prompt"] == "P"
    assert g["205"]["inputs"]["select"] == 8          # 12 秒 → 第 8 档
    assert (g["230"]["inputs"]["width"], g["230"]["inputs"]["height"]) == (544, 960)
    assert g["231"]["inputs"]["image"] == "a.jpg" and g["233"]["inputs"]["image"] == "None"
    assert g["247"]["inputs"]["audio"] == "None"


def test_changed_workflow_is_refused(tmp_path):
    client, _ = make_client(tmp_path, [])
    g = fake_graph()
    g["250"]["class_type"] = "Something"
    (tmp_path / f"rh-workflow-{runninghub.H3_WORKFLOW_ID}.json").write_text(json.dumps(g))
    with pytest.raises(runninghub.RunningHubError, match="250"):
        client.workflow_graph()


def test_submit_queue_full(tmp_path):
    client, _ = make_client(tmp_path, [{"code": 421, "msg": "TASK_QUEUE_MAXED"}])
    with pytest.raises(runninghub.QueueFull):
        client.submit({})


def test_poll_states(tmp_path):
    client, _ = make_client(tmp_path, [
        {"code": 804}, {"code": 805, "data": {"failedReason": {"node_name": "VAE", "exception_type": "OOM"}}},
        {"code": 0, "data": [{"fileType": "mp4", "fileUrl": "u", "settleMode": "POINT", "chargedPoint": "52", "taskCostTime": "260"}]}])
    assert client.poll("t")["state"] == "running"
    assert "OOM" in client.poll("t")["error"]
    done = client.poll("t")
    assert done["state"] == "done" and done["points"] == 52 and done["run_seconds"] == 260


def test_key_never_in_errors(tmp_path):
    client, _ = make_client(tmp_path, [{"code": 1, "msg": "bad " + "k" * 32}])
    with pytest.raises(runninghub.RunningHubError) as e:
        client.submit({})
    assert "k" * 32 not in str(e.value)


# ---------------- 视频阶段 ----------------
def test_seedvr_graph_reads_video_directly(tmp_path):
    client, _ = make_client(tmp_path, [])
    g = {"16": {"class_type": "VHS_LoadVideo", "inputs": {}}, "65": {"class_type": "SeedVR2", "inputs": {"images": ["69", 0]}},
         "71": {"class_type": "Int", "inputs": {}}, "68": {}, "69": {}}
    (tmp_path / f"rh-workflow-{runninghub.SEEDVR_WORKFLOW_ID}.json").write_text(json.dumps(g))
    out = client.build_seedvr_graph("v.mp4", 720)
    assert out["16"]["inputs"]["video"] == "v.mp4" and out["65"]["inputs"]["images"] == ["16", 0]
    assert out["71"]["inputs"]["value"] == 720 and "68" not in out and "69" not in out


def test_tts_graph_sets_voice_text_and_emotion(tmp_path):
    client, _ = make_client(tmp_path, [])
    g = {"12": {"class_type": "IndexTTS2Run", "inputs": {}}, "13": {"class_type": "LoadAudio", "inputs": {}},
         "14": {"class_type": "PrimitiveStringMultiline", "inputs": {}}, "15": {"class_type": "LoadAudio", "inputs": {}},
         "37": {"class_type": "AudioCrop", "inputs": {}}, "38": {"class_type": "AudioCrop", "inputs": {}},
         "17": {"class_type": "SaveAudio", "inputs": {}}}
    (tmp_path / f"rh-workflow-{runninghub.TTS_WORKFLOW_ID}.json").write_text(json.dumps(g))
    out = client.build_tts_graph("v.wav", 2.3, "撞我的人", "咬着牙")
    assert out["13"]["inputs"]["audio"] == out["15"]["inputs"]["audio"] == "v.wav"
    assert out["14"]["inputs"]["value"] == "撞我的人" and out["12"]["inputs"]["use_emo_text"] is True
    assert out["37"]["inputs"]["end_time"] == "0:03" and "17" not in out
