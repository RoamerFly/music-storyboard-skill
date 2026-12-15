# 音乐分镜 · Music Storyboard

把一首歌和一句创作需求，变成**带时间的纯视觉视频提示词**。可附角色图、场景图或运镜参考。助手负责听音乐、核对唱词和安排动作，视频模型只需读取画面指令与指定的参考图。

**[在线试听与体验](https://roamerfly.github.io/music-storyboard-skill/)**　·　[下载 v1.0 技能包](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.0/music-storyboard-v1.0.zip)　·　[安装](#安装)　·　[完整使用指南](docs/GUIDE.md)　·　[发布说明](https://github.com/RoamerFly/music-storyboard-skill/releases/tag/v1.0)

[![音乐分镜在线示例，点击试听原创器乐《末班车之后》](site/preview.png)](https://roamerfly.github.io/music-storyboard-skill/)

## 先听一次《末班车之后》

[打开 15 秒互动示例](https://roamerfly.github.io/music-storyboard-skill/#demo)，点击播放或拖动波形。切换「车票」「半步」「留下」，对照一个动作如何落在一个具体时刻。复制单镜时从 0 秒重新计时，复制整段时保留原有的连续时间线。

| 原曲区间 | 镜头 | 画面动作 |
|---|---|---|
| 0–4 秒 | 车票 | 拇指压出一道折痕，手停住 |
| 4–10 秒 | 半步 | 鞋尖落进倒影，左脚迈出半步又刹住 |
| 10–15 秒 | 留下 | 车窗掠过眼睛，暖光退去，她低头看票 |

器乐由[仓库脚本](demo/compose.py)合成，[三镜分镜](demo/plan.json)可在本地复现。网站还提供[五种可编辑的需求模板](https://roamerfly.github.io/music-storyboard-skill/#brief)，不上传或处理你的素材。使用自己的歌曲时，请把素材交给装有 Skill 的助手。

## 安装

1. 准备支持读取文件、执行脚本的助手，以及 **Python 3.10+ 和 FFmpeg**。在终端运行 `python --version` 和 `ffmpeg -version` 确认环境。部分系统需使用 `python3`。
2. 下载 [music-storyboard-v1.0.zip](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.0/music-storyboard-v1.0.zip)，可用 [SHA256SUMS.txt](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.0/SHA256SUMS.txt) 校验。解压后复制整个 `music-storyboard` 文件夹。已有安装时先保留自己的修改。
3. 新开会话，附上音频，输入 `$music-storyboard` 和创作要求。

Codex 默认安装完成后，应能找到下面的文件。若已设置 `CODEX_HOME`，使用该目录下的 `skills` 文件夹。

| 系统 | 技能入口 |
|---|---|
| Windows | `%USERPROFILE%\.codex\skills\music-storyboard\SKILL.md` |
| macOS / Linux | `~/.codex/skills/music-storyboard/SKILL.md` |

[从 Git 安装、依赖与离线示例](docs/GUIDE.md#安装)　·　[其他助手可直接读取 SKILL.md](skills/music-storyboard/SKILL.md)

## 输入要求

最少提供**一个可访问的音源和一句创作意图**。音源可以是 MP3、WAV、FLAC 或带音轨的视频。只给歌名无法按具体录音校时。

```text
$music-storyboard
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

核心脚本在本地运行，无需额外模型密钥。听音、看图和联网查词取决于宿主助手。可选模型接口涉及素材发送，使用前需明确授权。私人试听页可能包含音频、角色和歌词，请勿直接公开。

## 开发与验证

```bash
python demo/run.py
python -m unittest discover -s tests -p "test_*.py" -v
```

[完整指南与可选依赖](docs/GUIDE.md)　·　[五类验收](docs/v1.0.md)　·　[Pages 构建与部署](docs/PAGES.md)　·　[路线图](docs/ROADMAP.md)　·　[反馈问题](https://github.com/RoamerFly/music-storyboard-skill/issues)
