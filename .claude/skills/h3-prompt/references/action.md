# 打斗、追逐、肢体冲突

依据主要是真人版《解带为城》（`examples/fight-prompts/`）。

## 写法
1. **因果链，不是招式表**。每招写：谁先动 → 用什么打 → 打在哪 → 对方身体怎么反应 → 余势怎么触发下一招。【实拍】
2. **10 秒 4–5 招**。写 6 招时有一招没拍清；写 5 招又拉远景时打成了空气。【实拍】
3. 任意两招对调后仍说得通，说明没有因果，重写。
4. **每一下都写接触**：`Every blow lands with visible body contact, and the man who is hit reacts.`【实拍】
5. **近**：两个人撑满大半个画面高度。只写 kept close 不够，**尾帧图是远景就会拍成远景**，要连尾帧图一起改。【实拍】
6. 主线道具第一次出现给特写，说清怎么连、连着谁，并写 `visible in every frame`。【实拍】
7. 上一招结束的姿势，就是下一招开始的姿势。【外测】
8. 两样东西相撞，写清谁先到、谁碎、谁完好，否则模型随意安排。【实拍】
9. 开场就在动作里，两个人同时动；写“停顿”“静止”真的会停一两秒。【实拍】
10. 每 3 秒左右换一种手段，招式取自人物的来历，不然快也单调。【实拍】
11. 速度交给剪辑：素材正常写，别写慢动作，也别在结尾写“镜头放慢停住”，会加重段尾僵住。【实拍 + 推断】

第 4–6 条是同一次重拍里一起改的，当作一组用，不要归功于某一句。

## 好坏对照

| 差 | 好 |
|---|---|
| `They exchange a flurry of punches.` | `One: <Subject 1> drives his wooden fist into the ribs of <Subject 2>; the blow folds him sideways and his back foot skids through the dust.` |
| `The belt links them.` | `The white belt runs from the knot on his right forearm to the waist of <Subject 2>, taut, visible in every frame.` |
| `They fight across the yard, wide shot.` | `The camera tracks beside them, close enough that both bodies fill most of the frame height.` |

完整范例：`examples/fight-prompts/s4/h3.txt`（最好的一段）、`s1b/h3.txt`（道具连续）、`s6b/h3.txt`（拳拳打实）。

## 插件
- `bunny-combat` 权重 0.6–0.7，单独挂。普通段程序只加 `prfight1`；终结、击倒段在 `short.json` 写 `"finale": true` 才加 `prfin1`。【说法，来自插件说明】
- 发布要署名：LoRA by 四只兔子。

## 推搡、掌掴（非打斗片里的）
- 掌掴用一镜写全“接近、接触、施力、结果”。【外测，3 次】
- 推人拆两镜：到接触为止，接触之后；两镜之间容易漂衣服和背景。【外测，3 次】

## 症状与改法

| 症状 | 多半是 | 只改这一处 |
|---|---|---|
| 对空气打 | 招太多、镜头太远、没写接触 | 减到 3 招并写接触点；尾帧图换近景 |
| 主线道具消失 | 没交代连接和持续可见 | 加特写交代，写在谁手里、每帧可见 |
| 像招式预告片 | 招与招之间没有因果 | 用上一招的余势引出下一招 |
| 中途就收势 | 可能是终结触发词 | 确认没标 `finale` |
| 段尾僵住 | 尾帧图画成了对峙或停拳 | 尾帧图改画动作中途 |
