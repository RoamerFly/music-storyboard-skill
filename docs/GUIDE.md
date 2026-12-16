# 音乐分镜完整使用指南

从参考 MV 开始时，先读[四种模式与回片](../skills/music-storyboard/references/studio.md)。例如「保留抬手、转身和镜头方向，改成一家人准备早餐」走智能改编。「只换人物，动作和切点都保持」走动作复刻。角色关系、动作能力、生成时长、回片对齐和剪映草稿都可在同一项目里管理。

[返回项目首页](../README.md)　·　[在线示例](https://roamerfly.github.io/music-storyboard-skill/)　·　**[下载 v1.1 技能包](https://github.com/RoamerFly/music-storyboard-skill/releases/tag/v1.1)**　·　[版本说明和验收范围](v1.1.md)

**给一首歌和一句创作需求，拿到可直接复制的视频提示词。** 可附角色图或运镜参考。音乐分镜把你选定的鼓点、歌词意象或情绪转折写成有起止时间的可见动作，裁出同一段配乐，有可用唱词时另附 SRT 字幕。视频模型只需读提示词和指定的参考图。

> 用音乐分镜选 15 秒副歌，按参考图写视频提示词。先给主唱近景，再切到车窗外的夜景，第 10 秒切回主唱。我的模型一次最多生成 5 秒，每段都要能直接复制。

默认到提示词交付为止。可以在没有视频模型、显卡或额外 API 密钥的环境里完成分镜。已有素材混剪、口型后期和本机试生成按明确需求调用，不自动补拍。

**[输入要求](#输入要求) · [分镜设计](#分镜设计) · [默认交付与分段](#图生视频分镜的默认交付) · [安装](#安装) · [离线示例](#离线示例)**

[歌手镜头与对口型](#歌手镜头与对口型) · [人声分离与逐字字幕](#人声分离与逐字字幕) · [音乐混剪](#音乐混剪) · [歌词校对](../skills/music-storyboard/references/lyrics.md) · [优化计划](ROADMAP.md)

## 输入要求

**新建分镜需要音源和一句创作意图。混剪再加上待剪视频。** 例如附上 `song.mp3`，输入“用音乐分镜选 15 秒高潮，拍一场雨后的重逢，其他自由发挥”。

| 输入 | 要求 | 示例 |
|---|---|---|
| 音源 | 新建必需，附文件或给出助手可访问的路径 | MP3、WAV、FLAC 或带音轨的 MP4。只有歌名时无法按具体录音裁音和校时 |
| 创作需求 | 新建必需，一句话即可 | 想拍的主体、故事、氛围，或“自动选高潮，自由发挥” |
| 待剪视频 | 混剪必需，至少两个不同视频 | 注明必用、禁用、可裁切范围和目标动作，禁止剪入的参考片单独列出 |
| 演唱素材 | 单机位对时只需一段视频 | 同版参考声轨或已知时间偏移。重绘嘴型时准备清晰的单人近景，可附同长度人声 |
| 参考资源 | 按指定素材创作时提供，并注明用途 | 角色图保留服装，场景图参考构图，视频只取第 2–5 秒的运镜 |
| 选段与输出 | 可选，默认 15 秒高潮、9:16、WAV | 原曲第 35–50 秒、横屏、目标平台、保存目录 |
| 歌词线索 | 可选，有唱词时助手会按条件检索核对 | 歌手、现场版或录音室版、官方链接、LRC、歌词文本 |

### 可复制的需求示例

把文件名换成自己的附件或路径，删除不需要的行。只改已有分镜时，可以直接指明上一版和要改的部分。

```text
请使用音乐分镜（music-storyboard）处理以下需求。
音源：song.mp3，自动选 15 秒高潮。
需求：女孩本来要追上末班车，最后决定留下。直到最后一次切镜才看清她的脸。
角色图：actor.jpg，保留发型和衣着，背景可换。
参考视频：style.mp4，只参考第 2–5 秒的低机位跟拍，忽略原声和人物。
输出：9:16 竖屏，整段提示词、WAV 和独立歌词字幕。
```

上例的参考视频只供助手分析镜头语言。希望直接使用已有画面时，请明确哪些文件是[待剪视频](#音乐混剪)。

### 提示词效果示例

下面是基于[示例分镜](../demo/plan.json)的视觉指令节选。

| 片内时间 | 给视频生成模型的动作 |
|---|---|
| 0–2 秒 | 微距固定。车窗光扫过指节，拇指把车票一角压出折痕。 |
| 4–5 秒 | 低机位向右跟拍。右脚踏进一小片暖色倒影，水纹散开。 |
| 8–9 秒 | 她收回重心，鞋尖停在安全线内，摄影机也停稳。 |
| 9–10 秒 | 保持构图，双脚不动。 |
| 10 秒切镜 | 最后一扇车窗掠过她的眼睛，暖光退去，第一次看清她的脸。 |

动作时间是导演目标。生成模型可能提前或延后完成动作，成片仍需回看。

## 分镜设计

### 同一首歌里，怎样分清两遍相似的副歌

> 同一段旋律第一次像在等人，第二次只剩她自己。请选第二遍，用一个前后变化的小动作表达，不需要人物说话。

音乐分镜可以查看整曲强弱、选段前后文和重复乐段候选，结合本地录音复听与歌词核对来选段。每段提示词仍从零开始，视频生成端不用接收音乐。整曲分析只需本地 FFmpeg 和 Python，音级分布对照可选装 NumPy。

已有选段分析和多份分镜时可以运行

```bash
python skills/music-storyboard/scripts/song_context.py song.mp3 work --out work/context.json
python skills/music-storyboard/scripts/concepts.py work work/a.json work/b.json --pin 4000 --out work/choices.json
```

需要时给第一条命令加 `--lrc song.lrc` 或 `--chroma`。相似旋律可能对应不同唱词，歌词时刻仍以手上的版本为准。第二条命令列出两份计划在第 4 秒的动作、开场与收势、可见性问题和重复内容。创意取舍由助手阅读实际画面描述后完成。详见[整曲上下文与创意评审](../skills/music-storyboard/references/context.md)。

### 换了版本，原来的动作还对得上吗？

> 帮我在加速版里找到原来那段副歌。先核对这次唱的词，再列出需要复听的动作时间。保留旧版分镜。

音乐分镜能查找变速、转调后的相似段落。给出目标版本的全曲字幕工程，还能区分旋律相似和唱词一致的段落。歌词合行时保留原来的行间起点，拆行缺少时间依据时标出复听区间。按鼓点创作时可只比较音频。

候选时间用于复听。换版本后仍要用新录音确认动作落点。详见[版本与分行核对](../skills/music-storyboard/references/context.md#版本与分行核对)。

### 动作太多时，保留最重要的那个瞬间

例如角色需要在 0.43 秒内眨眼、收唇、再把双唇向前微拢。如果这个时刻最重要的是嘴形，就把指令简化为“双唇收成窄小的圆形”，把目光变化放到较长的区间。动作复核会标出原文、时间、先后关系与可能不适合角色的动作。助手可以按原文逐处修改，保留所有动作落点，再检查景别与生成限制。详见[动作可读性复核](../skills/music-storyboard/references/direction.md#动作可读性复核)。

### 同一段音乐可以有不同的画面

| 创作需求 | 用什么决定时刻 | 一种拍法 |
|---|---|---|
| 踩低频，不按歌词编故事 | 低频冲击候选 `bass` | 全身固定机位，屈膝提前，落地时水花溅起 |
| 跟随器乐变化 | 全频起音 `onset` | 用灯光掠过脸颊、目光停住等细微变化表现强弱 |
| 把告别拍得含蓄 | 校时后的句意和主动指定的时刻 | 让一只纸船离手，镜头多停一瞬，手伸出去又收回 |
| 歌手正面近景 | 字幕起点 `phrase` 和复听过的分句 | 保持唇线清晰，通过下颌、嘴形和视线变化衔接 |

给出一句创作需求即可。助手根据上下文选用线索，也可以混合使用。要求固定时间时，例如“第 4 秒必须松手”，将这个时刻单独保留。只有需要对照时才写多个版本。

在已有分析目录中，第一条命令选取候选，第二条对照计划。两次都保留第 4 秒的指定动作。

```bash
python skills/music-storyboard/scripts/direction.py work --basis bass --pin 4000
python skills/music-storyboard/scripts/direction.py work --basis bass --pin 4000 --plan work/plan.json
```

默认最多选 6 处，最小间距 1400 毫秒，可用 `--limit` 和 `--gap-ms` 调整。低频冲击可能来自其他乐器，字幕换行也可能出于排版需要。最近事件的时间差只能检查计划，还需判断所选动作是否恰当。导出时自动提醒短时间内动作过多、同帧事件、依赖前文和声明的道具状态变化等问题。详见[动作落点与分镜审查](../skills/music-storyboard/references/direction.md)。

### 让镜头跟着强弱变化

分镜报告的 `dynamics` 用 250 毫秒窗口标记相对减弱、留白、回升和较强区间。比如画面在一段相对安静的时间里保持不动，纸船漂进树影，等到强度回升，船身才重新进入阳光。具体情绪由故事与用户要求决定。低频选点还会对照全频信号，减少高频短音产生的误报。细节和限制见[创作说明](../skills/music-storyboard/references/direction.md)。

### 修改分镜时保留关键动作

> 第 4 秒松手的动作和时刻都别改。第二镜改成贴水侧拍，最后让纸船驶入一束光里。

给原稿和修订稿里对应的动作使用相同的 `id`，例如 `"release"`。使用以下命令可检查动作提前、推迟、遗漏，或被其他动作占用原时刻的情况。报告同时列出两版正文，供复核动作含义。标识与检查结果不会写入提示词。

```bash
python skills/music-storyboard/scripts/direction.py work --basis manual --pin 4000 --compare work/first.json --plan work/revised.json
```

交付前还会检查固定机位和镜头移动是否冲突、当前景别能否看清指定动作。例如要求正面胸像时，鞋尖入水就需要另换构图。这些检查只提供修改线索，不能判断模型实际会生成什么。

### 交付前检查

用图生视频制作短片时，可以从以下三方面检查分镜。

1. **对准动作完成时间。** 镜头可以不切。比如 0–3.48 秒完成一次接叶动作，3.48–7.17 秒把叶子捧起再被风带走。字幕换行、动作落点与切镜时间可以各自独立。
2. **校对的是手上这版录音。** 宿主查询艺人或厂牌发布的词句，字幕按本地实唱校时。新分析会保存原文件 SHA-256，导出前能发现同名文件被替换。若已核对句首与句尾，可[同时检查片头和片尾](../skills/music-storyboard/references/lyrics.md#选段两端检查)。
3. **画面和后期素材分开改。** 使用同一选段起点，分别输出分时动作、原曲切片和独立字幕。提示词、逐镜复制、整段复制都检查常见声音指令与歌词复述。检查基于规则，创作后仍需读回核对。

## 整曲 MV 分镜

> 用音乐分镜给整首歌做竖屏分镜。前奏留给空站台，第一次副歌让两个角色擦肩，第二次换到对面站台，终于认出彼此。每条最多 10 秒、一个镜头。给我一页能逐段试听和复制的清单。

助手先复听录音、核对唱词，确定哪些动作需要保留，哪些段落适合换视角。每条 TXT 都从零开始，包含本段角色的外形和服装。空镜可以不带角色图。脚本检查登记的造型、道具状态及生成限制，遇到无法切分的镜头会给出乐段位置。

整曲只交付一份完整 WAV。用分段时间表对齐各条 TXT，有可靠时间的唱词另外导出一份全曲 SRT。可选的离线试听页与 WAV 放在一起，打开就能跳段、循环和复制当前提示词。复制内容不含字幕或分析。详见[整曲编排步骤和文件示例](../skills/music-storyboard/references/full-mv.md)。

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

### 视频模型一次只能生成几秒

直接告诉助手每次能生成多久。比如 15 秒分成三段各 5 秒，先在计划的 0、5000、10000 毫秒设计独立镜头，明确每镜开始时人物的朝向、手势、道具与光线。准备好分析和计划后运行

```bash
python skills/music-storyboard/scripts/deliver.py song.mp3 work output --max-clip-ms 5000
```

生成 `视频提示词-01.txt` 至 `视频提示词-03.txt`，每段重述角色设定，从 0 秒计时。依次生成画面，拼接后配上同目录完整的 WAV 与 SRT。上限只限制最长时长，脚本会合并放得下的连续镜头。单镜超限会标出需要改写的镜头，保留原动作和时刻供调整。

### 让分镜符合生成工具的输入限制

可以直接把限制写进需求。比如

> 给我三段竖屏叙事，每次固定 5 秒，每段只用一张角色图、一个镜头、最多 180 个字符。先看她做了什么，再揭示她看见的东西。

> 同一选段改成横屏 15 秒长镜头，这次不能上传图片。用倒影表现远山和月亮，保留松手的时刻。

助手会根据给出的条件调整取景、参考图描述和每段动作。需要手工复现时，可把第一种需求中的限制写入 `work/limits.json`，并在 `plan.json` 顶层写 `"reference_images": 1`。

```json
{"allowed_ms":[5000],"max_chars":180,"max_shots":1,"max_images":1,"aspect_ratio":"9:16"}
```

```bash
python skills/music-storyboard/scripts/deliver.py song.mp3 work output --profile work/limits.json --check-only
```

预检显示每段起止位置、时长、事件数和字符数，不写成品。脚本按完整镜头尝试不同组合，遇到超限会指出需要调整的镜头。复核后去掉 `--check-only` 即可导出。字符数包含时间标签、空格和换行。示例数值仅作演示，实际规格由使用者提供。详见[导演选择与模型限制](../skills/music-storyboard/references/profiles.md)。

### 固定时长遇到跨段动作

> 这个镜头 4.8 秒抬手，5.6 秒才碰到玻璃。帮我比较每次 5 秒、10 秒和弹性时长，保留碰到玻璃的时刻。

音乐分镜会指出第 5 秒是否切断动作，列出相邻镜头边界的可调范围。改稿时补写前镜收势和后镜的姿态、视线、道具位置及运动方向。每条提示词从零开始，复制时无需带上其他段落。

对一条 15 秒短片，模型若只接受 10 秒，可以在允许剪辑时生成两条 10 秒画面，第二条仅保留前 5 秒。整曲还可按原镜头分别生成和裁尾。试听页与 CSV 标明每条保留时长，配乐与字幕保持原长。详见[切点诊断与衔接](../skills/music-storyboard/references/cuts.md)。

按帧剪辑时，`frame_table.py` 可把分段或裁尾时间表换算为逐帧清单。按累计终点确定每条从头保留的帧数，同时标出按名义时长估算可能缺帧的位置。默认支持 24、25、30 fps，也可指定 30000/1001 等分数帧率。

## 安装

音乐分镜是一款通用 AI Skill。下载 [v1.1 技能包](https://github.com/RoamerFly/music-storyboard-skill/releases/download/v1.1/music-storyboard-v1.1.zip)，解压并保留完整的 `music-storyboard` 文件夹。入口文件 [SKILL.md](../skills/music-storyboard/SKILL.md) 会引用同一目录中的脚本和参考资料。

- **助手提供技能目录**　将文件夹复制到该目录，按助手的说明重新加载技能，选择「音乐分镜」或 `music-storyboard`。更新前先保留本地改动。
- **助手可以直接读取工作区**　将文件夹放在项目中，告诉助手「请先阅读 `music-storyboard/SKILL.md`，按其中的流程处理我附上的歌曲」。如果从仓库根目录开始，入口是 `skills/music-storyboard/SKILL.md`。

需要 Python 3.10 或以上、可从命令行调用的 FFmpeg，混剪还需要 ffprobe 和 libx264、AAC 编码器。自然语言工作流需要能读文件和运行脚本的 AI 助手。核心 Python 脚本只使用标准库。Git 用于克隆仓库。

分轨和中文逐字校时为可选扩展，使用 NumPy、PyTorch、torchaudio 及对应本地权重，逐字校时还需要 ONNX Runtime 与配套词表。默认不下载模型。试听页和逐字校时页包含媒体，请仅在本地使用。

### 从 Git 获取

已下载技能包的用户可以跳过这一步。以下命令会克隆仓库并检查依赖。选择直接读取工作区时，打开克隆得到的项目即可。需要安装到技能目录时，在提示处输入助手指定的目录路径，留空则跳过复制。

#### Windows PowerShell

```powershell
git clone https://github.com/RoamerFly/music-storyboard-skill.git
Set-Location music-storyboard-skill
python --version
ffmpeg -version
$skills = Read-Host "技能目录的完整路径（可留空）"
if ($skills) {
    $dest = Join-Path $skills "music-storyboard"
    if (Test-Path -LiteralPath $dest) { throw "目标目录已存在，请先核对本地修改" }
    New-Item -ItemType Directory -Path $skills -Force | Out-Null
    Copy-Item -Recurse -LiteralPath .\skills\music-storyboard -Destination $dest
}
```

#### macOS / Linux

```bash
git clone https://github.com/RoamerFly/music-storyboard-skill.git
cd music-storyboard-skill
python3 --version
ffmpeg -version
read -r -p "技能目录的完整路径（可留空） " skills_dir
if [ -n "$skills_dir" ]; then
    if [ -e "$skills_dir/music-storyboard" ]; then
        echo "目标目录已存在，请先核对本地修改"
    else
        mkdir -p "$skills_dir" && cp -R skills/music-storyboard "$skills_dir/"
    fi
fi
```

加载后，附上一首歌，试着说「请用音乐分镜选 15 秒高潮，按鼓点安排三个镜头」。如果助手无法读取附件，请提供它能访问的本地路径。

## 离线示例

在仓库根目录运行以下命令。部分系统需把 `python` 换成 `python3`。

```bash
python demo/run.py
```

脚本使用 [Python 合成的原创器乐](../demo/compose.py) 和已写好的分镜，不需要 API Key、用户歌曲或网络。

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

助手按[歌词核对约定](../skills/music-storyboard/references/lyrics.md)写入 `work/lyrics-review.json`，依据 [Skill 说明](../skills/music-storyboard/SKILL.md)写入 `work/plan.json` 后继续。

```bash
python skills/music-storyboard/scripts/subtitles.py work
python skills/music-storyboard/scripts/deliver.py song.mp3 work build/my-clip
```

可加 `--format mp3` 改为 MP3，或用 `--fade-in 12 --fade-out 140` 指定首尾淡化。单次分析支持 0.5–180 秒，较长作品按乐段处理。

## 可选的本地制作与可编辑工程

> 给两首曲子各留一段完整副歌，换歌时交叉淡化一秒。按运动方向选相邻镜头，主唱保持原速。给我成片、可调入点的时间线和剪映草稿。

| 想完成的事 | 本地实现 |
|---|---|
| 已有本机 H3 工作流 | 逐镜排队、保存任务编号、续查和解码，按需索引回片。有限重试默认关闭 |
| 复听中文演唱 | 从歌词推断声韵母，结合人声与开合线索定位疑点。确认合适的邻帧后可另存嘴部局部试修版 |
| 连续动作和剧情卡点 | `--motion-match` 优先选运动与亮度相近的镜头。获准后用 `--retime` 让同镜两个动作对准指定时刻 |
| 多曲串烧 | 按曲序和区间交叉淡化，重算 SRT 时间，用 `--full` 剪辑整曲 |
| 手动微调 | `--editor` 输出离线时间线，按帧修改自由镜头入点。用 `--edits` 回读并重剪 |
| 剪映继续剪辑 | `--draft` 输出独立草稿，视频、主音乐和普通字幕分轨，保留原有工程 |

基础混剪依赖 Python 与 FFmpeg。中文声韵母复核选装 NumPy、pypinyin，剪映导出选装 pyJianYingDraft 0.3.1。剪映草稿已验证库回读，客户端兼容性需另行检查。时间线和草稿包含本地素材路径，公开分享前请检查。详见[本地制作与完整命令](../skills/music-storyboard/references/local-production.md)。

## 歌手镜头与对口型

| 手上的素材 | 可以怎么做 | 得到什么 |
|---|---|---|
| 歌曲、角色图或文字设定 | 设计正面表演、换气、视线、手势和穿插的剧情或乐器特写 | 默认交付提示词、配乐与可用字幕。需要逐镜后期包时加 `--singer-kit` 或指定 `--stems-dir` |
| 已跟唱的视频，带同版参考声轨 | 自动估算固定偏移，切回歌手时接着原曲的时间走。静音素材可指定已知偏移 | 原画面配录音室音轨的 MP4 和对时记录 |
| 已有清晰单人近景，需要改变嘴型 | 使用可选的本地口型模型重绘。可单独用人声驱动，成片保留完整配乐 | 单镜演唱视频，供后续混剪 |

**图生视频提示词只描述可见动作。** 例如“0–0.6 秒，抬眼，肩部轻提，双唇微启。0.6–2.2 秒，下颌缓慢下沉，唇形由圆转为舒展。2.2–2.6 秒，收唇，目光垂下。” 逐字口型需要配合已跟唱素材或专门的后期处理，单靠这段文字无法保证。

单机位示例使用视频里录到的同版音乐校时。第二条命令适用于已确认视频比主音轨多出 400 毫秒片头的素材。

```bash
python skills/music-storyboard/scripts/montage.py song.wav take.mp4 --singer-offset auto --full --out build/performance
python skills/music-storyboard/scripts/montage.py song.wav take.mp4 --singer-offset 400 --full --out build/manual
```

自动对时检查参考声轨，不检测嘴唇开合。静音、不同演唱版本或重复段落可能需要人工定位。重绘嘴型需要另备推理程序和模型权重，属于实验性功能，目前已验证输入、帧数据校验和音画封装，尚未验证真人推理效果。详见[歌手分镜、对时与口型后期](../skills/music-storyboard/references/performance.md)。

安装可选的 Pillow 后运行 `python demo/stage.py`，即可在 `build/stage/concert/` 查看原创舞台动画。示例预先绘制了元音嘴型，为录像加上 400 毫秒片头，再验证自动校时和插入空镜后重新切回歌手。

## 回片动作校时

> 用音乐分镜把主唱和剧情两条视频剪成一支 MV。让花瓣落在手心时对上“落”字，路灯亮起时对上最后一拍。切回主唱时接着原来的演唱，给我一份可以逐帧看的结果。

助手先看带帧号的画面索引，逐帧确认动作、表情和运镜。剪辑器将确认帧对准指定毫秒或歌词字头，保留主唱时间线。成片导出后再次解码找回目标画面。对适合测量的道具、灯光或局部运动，也可以使用区域检测。素材变更、动作缺失或时间冲突时会提示复查。

**先看回片**　以下命令不需要预设颜色、坐标或额外 API Key。它会定期抽帧，保留变化峰值和变化前的画面，并在第二段素材的指定区间逐帧取样。宿主看图确认语义，再用 `montage.py --events` 接入混剪。

```bash
python skills/music-storyboard/scripts/event_index.py singer.mp4 story.mp4 --fps 24 --detail 2:1100:1600 --out build/index
```

**再听看主唱**　对浅色面部的正面卡通角色，可用 `--check-vocals` 将嘴部轮廓变化与同段人声干轨对照，列出疑似闭口、弱声张嘴及遮挡片段。点击复核页上的疑点即可慢放。该检查不自动重绘嘴型。详见[语义事件与演唱复核流程](../skills/music-storyboard/references/event-index.md)。

在 **动作复核.html** 选择动作或主唱片段，慢放并逐帧检查。页面和混剪.mp4 放在同一目录即可本地使用。**动作核验.json** 保存检测条件和实测偏差，另附动作前后对照图。嘴部区域检查用于发现错帧与静止风险，仍需要听看确认口型。离线测量使用 FFmpeg，画面理解和区域选择由助手完成。参见[操作示例与限制](../skills/music-storyboard/references/visual-review.md)。

## 人声分离与逐字字幕

> 用音乐分镜选 15 秒副歌。按鼓组切镜，保留原混音。歌词逐字高亮，时间拿不准的字标出来，给我一份能本地试听和调整的版本。

| 目标 | 如何处理 |
|---|---|
| 提取人声、伴奏和鼓组 | 从同一段 WAV 分轨。歌手镜头可另存等长人声用于口型后期。鼓组仅用于选择切点，成片保留原混音 |
| 中文逐字校时 | 用已核对的词句约束时间，比较原混音与分离人声两路候选，保留原文和待核标记 |
| 手动复听 | 在离线页面点击待核字，切换音轨、慢放、微调字头，再导出校订 JSON |
| 卡拉 OK 效果 | 生成独立 ASS 或直接渲染进混剪视频。普通 SRT 仍可单独保存 |

只用混音也能估计逐字时间。当前支持词表内的中文汉字及标点，模型帧间隔为 60 毫秒，实际误差可能更大。高亮持续至下一个字或该行结束，不能当作测得的发音结束时刻。合成元音和重混响可能导致分离失败。参见[本地模型、命令和复听方法](../skills/music-storyboard/references/vocals.md)。

## 音乐混剪

附上一首音乐和至少两个待剪视频，直接告诉助手想看什么。**切镜时刻、画面选择、字幕开关可以分开决定。** 只想踩鼓点时，无需提供或检索歌词。

> 用音乐分镜把这四段旅行视频混剪成 15 秒。前半段每四拍切一次，后半段加快到两拍一次。第 8 秒脚落地，不必切镜。只留配乐，不加字幕。

| 创作需求 | 助手怎样做 |
|---|---|
| 随节奏变换画面 | 默认按起音与估计拍点切换，按动静、亮度和素材可用范围选镜 |
| 卡底鼓或严格踩点 | 检测低频突起，或采用指定 BPM、首拍偏移、精确切点和素材动作时刻 |
| 按歌意选画面 | 宿主查看抽帧，核对歌词，给画面和时间段写标签。脚本按标签与时间重叠选镜 |
| 鼓点决定何时切，剧情决定剪什么 | 保持鼓点切换，额外启用主题匹配。纯音乐也能指定故事 |

交付 **混剪.mp4、剪辑清单.csv、timeline.json**，有时间字幕时另存 SRT。默认去掉素材原声，原速硬切、等比留边，禁止复用同一素材区间。只给助手参考的画面不参与剪辑。

可选 `--title` 和 `--artist` 添加片头歌名及署名，`--burn-lyrics` 让校时后的每行歌词淡入上移，`--no-srt` 关闭独立字幕。叠字需要支持 ASS 的 FFmpeg 和能显示对应文字的字体。默认保留无字画面。

### 本地直接剪

在仓库根目录运行。以下三行可单独使用，前两行从原曲起点取 15 秒，最后一行使用整首歌。

```bash
python skills/music-storyboard/scripts/montage.py song.mp3 a.mp4 b.mp4 c.mp4 --mode drums --every 2 --out build/drums
python skills/music-storyboard/scripts/montage.py song.mp3 a.mp4 b.mp4 c.mp4 --cuts 2000,4000,7500,10000,12000 --out build/fixed
python skills/music-storyboard/scripts/montage.py song.mp3 a.mp4 b.mp4 c.mp4 --full --bpm 120 --every 4 --size 1280x720 --out build/full
```

自动鼓点使用低频能量变化，贝斯也可能触发。节奏估计可能出现倍速或半速。素材不够时可检查切点、增加视频或明确允许复用。命令行离线运行，剧情和歌词理解由助手完成，单独运行脚本需要提供语义标签。参见[抽帧、标签、动作定位和完整参数](../skills/music-storyboard/references/montage.md)。

### 同一首歌的两种剪法

使用可选的 Pillow 生成四段原创海岸动画及器乐，命令 `python demo/montage.py` 会在 `build/coast/` 下生成两版成片。安装 Pillow 仅用于生成这个示例。

- `edit/混剪.mp4` 每两个低频起音换一次镜头。
- `story/混剪.mp4` 结合节奏与[分段主题](../demo/coast-guide.json)，让列车在第 5 秒经过指定位置，结尾留给灯塔。

## 能力边界与隐私

- 听音频、看图和搜索官方歌词依赖宿主。离线脚本可以解析 LRC 和核对文本，不会自行联网找歌词或转写人声。来源不可核实时保留说明。
- 默认工作流无需单独配置模型密钥。助手本身的数据处理方式取决于所用服务。可选的[百炼分析接口](../skills/music-storyboard/references/advanced.md)会发送指定素材，需单独授权，当前仅有模拟请求测试。
- 试听页内嵌选段及可选角色图。分享前请核对素材的使用范围。请勿提交私人素材、密钥或工作目录。
- 混剪可直接导出已有素材组成的 MP4。图生视频分镜交付提示词、配乐和字幕。用外部工具生成画面后，可将回片交给混剪流程测量和校时。

## 开发与验证

```bash
python tests/test_flow.py -v
python tests/test_montage.py -v
python tests/test_performance.py -v
python tests/test_vocals.py -v
python tests/test_event_index.py -v
python tests/test_vocal_review.py -v
python tests/test_local_upgrade.py -v
python experiments/phrase_windows.py
```

核心测试在临时目录合成测试音频。跨角色合成样例需安装 Pillow，运行 `python experiments/character_holdout.py build/holdout`，输出目录应为新目录。可选浏览器检查需先运行示例，并安装 Python Playwright 和 Chrome，再执行 `python tests/check_player.py`。含有可移动入点的时间线可用 `python tests/check_timeline.py 工程目录 新修改单.json` 进行交互验证。

导出带动作核验的成片后，可用 `python tests/check_visual_review.py 成片目录` 验证离线跳转、逐帧和慢放。参见[当前计划](../计划书.md)、[验证进度](../进度.md)和[长期路线图](ROADMAP.md)。
