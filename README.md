# 音乐分镜 · Music Storyboard

把一首歌、一张可选的角色图和一句剧情想法，变成**按秒分段的视频提示词、剪好的配乐和同步歌词字幕**。

视频生成模型只需要看到图片和动作描述。音乐分镜先听歌、核对歌词、安排动作，再把时间写进提示词。生成视频后，从第 0 帧放入配乐和字幕即可检查同步效果。

[安装](#安装) · [离线示例](#离线示例) · [歌词校对](skills/music-storyboard/references/lyrics.md) · [优化计划与实验](docs/ROADMAP.md)

## 用一句话开始

在支持本地 Skill 的助手里附上歌曲和参考图，输入下面的请求。

> 用 $music-storyboard 选 15 秒高潮。图中的女孩本来要追上末班车，最后决定留下。保留衣着，竖屏，直到最后一次切镜才看清她的脸。

下面是基于[示例分镜](demo/plan.json)的视觉指令节选。

| 片内时间 | 给视频生成模型的动作 |
|---|---|
| 0–2 秒 | 微距固定。车窗光扫过指节，拇指把车票一角压出折痕。 |
| 4–5 秒 | 低机位向右跟拍。右脚踏进一小片暖色倒影，水纹散开。 |
| 8–9 秒 | 她收回重心，鞋尖停在安全线内，摄影机也停稳。 |
| 9–10 秒 | 保持构图，双脚不动。 |
| 10 秒切镜 | 最后一扇车窗掠过她的眼睛，暖光退去，第一次看清她的脸。 |

动作时间是导演目标。生成模型可能提前或延后完成动作，成片仍需回看。

## 默认交付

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

需要 Python 3.10 或以上、可从命令行调用的 FFmpeg，以及能读文件和运行脚本的 AI 助手。核心 Python 脚本只使用标准库。Git 用于克隆仓库。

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
- 本项目生成提示词、配乐和字幕。视频生成、回片动作测量与最终混流由后续环节完成。

## 开发与验证

```bash
python tests/test_flow.py -v
python experiments/phrase_windows.py
```

核心测试在临时目录合成测试音频。可选浏览器检查需先运行示例，并安装 Python Playwright 和 Chrome，再执行 `python tests/check_player.py`。

下一步优先验证歌词时间偏差是否会影响选段，再评估节拍识别、角色连续性与回片误差。参见[实验条件、初步结果和验收标准](docs/ROADMAP.md)。
