---
name: h3-prompt
description: Use when 要写、改或审 MiniMax H3 的视频提示词（h3.txt、六段式），或者 H3 出片后出现漏字、串嘴、道具消失、打空气、开头重演上一段、表情太平或太过、画风跑偏等需要改提示词的问题。打斗、对白、情绪、悬疑、喜剧、氛围片都适用。
---

# H3 提示词

一段提示词只管 5–15 秒。整条片子怎么推进，用 `h3-video`。

**核心：H3 只会拍你写出来的、看得见的东西。** 没交代的道具会消失，没写接触点的拳容易打空，写了“不要什么”反而容易招来什么。

证据标记：【实拍】我们拍过；【外测】别人有对照；【说法】只有文字主张；【推断】没验证。标【说法】【推断】的可以用，不能当成定论告诉用户。

## 先选参考文件

| 这一段是 | 读 |
|---|---|
| 有人说话，或情绪是重点 | `references/dialogue-performance.md` |
| 接上一段、段内切镜、有要连续的道具或要看清的字 | `references/multishot-continuity.md` |
| 打斗、追逐、肢体冲突 | `references/action.md` |
| 新片定画风、换类型、挑插件 | `references/genre-style.md` |

文戏不要读 `action.md`，会被写得又快又猛。

## 六段式骨架

段名、顺序固定，全英文，只有 `<d>` 里的台词用中文。

```text
subject_definitions:
<Subject 1> is [NAME], whose look comes from <Picture 2> and whose face comes from <Picture 3>: [age, build, hair, outfit].
<Subject 2> is the set in <Picture 4>: [place, fixed objects, light].
<Subject 3> is [KEY PROP]: [material, real size], lying on the table by the right hand of <Subject 1>.
<Picture 1> is the first frame of [Shot 1].

summary:
[keyframe completion + reference generation] One sentence: who does what, and what changes.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - face, hair, outfit are retained.
<Subject 2> (appears in [Shot 1]): fully_preserved - layout and light are retained.
<Subject 3> (appears in [Shot 1]): fully_preserved - it stays whole and visible.
<Picture 1> ([Shot 1] first frame): fully_preserved - the video begins from this frame.

detailed_description:
[Style sentence incl. vertical 9:16.] [One camera sentence.]
[Shot 1] The shot begins from <Picture 1>. [Who is where, what is in which hand.] [Action → contact → reaction.]

overall_soundscape:
[Only sounds with a visible cause, in order.]

non_diegetic_music:
N/A
```

- `<Picture N>` 的编号就是 `h3_images` 的顺序；续拍用 `<Video 1>`，音色参考用 `<Audio 1>`（要在 `h3_audio` 里给文件，句式见对白参考）。
- 任务类型按实际写：有首尾帧写 `keyframe completion`，有定妆图写 `reference generation`，续拍写 `video continuation`，音色参考写 `audio reference`。
- 插件触发词由程序加，**不要手写**。

## 通用规则

1. **一段只讲一件事**，先想清“观众看完这段知道了什么”。【说法】
2. **首镜交代位置**：人在哪、关键道具在谁哪只手、完好还是断了。站位绑门、窗、桌，不写画面左右。【说法】
3. **动作写到接触点**：`her fingertip touches the cup rim and stops`，不写“停在二十厘米外”。【外测】
4. **不点名不想要的东西**：不写 no music、no subtitles、皮肤不要油光。写想看到的状态，配乐写 `N/A`。【外测有冲突：同一工作流上有人遇到，另一条路径没复现，按稳妥的来】
5. **机位必须写**，固定机位写 `Fixed camera.`；一段一个主运镜，写起点、路径、停点。【外测】
6. **描述逐字复用**：人物、光线、声音、道具尺寸从锁定卡抄，段段一字不差。【说法】
7. **字数不是目标**：我们最好的一段只有 265 个词，因果清楚比写长重要。【实拍】

## 提交前自查

- [ ] `check` 通过（六段、否定句、图号、台词字数、音色文件由程序查）
- [ ] 每个道具都写了在谁手里、是否完好
- [ ] 每个动作都有接触点和对方的反应
- [ ] 续拍段第一句是**新动作**，不是描述首帧
- [ ] 结尾写了停在什么状态，和尾帧图一致
- [ ] 没有写画面做不到的抽象词（高级感、电影感、很难过）

## 改稿原则

原样重抽没有意义。先定位是哪一句，**一次只改一处**，在 `card.md` 记下改了什么、结果如何。参考文件末尾有“症状、原因、改法”表。
