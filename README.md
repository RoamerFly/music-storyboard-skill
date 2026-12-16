# 音乐分镜 · Music Storyboard

音乐分镜是一款面向视频创作者的**通用 AI Skill**。给助手一首歌和一句创作需求，就能获得**带时间的纯视觉视频提示词**。可附角色图、场景图或运镜参考。助手负责听音乐、核对唱词和安排动作，视频模型只需读取画面指令与指定的参考图。

**[在线试听与体验](https://roamerfly.github.io/music-storyboard-skill/)**　·　[下载 v1.1 技能包](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.1/music-storyboard-v1.1.zip)　·　[安装](#安装)　·　[完整使用指南](docs/GUIDE.md)　·　[发布说明](https://github.com/RoamerFly/music-storyboard-skill/releases/tag/v1.1)

[![音乐分镜在线示例，点击试听原创器乐《末班车之后》](site/preview.png)](https://roamerfly.github.io/music-storyboard-skill/)

## 从什么素材开始

| 模式 | 提供什么 | 得到什么 |
|---|---|---|
| 音乐创作 | 一首歌和一句想法 | 按鼓点、歌词或情绪设计的原创分镜 |
| MV 智能改编 | 参考 MV、创作要求，可附角色库 | 保留指定动作，按角色能力换道具、改情境、重新分配表演 |
| 动作复刻 | 参考 MV 和要保留的动作 | 按原切点编写的逐镜提示词、动作落点与回片裁剪表 |
| 音乐混剪 | 音乐和至少两段可剪视频 | 剪辑清单、成片和可选的交互时间线、剪映草稿 |

例如，原片里有人伸出两根手指。你可以让有手指的家人完成这个动作，也可以改编成圆手主角举起两只杯子。助手根据角色图和你的要求写分镜，脚本检查动作条件与时间。拿到生成回片后，还能按计划裁剪、拼接和配乐。

[四种模式、角色库和回片合成](skills/music-storyboard/references/studio.md)　·　[本版验收范围](docs/v1.1.md)

## 先听一次《末班车之后》

[打开 15 秒互动示例](https://roamerfly.github.io/music-storyboard-skill/#demo)，点击播放或拖动波形。切换「车票」「半步」「留下」，对照一个动作如何落在一个具体时刻。复制单镜时从 0 秒重新计时，复制整段时保留原有的连续时间线。

| 原曲区间 | 镜头 | 画面动作 |
|---|---|---|
| 0–4 秒 | 车票 | 拇指压出一道折痕，手停住 |
| 4–10 秒 | 半步 | 鞋尖落进倒影，左脚迈出半步又刹住 |
| 10–15 秒 | 留下 | 车窗掠过眼睛，暖光退去，她低头看票 |

器乐由[仓库脚本](demo/compose.py)合成，[三镜分镜](demo/plan.json)可在本地复现。网站还提供[七种可编辑的需求模板](https://roamerfly.github.io/music-storyboard-skill/#brief)，不上传或处理你的素材。使用自己的歌曲时，请把素材交给装有 Skill 的助手。

## 安装

准备一个能读取文件、运行脚本的 AI 助手，以及 **Python 3.10+ 和 FFmpeg**。下载 [music-storyboard-v1.1.zip](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.1/music-storyboard-v1.1.zip)，可用 [SHA256SUMS.txt](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.1/SHA256SUMS.txt) 校验。解压后保留完整的 `music-storyboard` 文件夹。

| 助手支持的方式 | 如何使用 |
|---|---|
| 通过 Skill 加载 | 将整个文件夹放入助手指定的技能目录，重新加载技能，选择「音乐分镜」或 `music-storyboard`。 |
| 直接读取文件 | 把文件夹放在助手可访问的工作区，告诉它「请先阅读 `music-storyboard/SKILL.md`，按其中的流程处理附件」。 |

加载后，附上音频，用自然语言描述想拍的画面即可。具体安装位置和加载方式由助手决定。

[从 Git 安装、依赖与离线示例](docs/GUIDE.md#安装)　·　[查看 SKILL.md](skills/music-storyboard/SKILL.md)

## 输入要求

最少提供**一个可访问的音源和一句创作意图**。音源可以是 MP3、WAV、FLAC 或带音轨的视频。只给歌名无法按具体录音校时。

```text
请用音乐分镜（music-storyboard）帮我设计一段短片。
从附件中选 15 秒高潮。用图一的角色，图二只参考灯光。
她一路追到站台，最后决定留下。先拍手里的车票，最后才看清她的脸。
9:16 竖屏，每条最多 5 秒。保留人物造型和列车方向。
每条提示词只写画面动作，另附配乐和能校准的字幕。
```

| 想做的画面 | 试着这样说 | 详细用法 |
|---|---|---|
| 语义剧情 | 用一件物品表现告别，避免逐句复述 | [歌词核对](skills/music-storyboard/references/lyrics.md) |
| 鼓点卡点 | 只按低频安排落脚和停步，忽略歌词 | [落点与改稿](skills/music-storyboard/references/direction.md) |
| 歌手表演 | 正面胸像，按分句写双唇和下颌的变化 | [歌手与口型](skills/music-storyboard/references/performance.md) |
| 整曲 MV | 第二遍副歌保留长椅和机位，改变人物的选择 | [整曲编排](skills/music-storyboard/references/full-mv.md) |
| 多素材混剪 | 附上两段以上待剪视频，优先保留完整动作，先给剪辑清单 | [音乐混剪](skills/music-storyboard/references/montage.md) |

## 会拿到什么

- **视频提示词 TXT**　每条独立计时，包含角色、构图、动作与收势。视频模型无需读取音乐、歌词或音轨。
- **配乐 WAV 或 MP3**　使用同一录音的对应区间。没有特别要求时，优先选 15 秒高潮、9:16 竖屏、WAV。
- **歌词字幕 SRT**　有唱词时优先检索艺人、厂牌或平台资料，用实际录音校时。来源或时间不足会说明，纯器乐不生成空字幕。
- **按需交付**　[试听页和分段表](skills/music-storyboard/references/full-mv.md)、[固定时长与裁尾帧表](skills/music-storyboard/references/cuts.md)、[回片动作核对](skills/music-storyboard/references/event-index.md)。

## 使用范围与隐私

默认交付到提示词为止。混剪渲染、口型重绘和本机试生成仅按明确需求执行。时间表可验证计划落点，实际画面与口型是否同步仍要检查生成结果。

核心脚本在本地运行，无需额外模型密钥。MV 画面分析需 NumPy 和 Pillow，剪映草稿需 pyJianYingDraft。听音、看图和联网查词取决于宿主助手。可选模型接口涉及素材发送，使用前需明确授权。私人试听页可能包含音频、角色和歌词，请勿直接公开。

## 开发与验证

```bash
python demo/run.py
python -m unittest discover -s tests -p "test_*.py" -v
```

[完整指南与可选依赖](docs/GUIDE.md)　·　[v1.0 五类验收](docs/v1.0.md)　·　[Pages 构建与部署](docs/PAGES.md)　·　[路线图](docs/ROADMAP.md)　·　[反馈问题](https://github.com/RoamerFly/music-storyboard-skill/issues)
