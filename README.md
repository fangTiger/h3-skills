# h3-skills

用 Claude Code 和 MiniMax H3 拍短片的两个 skill、两个二维画风 skill，加一个命令行工具。另有一个做横屏讲解视频的 skill，不用 H3。你当制片人，Claude 当总编：它写提示词、查错、出片、审片、剪辑，你只在三个地方拍板。

这里的规矩大多是返工换来的，每条都标了是我们拍过的、别人测过的，还是只是推断。

成片样例：[《救场电话》26 秒](examples/blind-date/final.mp4)，三段各拍一次，出片加放大共 173 积分，约 1.7 元（不含出图和 Claude 订阅）。

## 里面有什么

| 位置 | 作用 |
|---|---|
| [`.claude/skills/h3-video`](.claude/skills/h3-video/SKILL.md) | 从立项到交付的 6 步流程、审片清单、补救顺序、预算怎么报、科普旁白片的做法 |
| [`.claude/skills/h3-prompt`](.claude/skills/h3-prompt/SKILL.md) | 六段式提示词，分对白情绪、切镜续拍、打斗、类型画风四份参考 |
| [`.claude/skills/style-nongcai`](.claude/skills/style-nongcai/SKILL.md) | 画风：浓彩怪谈，只验证过静态图 |
| [`.claude/skills/style-huilan`](.claude/skills/style-huilan/SKILL.md) | 画风：灰蓝排线，只验证过静态图 |
| [`.claude/skills/warm-paper-explainer`](.claude/skills/warm-paper-explainer/SKILL.md) | 横屏讲解视频：画面用代码画，不用视频模型 |
| [`h3shorts/`](h3shorts/) | 命令行工具 |
| [`examples/blind-date`](examples/blind-date/) | 完整案例《救场电话》：故事卡、参考图、提示词、剪辑表、真实账单 |
| [`examples/fight-prompts`](examples/fight-prompts/) | 打斗片《解带为城》里最好的三段提示词 |
| [`examples/changbanpo`](examples/changbanpo/) | 古装战场片《长坂坡》的四段提示词：[黄沙过渡](examples/changbanpo/s1c/h3.txt)、[四面围攻](examples/changbanpo/s2four/h3.txt)、[挑落骑兵](examples/changbanpo/s3hit/h3.txt)、[跃过盾墙](examples/changbanpo/s5b/h3.txt) |
| [`docs/小样对比.md`](docs/小样对比.md) | 同图同种子的五条对比 |

只想要写法，不想装工具，看 `h3-video` 和 `h3-prompt` 就够了，换别的出片方式也能用。

## 两个画风

| 浓彩怪谈 `style-nongcai` | 灰蓝排线 `style-huilan` |
|---|---|
| <img src=".claude/skills/style-nongcai/examples/t1_clerk.jpg" width="300" alt="头顶算盘的青脸账房先生，坐在旧账本堆里"> | <img src=".claude/skills/style-huilan/examples/a2_crowd.jpg" width="300" alt="雨天黑伞人海里，抱着明黄小书包的父亲"> |

对 Claude 说“用 style-nongcai 画风画……”就行。出图用 Codex CLI，走 ChatGPT 订阅额度。**还没拍过视频，动起来会不会闪不知道**，拍了欢迎告诉我们。

## 用代码做讲解视频

<img src=".claude/skills/warm-paper-explainer/examples/frames.jpg" width="620" alt="暖纸讲解风的四个画面：米白底、白色卡片和一只像素场记板">

`warm-paper-explainer` 做教程、工作流演示这类**横屏**视频：写好口播稿，画面跟着旁白一样样出现，浏览器逐帧截图拼成片，最高 4K60。不花积分，自带一条示例，照着 [SKILL.md](.claude/skills/warm-paper-explainer/SKILL.md) 装好就能出片。没有竖版。

## 安装

需要：[Claude Code](https://claude.com/claude-code)、Python 3.11 以上、ffmpeg、[RunningHub](https://www.runninghub.cn) 账号和 API Key。出图默认用 Codex CLI，也可以自己出图放进 `images/`。

```bash
git clone https://github.com/fangTiger/h3-skills.git
cd h3-skills
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # 填 RUNNINGHUB_API_KEY
python -m pytest -q       # 离线测试，不花钱
```

在这个目录里打开 Claude Code，说“拍一条 30 秒的古装打戏”或“拍一条 20 秒的双人轻喜剧”，它就会按 `h3-video` 走。想在别的项目里用，把 `.claude/skills/` 下需要的目录复制过去；画风 skill 建议复制到 `~/.claude/skills/`，所有项目都能用。

**API 只认付费积分。** RunningHub 的免费积分不能用于 API，提交时会报 821。

## 装打斗插件（拍打戏才需要）

1. 从 [RunningHub](https://www.runninghub.cn/model/public/2088138544614297601) 取得插件文件，放到 `~/.h3shorts/loras/bunny-combat.safetensors`。
2. 在同一目录建 `loras.json`：

```json
{
  "bunny-combat": {
    "file": "bunny-combat.safetensors",
    "weight": 0.6,
    "trigger": "prfight1",
    "trigger_final": "prfin1",
    "author": "四只兔子",
    "credit": "发布时署名：LoRA by 四只兔子"
  }
}
```

3. 在那一段的 `short.json` 里写 `"variants": {"fight": [{"lora": "bunny-combat", "weight": 0.7}]}`。第一次用会自动上传到你的 RunningHub。

触发词由工具自动加，所以 `examples/` 里的打斗提示词没有写。拿去别处用，要自己在 `detailed_description` 开头加上 `prfight1`。

## 跑一遍案例

```bash
python -m h3shorts check  examples/blind-date/s1              # 查提示词、报预算，不花积分
python -m h3shorts video  examples/blind-date/s1              # 出片，花积分
python -m h3shorts review examples/blind-date/s1              # 重出审片图
python -m h3shorts finish examples/blind-date --no-upscale    # 三段都拍完后剪粗版，不花积分
python -m h3shorts finish examples/blind-date                 # 放大出正式版，花积分
```

参考图已经在 `images/` 里，可以直接出片。种子是随机的，拍出来不会和我们的一模一样，所以 `film.json` 里字卡、音效的时间，和 `s1/short.json` 里剪掉的开头（`retime`），要按你拍到的重新对。

## 工具替你查什么

- **花钱前**：六段格式、图号对不对、台词几秒说不说得完、音色参考有没有真的给文件。
- **拍完后**：带帧号的审片图；续拍开头有没有重演上一段；实际念的和台词逐字对。
- **放大前**：剧情要靠它看懂的字有没有加上。剪辑没改过的段不会重复放大。
- **中断后**：重跑同一条命令，接着取原来的任务，不会再扣一次。

所有字段的写法在 [`h3shorts/short.py`](h3shorts/short.py) 开头。

## 已知的限制

- 台词核对和自动字幕只支持苹果芯片（mlx-whisper），首次使用会下载约 1.6 GB 模型。其他机器能出片，字幕要自己写进 `cards`。
- 只在 macOS 上实际用过。Linux 和 Windows 的字体路径写了，没测。
- 只支持 9:16 成片。
- 各类型的经验深浅不一：一对一打斗、一个人打一群、双人对白、科普旁白拍过，悬疑、仙侠那几行还只是整理来的说法，skill 里都标了。

## 用到的别人的东西

- 出片工作流「加速版-MiniMax H3｜多参图像音频极速生视频」：RunningHub 用户 user_3ww6n2yr，[2113525277564424193](https://www.runninghub.cn/post/2113525277564424193)。
- 放大工作流「视频高清放大+补帧：SeedVR2」：RunningHub 用户 C-KIRIN，[1989896719183867905](https://www.runninghub.cn/post/1989896719183867905)。
- 六段式结构来自 [MiniMax 官方提示词指南](https://github.com/MiniMax-AI/MiniMax-H3)；通过 API 调工作流的做法参考了 [garycaogan/h3-ref-video](https://github.com/garycaogan/h3-ref-video)（MIT）。
- 打斗插件 bunny-combat：四只兔子，[RunningHub](https://www.runninghub.cn/model/public/2088138544614297601)。
- 反应镜头、锁定卡、道具写实际尺寸这几条，受 [Miller 的长文](https://x.com/TuyetloanP81840/status/2119326884505043274) 启发，写法是我们自己的。
- 两个画风分别受 B 站《今天有神仙来视察》和动画短片《天通苑》启发，只学画法；样图里的角色和场景都是我们自己的，与原作者无关。
- 暖纸讲解风的画法受 X 上 `ApriloneHS` 的一条讲解短片启发，吉祥物、图形和文案都是自己的，与原作者无关。

工作流和插件的文件都不在本仓库里，权利归原作者。工作流由工具按编号去取，插件要自己下载，装法见上面“装打斗插件”。

## 一起改

拍出了反例最有用。开 issue 时请带上：提示词、第几秒出了什么问题、拍了几条。改 skill 请标明依据是实拍、别人的测试还是推断。

代码和文档用 [MIT](LICENSE)。案例里的人物都是 AI 生成的原创形象。
