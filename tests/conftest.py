"""测试公用设置：不联网、不加载识别模型"""
import pytest


@pytest.fixture(autouse=True)
def no_speech_model(monkeypatch):
    """语音识别要加载大模型，首次还会联网下载；测试里一律拦住，需要结果的测试自己替换"""
    from h3shorts import subtitles

    def blocked(*args, **kwargs):
        raise RuntimeError("测试里不加载识别模型")
    monkeypatch.setattr(subtitles, "transcribe", blocked)
