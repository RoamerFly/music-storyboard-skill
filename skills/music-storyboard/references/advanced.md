# 可选工作资料

## 试听和逐镜版

运行 `python scripts/direct.py "work" --reference "actor.jpg" --soundtrack "成品/歌名-角色名-15秒/配乐.wav"`。图片和等长 PCM WAV 均可省略。工作目录内生成 listen.html、prompts.md、full-prompt.txt 和 timeline.json。--split 仅在需要逐镜剪辑参考时使用。试听页嵌入音乐、歌词和所选图片，留在本地。

## 可选云端分析

仅当用户选择百炼北京区并授权发送分析数据、选段音频和指定媒体时运行。调用可能计费。这是分析接口，视频生成端仍只使用纯视觉提示词和用户指定的参考图。只从环境读取 DASHSCOPE_WORKSPACE_ID 和 DASHSCOPE_API_KEY，不输出密钥。图片和视频都可选，每个媒体最多 740 万字节，视频会发送整个文件。

```powershell
python scripts/direct.py "work" --send-qwen --image "actor.png" --video "style.mp4"
```

审阅 work/qwen-plan.json。检查时间和图片一致性，清理一切依赖声音的指令。将审核结果保存到工作目录的 plan.json，或给 deliver.py 传 --plan "work/qwen-plan.json"。格式错误优先在本地修正，不重复付费调用。网络失败时说明限制，继续处理本地材料。
