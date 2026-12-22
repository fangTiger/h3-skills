"""字幕对齐与质检测试"""
from h3shorts import subtitles


def chars_of(text, start, step=0.25):
    return [(c, start + i * step, start + (i + 1) * step) for i, c in enumerate(subtitles.normalize(text))]


def test_align_exact():
    lines = ["看什么，没见过手抖？", "烫，我来。"]
    heard = chars_of("看什么没见过手抖", 1.0) + chars_of("烫我来", 4.0)
    t = subtitles.align(lines, heard, 10)
    assert (t[0].start, t[1].start) == (1.0, 4.0)
    assert t[0].match == 1.0 and not t[0].flag


def test_align_tolerates_recognition_errors():
    """识别错了个别字，时间仍能对上，文字以剧本为准"""
    lines = ["是电磁炉，坏了。"]
    heard = chars_of("是电瓷炉坏了", 2.0)
    t = subtitles.align(lines, heard, 6)
    assert t[0].text == "是电磁炉，坏了。" and t[0].start == 2.0 and t[0].match >= 0.8


def test_missing_line_flagged_and_interpolated():
    lines = ["你认识我？", "羿……", "不认识。"]
    heard = chars_of("你认识我", 1.0) + chars_of("不认识", 5.0)
    t = subtitles.align(lines, heard, 8)
    assert t[1].flag == "未识别到，可能漏读"
    assert t[0].end < t[1].start < t[1].end < t[2].start
    assert t[1].end - t[1].start <= 1.2   # 未识别的短台词不铺满整个空档


def test_assign_by_voice_proportional():
    lines = ["一二三四", "五六"]
    t = subtitles.assign_by_voice(lines, [(1.0, 2.0), (3.0, 3.5)], 5)
    assert t[0].start == 1.0 and t[1].end == 3.5
    assert t[0].end == 2.0  # 4 字占 1.5 秒说话时间中的 1 秒，正好用完第一段发声区间


def test_align_ignores_hallucinated_copy_far_away():
    from h3shorts.subtitles import align
    fake = [(c, 0.1 * k, 0.1 * k + 0.1) for k, c in enumerate("送外卖的")]          # 片头幻听
    real = [(c, 4.5 + 0.2 * k, 4.7 + 0.2 * k) for k, c in enumerate("送外卖的走后门")]
    t = align(["送外卖的，走后门。"], fake + real, 12)[0]
    assert t.start == 4.5 and abs(t.end - 5.9) < 1e-6


def test_align_extends_start_when_first_chars_misheard():
    from h3shorts.subtitles import align
    heard = [(c, 7.0 + 0.2 * k, 7.2 + 0.2 * k) for k, c in enumerate("是就是先说好")]
    t = align(["试就试。先说好。"], heard, 12)[0]
    assert t.start == 6.9     # 首字“试”被听成“是”没对上，从“就”(7.2) 往前补 0.3 秒
