# 音乐分镜 · Music Storyboard

**给一首歌，说清想怎么剪。** 有现成视频时，按节奏、鼓点、指定时刻或剧情直接混剪成 MP4。准备图生视频时，给一张可选的角色图和一句创作想法，得到按秒分段的纯视觉提示词、剪好的配乐和独立 SRT 字幕。

例如，人物要在 3.48 秒接住落叶。提示词会写清她何时伸手、叶子何时落稳。歌声和歌词留给剪辑端，换字幕样式无需重新生成画面。

[音乐混剪](#音乐混剪) · [输入要求](#输入要求) · [适用场景与对比](#适用场景与对比) · [安装](#安装) · [离线示例](#离线示例) · [歌词校对](skills/music-storyboard/references/lyrics.md) · [优化计划](docs/ROADMAP.md)

## 音乐混剪

附上一首音乐和至少两个待剪视频，直接告诉助手想看什么。**切镜时刻、画面选择、字幕开关可以分开决定。** 只想踩鼓点时，无需提供或检索歌词。

> 用 $music-storyboard 把这四段旅行视频混剪成 15 秒。前半段每四拍切一次，后半段加快到两拍一次。第 8 秒脚落地，不必切镜。只留配乐，不加字幕。

| 创作需求 | 助手怎样做 |
|---|---|
| 随节奏变换画面 | 默认按起音与估计拍点切换，按动静、亮度和素材可用范围选镜 |
| 卡底鼓或严格踩点 | 检测低频突起，或采用指定 BPM、首拍偏移、精确切点和素材动作时刻 |
| 按歌意选画面 | 宿主查看抽帧，核对歌词，给画面和时间段写标签。脚本按标签与时间重叠选镜 |
| 鼓点决定何时切，剧情决定剪什么 | 保持鼓点切换，额外启用主题匹配。纯音乐也能指定故事 |

交付 **混剪.mp4、剪辑清单.csv、timeline.json**，有时间字幕时另存 SRT。默认去掉素材原声，原速硬切、等比留边，禁止复用同一素材区间。只给助手参考的画面不参与剪辑。

### 本地直接剪

在仓库根目录运行。以下三行可单独使用，前两行从原曲起点取 15 秒，最后一行使用整首歌。

```bash
python skills/music-storyboard/scripts/montage.py song.mp3 a.mp4 b.mp4 c.mp4 --mode drums --every 2 --out build/drums
python skills/music-storyboard/scripts/montage.py song.mp3 a.mp4 b.mp4 c.mp4 --cuts 2000,4000,7500,10000,12000 --out build/fixed
python skills/music-storyboard/scripts/montage.py song.mp3 a.mp4 b.mp4 c.mp4 --full --bpm 120 --every 4 --size 1280x720 --out build/full
```

自动鼓点使用低频能量变化，贝斯也可能触发。节奏估计可能出现倍速或半速。素材不够时可检查切点、增加视频或明确允许复用。命令行离线运行，剧情和歌词理解由助手完成，单独运行脚本需要提供语义标签。参见[抽帧、标签、动作定位和完整参数](skills/music-storyboard/references/montage.md)。

### 同一首歌的两种剪法

使用可选的 Pillow 生成四段原创海岸动画及器乐，命令 `python demo/montage.py` 会在 `build/coast/` 下生成两版成片。安装 Pillow 仅用于生成这个示例。

- `edit/混剪.mp4` 每两个低频起音换一次镜头。
- `story/混剪.mp4` 结合节奏与[分段主题](demo/coast-guide.json)，让列车在第 5 秒经过指定位置，结尾留给灯塔。

实现参考了 [beat-synced-edit](https://github.com/ZiadAbdelkarim/beat-synced-edit) 的动静匹配思路和 [beatsync-engine](https://github.com/Antiarin/beatsync-engine) 的低频卡点设计。[BeatSync Engine](https://github.com/Merserk/BeatSync-Engine) 展示了本地视觉模型标注方案。这里沿用宿主理解素材，剪辑逻辑独立实现，无需安装这些项目或下载额外模型。

## 输入要求

**新建分镜需要音源和一句创作意图。混剪再加上待剪视频。** 例如附上 `song.mp3`，输入“用 $music-storyboard 选 15 秒高潮，拍一场雨后的重逢，其他自由发挥”。

| 输入 | 要求 | 示例 |
|---|---|---|
| 音源 | 新建必需，附文件或给出助手可访问的路径 | MP3、WAV、FLAC 或带音轨的 MP4。只有歌名时无法按具体录音裁音和校时 |
| 创作需求 | 新建必需，一句话即可 | 想拍的主体、故事、氛围，或“自动选高潮，自由发挥” |
| 待剪视频 | 混剪必需，至少两个不同视频 | 注明必用、禁用、可裁切范围和目标动作，禁止剪入的参考片单独列出 |
| 参考资源 | 按指定素材创作时提供，并注明用途 | 角色图保留服装，场景图参考构图，视频只取第 2–5 秒的运镜 |
| 选段与输出 | 可选，默认 15 秒高潮、9:16、WAV | 原曲第 35–50 秒、横屏、目标平台、保存目录 |
| 歌词线索 | 可选，有唱词时助手会按条件检索核对 | 歌手、现场版或录音室版、官方链接、LRC、歌词文本 |

### 可复制的需求示例

把文件名换成自己的附件或路径，删除不需要的行。只改已有分镜时，可以直接指明上一版和要改的部分。

```text
$music-storyboard
音源：song.mp3，自动选 15 秒高潮。
需求：女孩本来要追上末班车，最后决定留下。直到最后一次切镜才看清她的脸。
角色图：actor.jpg，保留发型和衣着，背景可换。
参考视频：style.mp4，只参考第 2–5 秒的低机位跟拍，忽略原声和人物。
输出：9:16 竖屏，整段提示词、WAV 和独立歌词字幕。
```

上例的参考视频只供助手分析镜头语言。希望直接使用已有画面时，请明确哪些文件是[待剪视频](#音乐混剪)。

### 提示词效果示例

下面是基于[示例分镜](demo/plan.json)的视觉指令节选。

| 片内时间 | 给视频生成模型的动作 |
|---|---|
| 0–2 秒 | 微距固定。车窗光扫过指节，拇指把车票一角压出折痕。 |
| 4–5 秒 | 低机位向右跟拍。右脚踏进一小片暖色倒影，水纹散开。 |
| 8–9 秒 | 她收回重心，鞋尖停在安全线内，摄影机也停稳。 |
| 9–10 秒 | 保持构图，双脚不动。 |
| 10 秒切镜 | 最后一扇车窗掠过她的眼睛，暖光退去，第一次看清她的脸。 |

动作时间是导演目标。生成模型可能提前或延后完成动作，成片仍需回看。

## 适用场景与对比

**最适合已有歌曲和角色设定、用图生视频平台制作短片、最后自己剪辑的创作者。** 有三点可以直接检查。

1. **对准动作完成时间。** 镜头可以不切。比如 0–3.48 秒完成一次接叶动作，3.48–7.17 秒把叶子捧起再被风带走。字幕换行、动作落点与切镜时间可以各自独立。
2. **校对的是手上这版录音。** 宿主查询艺人或厂牌发布的词句，字幕按本地实唱校时。新分析会保存原文件 SHA-256，导出前能发现同名文件被替换。若已核对句首与句尾，可[同时检查片头和片尾](skills/music-storyboard/references/lyrics.md#选段两端检查)。
3. **画面和后期素材分开改。** 使用同一选段起点，分别输出分时动作、原曲切片和独立字幕。提示词、逐镜复制、整段复制都检查常见声音指令与歌词复述。检查基于规则，创作后仍需读回核对。

### 与公开 Skill 的取舍

| 公开方案 | 它重点解决的问题 | 选音乐分镜的理由 |
|---|---|---|
| [H3 MV Spec](https://github.com/mailzwj/skills/blob/main/h3-mv-spec/SKILL.md) | 为 MiniMax H3 规划整曲 MV，按整秒歌词切镜，歌手镜头结合参考音频和口型 | 角色不必扮演歌手。可在同一镜头内指定小数秒动作，图生视频端无需原曲 |
| [TE_MAN · MV Subtitle](https://github.com/tl2012tl/TE_MAN/blob/main/skills/mv-subtitle-skill-confirmed/SKILL.cn.md) | 设计歌词在画面中的位置和运动，管理表演、参考卡与跨镜衔接 | 保留无字画面，剪辑时再导入 SRT，便于改字、翻译和切换字体 |
| [DSH Song MV](https://github.com/YunxiLuna/dsh-song-mv) | 用代码绘制场景与动态文字，按帧渲染成片 | 可以沿用自己已有的角色图片、图生视频平台和剪辑工具 |

完整工作台也有重合功能。[Mondo Music Video](https://github.com/hodgemann/mondo-music-video) 支持仅提示词、局部试渲染和字幕，更适合管理生成任务与合成。[Music2Visual](https://github.com/starrythm/music2visual) 提供可编辑时间线、帧级校验和预览，适合做项目级编排。这里把常用短片流程收在一个 Skill 里，核心脚本只需要 Python 标准库和 FFmpeg。

以上依据 2026-12-13 可见的公开说明比较工作流，没有对这些项目做同素材、同模型的成片质量评测。要做歌手对口型、动态贴字或自动出片时，可优先考虑对应工具。

## 图生视频分镜的默认交付

```text
成品/歌名-角色名-15秒/
├── 视频提示词.txt
├── 配乐.wav
└── 歌词字幕.srt
```

- **提示词**只描述可见的角色、动作、环境和镜头。不会要求视频模型听歌、理解歌词或读取音轨。
- **配乐**从原始文件按选段裁出，默认 WAV，可指定 MP3。提示词和字幕使用同一段的相对时间。
- **字幕**使用 UTF-8 SRT。纯音乐不生成空字幕。无法可靠定位唱词时，助手应说明缺失或未核实的内容。

默认 15 秒、9:16，可指定区间、时长、画幅、创作意图和输出位置。同名目录依次加 `-v02`、`-v03`，保留旧版。分析记录和审核草稿单独存放在 `.music-storyboard/`。

## 安装

需要 Python 3.10 或以上、可从命令行调用的 FFmpeg，混剪还需要 ffprobe 和 libx264、AAC 编码器。自然语言工作流需要能读文件和运行脚本的 AI 助手。核心 Python 脚本只使用标准库。Git 用于克隆仓库。

### Windows PowerShell

```powershell
git clone https://github.com/RoamerFly/music-storyboard-skill.git
Set-Location music-storyboard-skill
python --version
ffmpeg -version
$homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$skills = Join-Path $homeDir "skills"
New-Item -ItemType Directory -Path $skills -Force | Out-Null
$dest = Join-Path $skills "music-storyboard"
if (Test-Path $dest) { throw "目标目录已存在，请先核对本地修改" }
Copy-Item -Recurse -LiteralPath .\skills\music-storyboard -Destination $dest
```

### macOS / Linux

```bash
git clone https://github.com/RoamerFly/music-storyboard-skill.git
cd music-storyboard-skill
python3 --version
ffmpeg -version
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
test ! -e "$skills_dir/music-storyboard" && cp -R skills/music-storyboard "$skills_dir/"
```

打开新会话，调用 `$music-storyboard`。仓库名带有 `-skill`，实际安装的目录名为 `music-storyboard`。也可直接让助手读取 [SKILL.md](skills/music-storyboard/SKILL.md) 并按其说明工作。

## 离线示例

在仓库根目录运行以下命令。部分系统需把 `python` 换成 `python3`。

```bash
python demo/run.py
```

脚本使用 [Python 合成的原创器乐](demo/compose.py) 和已写好的分镜，不需要 API Key、用户歌曲或网络。

1. 打开 `build/demo/listen.html`，试听并点击时间线跳转，用按钮复制整段或单镜提示词。
2. 查看 `build/output/` 中的提示词和 15 秒 WAV。器乐示例没有歌词。
3. 再次运行时，成品会另存新目录。示例工作文件仍在 `build/demo/`。

这个例子演示从已有计划到成品的过程。使用自己的歌曲时，由助手理解素材、选择乐句并写分镜，脚本负责测量、检查和导出。

## 用自己的素材

| 步骤 | 谁来做 | 关注点 |
|---|---|---|
| 识别版本和歌词 | 助手联网检索艺人、厂牌或认证频道，再对照平台时间歌词 | 区分原唱、翻唱和变速版，避开重复副歌错位 |
| 选段 | `highlights.py` 初筛，助手试听并调整 | 最大平均功率不一定对应完整乐句 |
| 分析和校时 | `score.py`、`subtitles.py` | 起音、相对音量、LRC 偏移、字幕重叠及截断 |
| 写分镜 | 助手根据参考图和剧情编写 `plan.json` | 把关键动作的完成时刻写清楚，保留动作准备与余韵 |
| 导出 | `deliver.py` | 生成干净的成品目录，按片内时间排列所有动作 |

脚本的时间参数统一使用毫秒。示例从原曲 35 秒处截取 15 秒。可省略 `--lrc`，但无时间歌词仍需助手对照实际演唱校时。

```bash
python skills/music-storyboard/scripts/highlights.py song.mp3 --length 15000
python skills/music-storyboard/scripts/score.py song.mp3 work --start 35000 --length 15000 --lrc song.lrc
```

助手按[歌词核对约定](skills/music-storyboard/references/lyrics.md)写入 `work/lyrics-review.json`，依据 [Skill 说明](skills/music-storyboard/SKILL.md)写入 `work/plan.json` 后继续。

```bash
python skills/music-storyboard/scripts/subtitles.py work
python skills/music-storyboard/scripts/deliver.py song.mp3 work build/my-clip
```

可加 `--format mp3` 改为 MP3，或用 `--fade-in 12 --fade-out 140` 指定首尾淡化。单次分析支持 0.5–180 秒，较长作品按乐段处理。

## 能力边界与隐私

- 听音频、看图和搜索官方歌词依赖宿主。离线脚本可以解析 LRC 和核对文本，不会自行联网找歌词或转写人声。来源不可核实时保留说明。
- 默认工作流无需单独配置模型密钥。助手本身的数据处理方式取决于所用服务。可选的[百炼分析接口](skills/music-storyboard/references/advanced.md)会发送指定素材，需单独授权，当前仅有模拟请求测试。
- 试听页内嵌选段及可选角色图。分享前请核对素材的使用范围。请勿提交私人素材、密钥或工作目录。
- 混剪可直接导出已有素材组成的 MP4。图生视频分镜交付提示词、配乐和字幕，实际生成新画面及回片动作测量留给后续环节。

## 开发与验证

```bash
python tests/test_flow.py -v
python tests/test_montage.py -v
python experiments/phrase_windows.py
```

核心测试在临时目录合成测试音频。可选浏览器检查需先运行示例，并安装 Python Playwright 和 Chrome，再执行 `python tests/check_player.py`。

下一步优先验证歌词时间偏差是否会影响选段，再评估节拍识别、角色连续性与回片误差。参见[实验条件、初步结果和验收标准](docs/ROADMAP.md)。
