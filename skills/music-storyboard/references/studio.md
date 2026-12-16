# 四种模式与回片

由助手读用户的自然语言和素材，整理本地任务。用户无需填 JSON。每个项目只用一种模式。对同一段比较改编和复刻时分别建项目，保持相同音源、起点和时长。脚本在本地执行，无需模型密钥。理解画面、语义、角色行为和编写动作由宿主助手承担。

| 用户要什么 | mode | 输入和交付 |
|---|---|---|
| 只从歌出发 | music | audio 必填，可从视频取音轨。读节奏、分句或用户指定的情绪，写原创 plan。 |
| 模仿 MV，人物、情境或道具可变 | adapt | reference 必填，允许合并原镜、换道具、改动作，保留 source_ids。 |
| 保留 MV 的动作顺序和切点 | match | reference 必填，按帧审看，逐镜锁定时长、方向与主要动作。 |
| 重新剪已有视频 | montage | audio 和 footage 必填，后者至少两个获准剪入的视频。 |

## 1　准备

先按 SKILL.md 的选段流程试听和核对歌词。原片仅作参考时绝不拿去混剪。需要动作复刻时保留原片的相对镜头时长。混剪仅按鼓点时跳过查词。整曲或超过 180 秒的素材按乐段处理，见 [整曲流程](full-mv.md)。

将任务写成 job.json。文件路径相对该 JSON，命令里的路径相对执行目录。下例同时取同一 MV 的音轨和画面。

```json
{
  "mode":"adapt", "brief":"保留亮相和转身，改成两个家人在厨房准备早餐。",
  "reference":"input.mp4", "start_ms":12000, "duration_ms":15000,
  "fps":30, "cast":"cast.json"
}
```

`start_ms` 省略时从零开始，先按要求筛选高潮再填写。默认 15000 毫秒、24 fps。使用独立配乐时加 audio，画面另起时写 reference_start_ms。可附 lrc 与 images 数组。参考图顺序是角色库有图条目在前、images 在后。脚本会导出文件名和摘要。MV 模式另需 NumPy、Pillow。基础依赖为 Python 3.10+、FFmpeg 和 ffprobe。

```sh
python scripts/studio.py init job.json work
```

每次使用新的工作目录。分析后按 [歌词校对](lyrics.md) 给 work 添加 lyrics-review.json。低频等选点继续用 direction.py。项目中的绝对路径、字幕、画面和试听文件仅留本地。

## 2　审片与角色库

MV 模式生成 work/index.json、frames/reference.mp4、按镜号和片内帧号命名的关键帧及 observations.json。解码按项目帧率重采样。每镜保留开场、中段、最大画面变化、收尾的去重帧。切点取相邻画面灰度变化，略去常见角标和字幕区域。threshold 默认 32。快速运动、闪光和渐变可能误判。用画面分块位移估计运镜候选，观察人物相对背景的变化，分开记录主体移动和镜头移动。无法辨认时复看代理前后帧，勿按文件名或峰值猜动作。

审看 auto_cuts 后可在 job 中写 `"cut_frames":[45,123]` 重建新项目。帧号从选段零点开始，左闭右开，不含首尾，空数组表示单镜。复刻锁定审过的索引。变帧率或非整数帧率素材请说明使用的整数时间网格。

角色库可以跨歌曲复用。以下为 cast.json 的例子，image 可省略。关系方向为 from 是 to 的哪位亲属。

```json
{
  "lead":"小禾",
  "people":[
    {"id":"小禾","look":"圆手、黄色围巾","can":["托举","套环"]},
    {"id":"阿青","look":"高个子，蓝色外套","can":["分指","托举"]}
  ],
  "relationships":[{"from":"阿青","to":"小禾","relation":"姐姐"}]
}
```

先根据参考图及用户描述确定角色能做的动作。无明示关系不要擅自添加亲属设定。需要自动分配时，动作使用 `{actor}`。优先满足指定角色或 relation 对主角的关系，再按主角优先和角色顺序匹配 can。每人先试原动作，再依次试助手编写的备选方案。要求分指且不允许改动作时可分配给能分指的角色。指定主角且没有可行方案时报告冲突。省略角色库可直接写完整视觉动作。

## 3　编写及导出

music 和 adapt 使用 SKILL.md 的 plan 格式。adapt 每镜增加 source_ids，记录引用的原片镜号，允许多个来源。以下为一镜示例。时间均相对选段，ms 是动作完成时刻。视觉正文里不出现音轨、歌词或分析说明。

```json
{
  "title":"早餐","arc":"从小心试探到得意展示","lock":"清晨，固定横屏中景。",
  "shots":[{"start":0,"name":"举高","source_ids":[1],"scene":"小禾在餐桌前，面前一碗面。",
    "why":"保留举起后停住的轮廓，换成适合小手的道具。",
    "events":[{"ms":1800,"actor":"auto","requires":["分指"],"action":"{actor}用细筷夹起面条。",
      "alternatives":[{"requires":["套环"],"action":"{actor}把圆手套进连体筷圆环，举起一根面条。"}]}],
    "ending":"面条缓缓滑回碗里。"}]
}
```

match 使用下列结构。逐行填写 observations.json，放到 observations 字段。id 为原镜号，beat_frame 是亲眼复核的片内动作完成帧。原片动作和方向写入 action 与 direction，机位与景别写入 camera。允许换人物，禁止自动备选动作。没有角色库时去掉 actor 并把人物写入动作。精确复刻需要运动参考或姿态控制与回片验证，文字只能约束计划。

```json
{
  "title":"回望","arc":"从侧身到正面","lock":"阳光下的厨房，横屏。",
  "observations":[{"id":1,"camera":"固定近景","direction":"从画右转向画左",
    "beat_frame":18,"actor":"小禾","action":"{actor}越肩回头，目光停在窗边。"}]
}
```

```sh
python scripts/studio.py compile work story.json package --lengths 5000,10000
python scripts/studio.py review work package other-package --out review.json
```

--lengths 仅按用户模型填写。每镜选可容纳的最短生成长度，剪辑保持原帧数。时长不足则提示具体镜号。低于 400 ms 的镜头单独复查，给足生成时长后从回片找动作入点。package 中有整段纯视觉提示词、逐镜生成提示词、原选段 WAV、可用的 SRT、计划和 takes.json。检查分镜中角色身份、机位、收势、动作密度与镜间关系。用户只要提示词时到此停止，工作 JSON 不必混入用户的简洁交付目录。

review 比较同一录音同一选段下的多个方案。查看 plans 的错误、pairs 的重复提示与 directors 的逐镜问题，结合用户意图推荐版本。规则可能把同框成人的分指动作误报为圆手冲突。复看该镜角色，改稿写新文件，再次编译和比较。

## 4　导入回片

已获得可用回片并获准剪辑时，将每个回片按 takes.json 编为 001.mp4、002.mp4 等，放入独立 takes 目录。不要复用参考 MV、分析代理或其转码文件。默认从零裁尾。可在 takes/offsets.json 指定入点、实测动作时间或可测画面条件，三者互斥。若提供 sha256 会检查文件摘要。

```json
{
  "001.mp4":{"in_ms":350},
  "002.mp4":{"event":1,"observed_ms":2200},
  "003.mp4":{"event":1,"detect":{"roi":[0.2,0.1,0.8,0.7],"edge":"enter",
    "threshold":0.5,"rgb":[[210,210,210],[255,255,255]],"window_ms":[400,3600]}}
}
```

event 从 1 起，指该镜第几个动作。observed_ms 是动作在回片内的位置。detect 在[可见区域](visual-review.md)寻找唯一变化，匹配后移动入点并在成片复测，使用合成画幅下的归一化区域。颜色或运动信号不等同于完整语义。没有可信区域时由助手看帧给出实测时间。多义、缺片、越界见输出旁的 review 目录内 failures.json，只修相应镜。已检测动作在成片偏差超过一帧时查看 timeline.json 中的 events 和 warnings。演唱优先按[表演校时](performance.md)处理。

```sh
python scripts/studio.py assemble work package takes film --size 1280x720 --editor --draft
python scripts/studio.py assemble work package takes revision --size 1280x720 --edits 修改单.json
```

默认按原比例完整放入画框，移除回片声音。--editor 生成本地时间线，逐帧滑移未锁定入点，导出修改单后重新合成。--draft 需可导入 pyJianYingDraft。草稿依赖本机的原始素材路径，保留工程目录和源文件。程序可检查轨道和时间边界，实际导入效果请在相应版本剪映中检查。

## 5　用现有素材直接混剪

任务写成 `{"mode":"montage","audio":"song.wav","brief":"只看低频，少切镜","footage":["a.mp4","b.mp4"]}`，执行 init 后使用以下命令。--mode 等混剪参数参见[混剪指南](montage.md)。音源、范围、帧率和素材绑定来自任务，歌词审核取工作目录。

```sh
python scripts/studio.py mix work film --mode drums --min-shot 800 --editor --draft
```

主音乐来自视频时，草稿使用独立的草稿配乐.wav，保留在结果目录。只检查时间线时用 --plan-only 并省略 --editor 和 --draft。
