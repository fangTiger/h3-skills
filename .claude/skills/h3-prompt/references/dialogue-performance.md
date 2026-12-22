# 对白、画外音、情绪

实拍依据只有一部：都市写实对白，18 句，12 秒一段最多 31 字，都在稳妥字数以内，识别核对 17 句全对、1 句 73%；**口型没有留检查记录，音色没有锁定**。双人过肩正反打在《救场电话》里拍过 1 段，两人都没有串嘴【实拍】。画外音还没拍过。

## 先算字数
稳妥字数 =（秒数 − 3）× 4.1；上限 = 秒数 × 4.1。语速 4.1 字/秒【外测，20 次】；减 3 秒是留给开口延迟【说法】。

| 段长 | 稳妥 | 上限 | 句数 |
|---|---|---|---|
| 5 秒 | 8 字 | 20 字 | 1 |
| 10 秒 | 28 字 | 41 字 | 2–3 |
| 15 秒 | 49 字 | 61 字 | 3–4，最好拆段 |

5 秒小样里先做动作再说话，七个字也拖到 3.4–3.9 秒才开口，说完离片尾不到 1 秒。【实拍，2 条】5 秒段只放一个动作，或台词写在动作前面。首帧直接画成正在说话的姿势，开口就早。【实拍】

写多了会漏字，任务照样扣费，所以 `check` 超上限会拦、超稳妥值会提醒。

## 台词格式
`<Subject 1> (S1), a man in his thirties with a low, slightly hoarse, unhurried voice, says, <d>[Chinese] 今晚别走了，行吗？</d> His lips close and he swallows.`

- S1、S2 按开口先后编号；不出声的人不编号。
- 声音描述写进锁定卡，每段逐字照抄。
- `<d>` 里只放台词，标点只用逗号、句号、问号、感叹号；数字写汉字；不加引号，引号可能被烧成字幕【说法】。
- 台词绑在一个看得见的动作上；说完写闭嘴和一个收口小动作。
- 写视线：`eyes on <Subject 2>`；对方不在画面里就写 `eyes on a point just beside the lens`。不写容易直视镜头。【外测】
- 有台词的镜头固定机位。【说法】

## 不串嘴
口型会落到画面里最显眼的那张正脸上。【外测】优先级：
1. 单人镜，或过肩（另一人背对镜头）
2. 双人侧面中景
3. 两张正脸同框：只在非用不可时，写全说话人的声音和位置，另一人写 `is not speaking; her lips remain completely closed`

## 双人戏怎么排
双人镜交代位置 → 过肩 → 单人近景 → 听的人的反应。10 秒 3 镜左右。【说法】

**长台词**：别一直对着说话的人。另拍不说话的反应镜头（每人一条 5 秒，兼作新角色试镜），剪辑时声音不断、画面切过去。【说法】

## 画外音和内心独白
- 写成 `says in an off-screen voiceover`，否则人物会张嘴念出来。
- 本人正脸近景时不可靠，12 次只有 4 次嘴闭着。【外测】用背影、手、物件；需要正脸就后期配音。

## 音色
- 默认只用文字写声音，每段照抄同一句。
- `<Audio 1>` 音色参考能跑中文，没有乱码，台词全对【实拍，1 条】；但测不出明显更像参考，**别指望它锁住声音**。三处都要写【官方】：
  - subject_definitions：`<Audio 1> is the voice-timbre reference for <Subject 1> (S1).`
  - retention_analysis：`<Audio 1>: reference - the timbre, pitch and pace are followed.`（这里不带 (S1)）
  - 台词句：`speaking in the voice of <Audio 1>, says, <d>…</d>`
- 旁白用后期配音。

## 情绪
默认写法：**触发 → 一个准确的情绪词 → 两处看得见的反应**。【外测，盲评最好】
忍、压、装没事的戏，再加“收回”：`then he looks away and picks the cup up as if nothing happened`。【实拍，同种子对比 1 组：加了收回，动作有了结尾，更像一段戏】

| 情绪 | 示例 |
|---|---|
| 哭 | `Heartbroken, her eyes redden and one tear leaves a thin wet track; her breath catches once.` |
| 忍 | `Holding it back, he swallows and his fingers tighten on the strap, then loosen.` |
| 尴尬 | `Embarrassed, he opens his mouth, closes it, and straightens a cup that is already straight.` |
| 心动 | `Smitten, she stops stirring; her eyes stay on him a beat too long.` |
| 怒 | `Furious, his jaw locks; he sets the glass down hard.` |
| 惊 | `Stunned, her fan stops mid-swing and she takes one step back.` |

- 只写情绪词会演过头，从头到尾写肌肉动作又太平。【外测】
- 停顿写成眨眼、低头、呼气，不写“停两秒”。【外测】
- 情绪最好落在手里的道具上。
- 中近景只靠文字，反应偏轻。【实拍，2 条】要看得清就换近景。
- 重头哭戏垫一张表情到位的首帧，比只写文字稳得多。【外测】

## 症状与改法

| 症状 | 多半是 | 只改这一处 |
|---|---|---|
| 漏字、赶词 | 字数超了 | 删台词或拆段 |
| 不说话的人张嘴 | 两张正脸同框 | 改过肩或单人镜 |
| 说完嘴还张着 | 没写收口 | 补 `His lips close` 加小动作 |
| 演过头 | 反应写太多，没有收回 | 留一两处，最后收回 |
| 面瘫 | 没写触发，景别太远 | 写清被什么触动，换近景 |
| 烧字幕、垫音乐 | 写了否定句或引号 | 删掉，配乐写 N/A |
| 声音前后不像一个人 | 声音描述换了说法 | 照抄锁定卡 |
