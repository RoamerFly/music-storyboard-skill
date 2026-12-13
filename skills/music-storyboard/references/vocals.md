# 人声分离与中文逐字高亮

只在用户要提取人声、按分离鼓组卡点、对口型干轨或逐字字幕时启用。保持音源和模型在本地。纯节奏混剪不需要对齐歌词。普通逐行 SRT 沿用原流程。

## 准备

- 先裁好同一版配乐 WAV。使用 deliver.py 导出的原始质量文件。对齐时还需其对应工程中的 score.json、excerpt.wav 及已核对的唱词行，见[歌词校对](lyrics.md)。保留真实换气间隙，只有句首的 LRC 不能证明末字唱到何时。
- 分轨用能导入 NumPy、PyTorch、torchaudio 的 Python，以及用户本机的 hdemucs_high_trained.pt。对齐另外用 ONNX Runtime、带前端元数据的 SenseVoice CTC ONNX（LFR 7/6，输入 x、x_length、language、text_norm）和配套 tokens.txt。只读已知来源的权重。优先用已有解释器，不修改其他项目的环境。
- 这些命令在 Skill 目录示意，执行时替换成绝对路径。CPU 默认 4 线程，可以加 --threads 选线程数。普通混剪和分镜不导入这些可选依赖。没有可用模型时继续做可用的行级字幕和混剪，说明逐字或分轨未完成。

## 分离

```powershell
python scripts/stems.py "成品/配乐.wav" --weights "models/hdemucs_high_trained.pt" --drums --out "work/stems"
```

得到 44.1 kHz 双声道的人声.wav、伴奏.wav、可选鼓组.wav 和 stems.json。伴奏是混音减去估计人声，已经包含鼓组，不能再叠加一遍鼓。若峰值过高，两条主轨会应用相同的衰减。保持目录完整，后续会检查源文件及各轨摘要。同名输出自动另存版本，后续参数用命令实际返回的目录。

- 对口型时先试听起唱、换气、长音和重鼓。合成音色、和声或混响可能分错。分离人声与混音的 RMS 比低于 3% 会提示复听并停止自动传递人声。该阈值只检查异常弱轨，不能证明其余音轨干净。
- 歌手分镜再次运行原来的 deliver.py 命令并加 `--stems-dir work/stems`，保持选段和淡化参数一致。演唱镜头目录会多出 shot-XX-vocals.wav。把它作为[口型后期](performance.md)的 --vocals，shot-XX.wav 仍是成片原声。
- 按鼓组切镜时，给 montage.py 提供已裁好的配乐 WAV，加 `--full --mode drums --stems-dir work/stems`。只有检测切点使用鼓组轨，导出保留完整混音。

## 中文逐字校时

```powershell
python scripts/align_lyrics.py "成品/配乐.wav" work --model "models/model.int8.onnx" --tokens "models/tokens.txt" --stems-dir work/stems --out work/timing
```

会比较配乐与工程试听片段。时长或波形不一致时检查版本与原曲起点。逐字模式只支持词表内的中文汉字和标点，单次 0.5–180 秒。歌词包含其他字符时保留原文和行级字幕，不要擅自删字以通过校验。

省略 --stems-dir 就只跑混音。传入后用同一份已校对歌词分别约束混音、人声的识别路径，每句整条选取模型首选不符数较少、分数差较小的结果。歌词文字不会被识别结果改写。仅已听辨确认首字时才传 `--lock-lines`，将每行首字固定在人工句首。不要直接拿带提前量的滚动字幕当首字时刻。

输出 words.json 和逐字字幕.ass。words.json 的 ms 为片内起点，mix_ms 和 vocal_ms 保留对应模型的原始候选。60 毫秒是模型帧间隔，实际误差可能更大。高亮使用当前字到下一字之间的时间，末字到行末。它只控制字幕显示，不能当成音素边界或嘴型参数。

检查 issues，优先复听 weak（非模型首选）、disagreement（两路相差至少 120 ms）、line_start（首字偏离行首至少 180 ms）、crowded（相邻起点不足 100 ms）。长拖腔、叠唱、间奏和反复段落也需复核。把需要调整的 words[].ms 写入副本，保留原候选。不要编造缺失时刻。无可靠解时改用逐行字幕。

```powershell
python scripts/karaoke.py work/timing/words.json --listen "成品/配乐.wav" --stems-dir work/stems --out work/timing/逐字校时.html
python scripts/karaoke.py work/timing/words.json --size 1920x1080 --out work/横屏.ass
python scripts/montage.py "成品/配乐.wav" a.mp4 b.mp4 --full --words work/timing/words.json --burn-lyrics --out 成品/高亮版
```

需要人工校时时，给出离线逐字校时页。点击橙色字试听，可切换原混音和分离人声、放慢播放、微调和确认。没有分轨时省略页面命令中的 --stems-dir。导出 words-reviewed.json 后，在生成 ASS 或混剪的命令中替换原 words.json。页面内嵌本地音频和歌词，禁止提交到公开仓库。

`--words` 与 `--stems-dir` 可叠加。已裁好的配乐从零开始，不重复传原曲起点或原曲 LRC。用 --words 可直接复用行时间。只要求独立字幕时不要加 --burn-lyrics。按原曲时间选段的旧工程保留作对齐输入，不要当成已经归零的混剪工程再次传给 --review。
