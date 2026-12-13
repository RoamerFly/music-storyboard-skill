# 从回片找动作、表情和运镜

用户要求回片理解、修正动作或核查歌唱时使用。普通节奏混剪不必跑完整流程。确认素材是否允许剪入，沿用[音乐混剪](montage.md)的编号、切点、主唱和禁用范围。每个样片中原曲时间、成片时间和各自的素材时间单独记录。

## 1. 看画面

按实际选择的成片帧率生成候选。下面两条命令先看全片，再对第 2 条素材 1.1 至 1.6 秒细查。精查命令也保留全片概览。脚本需要支持 drawtext 的 FFmpeg 和可用字体。

```bash
python scripts/event_index.py singer.mp4 story.mp4 --fps 24 --out work/overview
python scripts/event_index.py singer.mp4 story.mp4 --fps 24 --detail 2:1100:1600 --out work/detail
```

每次读取实际返回目录的 index.json 与 JPG，重复运行会另存版本。CLI 可重复给出 `--detail 素材编号:开始毫秒:结束毫秒`，区间左闭右开。图页从左至右，每行五格，标签为从 0 开始的输出采样帧号和素材内秒数。每秒固定取样并保留末帧，另按相邻帧全局和局部变化自适应选峰，附峰前一帧组中的参考画面。低对比动作、持续平移和缓慢亮度变化可能没有峰值。请看覆盖帧，再对关键窗口逐帧细查。源帧率低于输出帧率会出现重复画面，快动作可能落在采样点之间。

## 2. 由宿主确认语义

结合用户意图查看动作前、中、后帧。在最新索引目录写 UTF-8 的 events.json，示例如下。帧号须来自该索引，按真实证据替换示例。

```json
[
  {"id":2,"kind":"action","name":"指尖碰到玻璃","status":"confirmed","frame":33,"ms":3500},
  {"id":1,"kind":"expression","name":"主唱抬眼","status":"confirmed","frame":24},
  {"id":2,"kind":"camera","name":"推近到车窗","status":"ambiguous","note":"被前景人物遮住"},
  {"id":2,"kind":"scene","name":"站台灯熄灭","status":"missing"}
]
```

- 类别用 action、expression、camera、scene。确认的是可指认的画面状态。把拍摄要求与实际观察分开，不能假设模型执行了全部动作。缺失或有歧义仅记录，标为必用时先解决缺口，不能悄悄忽略。
- confirmed 带 frame。无目标时只记录。要定位到成片时指定整数 ms，或用 `"word":"转身","occurrence":2` 配合 `--words`，含义同[区域检测](visual-review.md)。有目标的主唱事件必须在已锁定的演唱范围内，不能靠移动主唱来凑剧情。
- 同一事件帧不要重复标注。索引与传入视频顺序、文件名、内容摘要及采样帧率须一致。改了素材就重新审看。帧号约束实际剪辑，素材范围、表演时钟、手工锚点仍生效。避免给同一动作重复设置区域检测和事件锚点。

## 3. 编排并复核

示例用 8 秒音乐，主唱占 0–2 秒和 5–8 秒，剧情占 2–5 秒。若接触画面在第 33 帧，想把它放在 3.5 秒，还需留足动作之前的素材。可将首个自由切点调至 2.25 秒，同时修改主唱范围。下方按此可行值演示，素材还需满足其余时长条件。

```json
{"singers":[{"id":1,"offset_ms":0,"ranges":[[0,2250],[5000,8000]],"mouth_roi":[0.4,0.4,0.6,0.55]}]}
```

```bash
python scripts/montage.py song.wav singer.mp4 story.mp4 --guide work/guide.json --events work/detail --cuts 2250,5000 --length 8000 --fps 24 --size 360x640 --out build/cut
```

可先用 --plan-only。检查 timeline.json 的 observations、warnings 和剪入范围。渲染后，脚本在同镜头内比较目标附近与原片确认帧的 RGB 差异，忽略底部常见字幕带。目标区域被裁掉、被叠字覆盖、长期静止或变化太小会影响匹配。缺乏唯一画面、证据帧在剪入范围外或偏差超过一帧时保留 review。已匹配只说明成片画面接近原片确认帧。查看动作核验图片和动作复核.html，单独说明语义歧义及字头误差。

## 4. 二次元演唱疑点

适用于正面、浅色面部、嘴部轮廓较深且可限定稳定区域的卡通人物。先看完整推拉过程中嘴部位置，给下唇留出余量，避开眼睛、话筒和衣领。mouth_roi 采用输出构图归一化左、上、右、下。侧脸、遮挡、暗色脸部和大幅移动时优先人工复核。

用[人声分离](vocals.md)对应的整段 WAV 和已校验的干声。混剪时将上例的 song.wav 换成已裁好的配乐，使用 --full 替代 --length，增加 `--check-vocals work/stems`。只检查带 mouth_roi 的主唱镜头。也能单独检查与配乐等长、零点一致的完整主唱片。

```bash
python scripts/vocal_review.py singer.mp4 master.wav --stems-dir work/stems --roi 0.4 0.4 0.6 0.55 --fps 24 --out work/vocals.json
```

脚本用深色连通区域的相对高度近似嘴部开合，用人声短时能量近似发声强弱。在 ±0.5 秒内尝试估算固定时差。正 lag_ms 表示画面开合偏晚。有效帧不足、变化弱或相关峰不可靠时不报位移。报告里的候选不会自动改变时间线。固有辅音、呼吸、干声残留和检测框截断都可能触发疑点。到动作复核页逐段听看，演唱复核.json 保留每段的开合序列、干声强度、可判读帧数与疑点。不要把这些值当成音素识别结果或重绘依据。
