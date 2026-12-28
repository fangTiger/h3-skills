# -*- coding: utf-8 -*-
"""用 faster-whisper 把每句配音转回文字，与朗读稿对比，找出读错/漏读/怪音的句子

可选步骤，先 pip install faster-whisper。模型默认 medium，WPE_ASR_MODEL 可换
"""
import difflib, json, os, re
from faster_whisper import WhisperModel
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
man = json.load(open(os.path.join(HERE, 'out/audio/manifest.json'), encoding='utf-8'))
m = WhisperModel(os.environ.get('WPE_ASR_MODEL', 'medium'), device='cpu', compute_type='int8')
norm = lambda s: re.sub(r'[\s，。：；？！、“”《》,.!?:;"\-]', '', s).lower()
rows = []
for k in sorted(man):
    if man[k].get('clip'): continue  # 原片片段不核对
    segs, _ = m.transcribe(os.path.join(HERE, f'out/audio/{k}.wav'), language='zh', initial_prompt='以下是普通话的句子。')
    got = ''.join(s.text for s in segs)
    r = difflib.SequenceMatcher(None, norm(man[k]['say']), norm(got)).ratio()
    rows.append((r, k, man[k]['say'], got))
    print(f'{k} {r:.2f} | {got}', flush=True)
json.dump(rows, open(os.path.join(HERE, 'out/asr.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('最低相似度：')
for r, k, a, b in sorted(rows)[:10]: print(f'{k} {r:.2f}\n  稿：{a}\n  听：{b}')
