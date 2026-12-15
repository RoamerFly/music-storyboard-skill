# 切点诊断与衔接

用于比较时长、改写镜头衔接或提供经过剪辑才能用的固定时长备选。先核对用户的模型规格和可否剪辑。只想要一套提示词就交付选中的方案。脚本不会渲染视频。

## 1. 比较同一份计划

```sh
python scripts/cut_review.py song.mp3 work work/plan.json work/check --profile work/common.json
```

短片读 work/score.json，整曲传入带 sections 的 mv.json 和对应的全曲工作目录。最后一个位置参数为新的复核目录。可省略 --profile。通用约束见[生成限制](profiles.md)，其中不要写 allowed_ms。默认同时比较固定 5000、10000 毫秒和弹性分组。按需重复传入 --fixed，单位毫秒。max_clip_ms 是所有方案的上限。每次使用新目录，未指定 --player 时只输出计划、报告和通过检查的提示词。

先读 cut-review.json。短片以选段起点为零，整曲以原曲为零。actions 对照改稿前后的动作时刻，source_ms 始终指向原曲。variants 内的 cuts 列出每个固定切点，section 和 shot 从 1 开始计数。

- boundary 表示切在镜头间，margin 表示侵占预留时长。action、landing、ending 分别表示切在动作过程中、恰好压住落点、打断收势。按上个事件到当前事件估算动作区间，需读回动作描述确认实际起势。
- nearby_boundaries 列出相邻镜头边界，movable_from_ms 列出可能移到此处的原边界。earliest_ms 与 latest_ms 是含端点的范围。最早时间为前镜最后落点加前镜 min_hold_ms，最晚时间为后镜首个落点减后镜 min_prep_ms。默认分别为 1 和 0 毫秒，仅表示事件顺序允许。需要表演时间时在原计划对应镜头声明实际所需的收势与准备时长。乐段边界锁定，不能靠移动边界把角色或场景带到别的段落。
- 固定切点碰巧与镜头边界重合时，仍要核对模型的每条镜数、事件数和字符数。revise 表示该规格无法直接交付。tail_ms 为最后不足一整条的部分，missing_ms 为补足的差额。不要擅自挪动确认过的动作。

## 2. 按画面改写

助手阅读角色参考和镜头正文，写入工作目录的 joins.json。下面示例仅适用于原切点为 5300 毫秒且范围允许移到 5000 的情况。

```json
[
  {
    "at_ms":5300,
    "move_to_ms":5000,
    "ending":"她把灰包背好，右手握住肩带，抬眼望向画右。",
    "view":"侧面近景。",
    "pose":"她站在画左，右手握着肩带。",
    "gaze":"目光投向画右。",
    "prop":"灰包背在右肩。",
    "motion":"风把发丝吹向右侧。"
  }
]
```

at_ms 指向原镜头边界。仅改文字可省略 move_to_ms，仅移动切点可只给两个时间。ending 替换前镜收势。view、pose、gaze、prop、motion 共同替换下一镜的 scene，必须成套提供，按顺序拼接，自带标点。空镜用机位、景物位置、视线引导和环境运动。不得写对上一镜的依赖。核对收势与开场是否一致，脚本能检查显式状态和字段，无法理解所有文字中的空间关系。原计划保持不变。

```sh
python scripts/cut_review.py song.mp3 work work/plan.json work/review --profile work/common.json --joins work/joins.json --player
```

draft.json 是改稿。review 表示可读回评审，检查 warnings 及每个开场。--player 在各可用目录中生成分镜试听页、WAV、时间表与有可用行时的字幕。每条提示词独立从零开始，时间表以交付音频为准。

## 3. 可剪辑时的备选

```sh
python scripts/cut_review.py song.mp3 work work/mv.json work/trim --profile work/common.json --fixed 10000 --tail-hold "镜头静止。" --pad-to-ms 10000 --player
```

- 短片仅尾段不足，其余固定切点均对齐时，可只加 --tail-hold。按最终画面写停留指令。输出在 fixed-毫秒 目录，trim_required 表示仍须剪辑。每条多余的时间只写可见的静止或自然延续，不能在里面增加关键动作。
- 额外使用 --pad-to-ms 可在 trim-毫秒 目录按独立片段补足画面。先在现有边界按上限分组，再为每条短于目标的提示词补写停留，复查字符限制。不会打断长于目标的单镜，无法分组时返回 revise。
- 对照裁尾时间表，只取每条从头开始的 keep_ms，裁掉 trim_ms。generated_ms 表示生成时长，duration_ms 和播放进度按保留时长。trim_total_ms 是所有片段多余画面的总量。剪辑时以时间表累计终点对齐实际帧率，避免逐条独立舍入造成漂移。音频和字幕不加长。复制正文不含任何剪辑说明。

## 4. 需要按帧剪辑时

```sh
python scripts/frame_table.py delivery/裁尾时间表.csv delivery/逐帧核对.csv
python scripts/frame_table.py delivery/分段时间表.csv delivery/逐帧核对-NTSC.csv --fps 24000/1001 --fps 30000/1001
```

传入任一交付时间表。默认列出 24、25、30 fps，指定 --fps 后只列出所选帧率。时间线从零帧开始，包含起始帧，不含终止帧。每个累计终点取最近的整数帧，正好半帧时向后取整。相邻终点之差为本条从头保留的帧数。筛选与剪辑工程一致的帧率后使用，勿合并多种帧率的行。

预计裁尾和预计缺帧按标称时长计算。弹性时长逐条生成时，累计终点取整可能要求某条多保留一帧。拿到视频后先查实际可用帧数。缺帧时标注待处理位置，未经确认不补帧、不改音频或已确认的动作。可变帧率素材须先确认剪辑时间基准。
