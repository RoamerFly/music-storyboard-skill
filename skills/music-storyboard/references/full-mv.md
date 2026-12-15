# 整曲编排与交付

## 先听全曲

用户提供音频和创作要求。由助手按要求决定镜头、段落和变化，脚本负责计时、检查和打包。只想选高潮时沿用短片流程。以下用 Python 3.10+ 和 FFmpeg，路径相对技能目录展示，实际把素材和工作目录放在技能目录外。

```sh
python scripts/full_mv.py song.mp3 work --init --fps 24
```

从第一条音轨完整解码，记录样本数、采样率、毫秒时长和文件摘要到 work/full-score.json。只初始化一次，换录音另开目录。预留完整 PCM WAV 的临时空间。用[整曲上下文](context.md)找强弱、相似段落和留白，复听转折。按[歌词校对](lyrics.md)核对版本，把 work/lyrics-review.json 的 source、source_start_ms、duration_ms 从 full-score.json 复制。每行 ms 和可选 end_ms 为原曲绝对毫秒。跨镜的一行只写一次。留白前明确写结束时间，避免字幕延续到间奏。没有可靠时间不要生成空字幕，也不要把听校稿标成官方时间轴。

## 编写 work/mv.json

下面以 12 秒素材演示两个乐段。长曲按同样方式追加，写全前奏、间奏和尾声。每个乐段的 start 是原曲绝对毫秒，从零严格递增，以次段起点或曲尾为终点。镜头 start 和事件 ms 都相对**所属乐段的起点**，同段第二镜的事件不重新归零。每个事件写落点前要完成的可见动作，ending 写最后一段收势。脚本会按导出的 TXT 重新计时。

```json
{
  "title":"归途",
  "arc":"两次经过同一个路口，第二次终于停下。",
  "lock":"9:16竖屏，水彩动画。河岸在画左。",
  "reference_images":1,
  "characters":{"旅人":{"appearance":"旅人黑色短发。","default":"夏","outfits":{"夏":"穿白衫。","冬":"穿蓝袄。"}}},
  "sections":[
    {"name":"路过","start":0,"cast":["旅人"],"setting":"晴天，红色路牌在画右。",
     "shots":[{"start":0,"name":"出发","why":"起句向前推进","scene":"侧面全身，旅人背着灰包站在路牌前。",
       "events":[{"ms":3600,"action":"他向右走过路牌。"}],"ending":"背影走远。","out_state":{"背包":"背着"}}]},
    {"name":"回到路口","start":6000,"cast":["旅人"],"setting":"薄雪覆盖路面，红色路牌在画右。",
     "repeat_of":"路过","variation":"同一构图，由经过改成停步。","wardrobe":{"旅人":"冬"},"transition":"半年后",
     "shots":[{"start":0,"name":"驻足","why":"重现时改变去向","scene":"侧面全身，旅人背着灰包从画左走近。",
       "in_state":{"背包":"背着"},"events":[{"ms":3000,"action":"他停在路牌前。"}],"ending":"他转头看向河岸。"}]}
  ]
}
```

- **出镜名单**　每条提示词共用所属乐段的 cast。换人或改为空镜时另开一段。空镜用 `"cast":[], "reference_images":0`，全局 lock 只放共同画面要求。多人镜头里用外观和位置明确区分各人，在动作中写清谁做什么。无造型变化可省略 outfits、default。
- **连续性**　wardrobe 选择已登记的造型，跨空镜保留。换装需写 transition。每镜 in_state 与上次已知状态比对，out_state 更新状态。跨时空跳转需显式写 `"reset":["背包"]` 和 transition。检查只覆盖已声明的属性，仍须读回正文核对手势、左右方向和道具去向。
- **重复段**　repeat_of 指向前面出现的唯一乐段名，variation 记录变化。按用户需求保留标志动作或改换视角、进退方向、道具归属和结果。脚本提示动作文字完全相同的复现，是否刻意重复由助手判断。明确要唱歌时参照[歌手镜头](performance.md)用 role 标记 singer，正文用可见的唇形与表情。why 和 variation 留在工作目录。

## 先预检再交付

可选 profile.json 示例如下。仅在用户或目标工具有明确限制时设置对应项。未给限制默认每个乐段合成一条。

```json
{"max_clip_ms":10000,"max_shots":1,"max_images":1,"max_chars":260,"max_events":3,"aspect_ratio":"9:16"}
```

```sh
python scripts/full_mv.py song.mp3 work --profile profile.json --check-only
python scripts/full_mv.py song.mp3 work --profile profile.json --out delivery --player
```

可用 --plan 指定另一个计划。预检逐条检查时长、镜数、字数、动作数、画幅和已声明的参考图数。只在完整镜头间分组，不跨乐段。固定规格用 allowed_ms 数组，例如 [5000,10000]。无解时检查报错的乐段与原曲位置，调整镜头边界，复核保留的动作时刻。原曲总长无法整除固定时长时说明差额，与用户确定尾段方案，勿擅自裁尾、加速或补静音。

读回 parts 和 warnings，核实首尾完整、字幕不越界、空镜不夹带角色、每条提示词独立可用。交付到新目录，包含编号 TXT、配乐.wav、分段时间表.csv，有已定位唱词时另附歌词字幕.srt。可选 --player 导出分镜试听.html，与 WAV 同目录打开。页面含提示词和字幕副本，随个人素材一起保存在本地。点击复制只取当前 TXT，浏览器限制剪贴板时会选中文本。改稿后重新导出，避免页面与文件不一致。
