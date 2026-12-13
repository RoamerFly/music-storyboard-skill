# 本地制作、串烧与可编辑工程

按用户需要选择以下流程。可用 Python 3.11 与 FFmpeg、ffprobe。可选依赖安装在工作区虚拟环境，调用脚本时使用该环境的解释器。素材和输出使用绝对路径。所有演唱校验、剪辑及草稿读写在本地进行。

## 一、用本机 ComfyUI 排队

只执行用户指定、已审看的本机工作流。先把需要的素材放进 ComfyUI 的 input 目录。每个镜头使用一个已填好视觉提示词、输入文件名、尺寸、帧数与种子的 API 格式 JSON。它应有且只有一个 SaveVideo。当前支持常用本地 H3 节点和基础测试节点，允许列表见 `comfy_local.py`。不接受任意外部节点、收费节点或远程队列。只提交需要生成的镜头。若模型只接受图片和文字，提示词照旧只写视觉动作，成片另配原曲。

```powershell
python scripts/comfy_local.py singer.json story.json --root "ComfyUI/output" --work work/queue --port 8188 --min-ms 15000 --index-fps 24 --timeout 3600
```

- 仅访问本机回环地址。按照传入顺序串行提交，输出前缀自动隔离，核对队列目录的 queue.json、任务编号、时长和解码。全部通过后可直接按[语义回片流程](event-index.md)查看 frames 目录。
- 超时或连接中断时用同一工作目录和相同参数续查。已通过的输出会核对摘要。若请求是否成功未知，先查历史与实际文件，不盲目重投。修改工作流或重排镜头要新建工作目录。
- 默认不重试。允许重生成时可设 `--retry 1` 或 2。只在任务已结束且文件缺失、解码失败、过短或运动量未达明确要求时重试该镜。RandomNoise 重新取种子。节点报错、模型不足和中断应先查原因。
- 动景可加 `--min-motion 0.01` 之类的阈值，0 表示关闭。用 10 Hz 低分辨率灰度帧的平均变化衡量运动，静止表演、停顿和空镜不要启用。仍需核查角色稳定性和剧情语义。

## 二、中文声韵母和局部试修

安装可选库 `python -m pip install numpy pypinyin`。要求同一首歌的已裁配乐、带来源校验的分轨、逐字记录和与当前视频匹配的[演唱复核报告](event-index.md)。单独分析主唱原片时先生成该原片的报告。混剪项目可直接用带 --check-vocals 的导出结果。

```powershell
python scripts/articulation.py take.mp4 master.wav words.json 演唱复核.json --stems-dir work/stems --out work/phones
```

声韵母复核.json 给出按中文文本推断的拼音、声母、韵母和人声低频能量持续上升的元音候选位置。多音字读错时可在对应 words 项写入经核实的无调小写拼音 pinyin，ü 用 v。标注 weak_audio、not_visible 和 review 的位置需结合实唱、字幕和画面复听。此方法依赖已有字头和文本，无法独立识别所有音素。对轻声、拖腔、变调和混响要特别谨慎。

经目视和复听确认后，需要局部试修时才增加 `--patch patch.json`。以下为格式示例，实际数值由助手结合素材确定。

```json
{"video_sha256":"从演唱复核报告读取","confirmed":true,"start_frame":41,"end_frame":44,"donor_offset":-2,"roi":[0.43,0.47,0.56,0.54]}
```

- 从 0 起算，结束帧不含。上例用第 39–41 帧嘴部覆盖第 41–43 帧。限定同一个稳定、恒定帧率的主唱镜头，必须保证区域、光照和头部姿态相近。最长一秒，偏移不超过 250 ms，羽化椭圆外的画面保持原构图，原音轨复制。只另存试修版，检查接缝、牙齿、整脸和前后帧，再听看是否更自然。
- 此操作利用原素材近邻帧，不会合成缺失嘴型。没有合适邻帧、头部大幅移动或嘴部遮挡时保留问题记录。若要重绘脸部，参见[单镜后期](performance.md)。

## 三、运动匹配和双锚点变速

在[混剪命令](montage.md)追加 `--motion-match`。脚本以 5 Hz 小画面估计平移方向、动静和亮度，选择相对连续的相邻画面，报告可能的反向或亮度跳变。保留硬切，不能推断视线或动作因果。强制素材与动作约束优先。

只有用户允许改变剧情速度时才加 `--retime`。同一个剧情镜头中有两个以上动作锚点时，按首末两点计算该镜头的恒定速度和入点。中间点必须与该速度一致。例子中成片 1 秒与 2 秒要看到素材中的 1.5 秒与 2.75 秒，所得速度为 1.25 倍。锚点要位于同一组切点内，且前后素材足够。

```json
{"anchors":[{"id":2,"ms":1000,"event_ms":1500},{"id":2,"ms":2000,"event_ms":2750}]}
```

速度范围 0.5 至 2 倍，主唱始终按原速，音频不变速。动作冲突、越界或逆序时调整自由镜头或补充素材。使用时间戳换算后按目标 fps 取样，慢速可能重复帧。核对 timeline.json 中的 speed、transition 与剪辑清单。

## 四、多曲接续和完整 MV

先选曲序、各段原始毫秒范围和接缝。把 UTF-8 数组写入曲单，素材路径相对曲单目录或使用绝对路径。省略 length_ms 时使用余下整段。首段不填 fade_ms，后续每段的 fade_ms 表示与前段的重叠毫秒，默认硬切。srt 是对应原曲时间的字幕。

```json
[
  {"audio":"first.wav","start_ms":12000,"length_ms":15000,"srt":"first.srt"},
  {"audio":"second.wav","length_ms":18000,"fade_ms":1000}
]
```

```powershell
python scripts/medley.py work/songs.json --out work/joined
python scripts/montage.py work/joined/串烧.wav a.mp4 b.mp4 c.mp4 --full --review work/joined --motion-match --out build/mv
```

曲单按 48 kHz 双声道时间基准拼接，线性交叉淡化。禁止三曲同时重叠，不自动做节拍拉伸或响度均衡。按重叠中点换行，截断字幕带 trimmed 标记。歌词来源需另外核验。核对采样点映射、原曲断句、过渡响度与人声重叠。整首单曲直接使用 --full，确保可用素材总时长和最长镜头都有余量。

## 五、时间线和剪映草稿

```powershell
python scripts/montage.py song.wav a.mp4 b.mp4 --full --cuts 2500,5000 --editor --draft --out build/edit
python scripts/montage.py song.wav a.mp4 b.mp4 --full --cuts 2500,5000 --editor --draft --edits 修改单.json --out build/revised
```

- --editor 导出时间线.html。点击镜头，拖动或逐帧调整自由素材入点，预览该镜。左窗是上一次渲染。主唱、动作锚点和没有余量的片段锁定。导出修改单后原命令保留音源、素材顺序、切点和参数，再加 --edits 重剪。自动检查文件摘要、计划、允许范围和复用。修改单用相对于初始方案的帧偏移保存。
- --draft 需要可选的 `python -m pip install pyJianYingDraft==0.3.1`。导出独立的剪映草稿目录，包含分段画面、静音的视频原声、主音乐和适用的普通文本字幕。逐字动画、片头特效和音频分轨不随草稿迁移。库回读轨道与时间范围。不同剪映版本仍须实机检查。脚本不写用户草稿库，不自动打开或覆盖已有项目。
- 时间线页和草稿引用原始素材的本机绝对路径，移动文件后需重新导出。交付前核对隐私与素材权限。只分享成片时不要附带项目、复核页和本地索引。
