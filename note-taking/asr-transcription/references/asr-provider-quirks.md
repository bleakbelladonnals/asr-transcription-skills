# ASR 云 API 平台坑位全记录（2026-08 实测）

> 本文件是本会话（飞书录音豆 vs 钉钉录音卡 vs 三家 API 横向对比）踩坑实录。
> 原则：**调任何模型前先验证可用性**——模型会下线、接口会改版，官方文档/API 模型列表 > 教程里的旧示例。

## 通用预处理（所有平台共用）
```bash
# 归一化 + 切段（16kHz 单声道 mp3，规避 OGG 兼容坑和请求体大小限制）
ffmpeg -ss {start} -t {seg_sec} -i in.{mp3,ogg,...} -ac 1 -ar 16000 -b:a 64k -y seg.mp3
```
- 15 分钟 64kbps ≈ 7.2MB（base64 ≈ 9.6MB）→ OpenAI/火山 25MB 内 OK，百炼兼容模式超限
- 百炼 SDK 方式 6 分钟/段最稳（≈2.9MB）

## Gemini（generativelanguage.googleapis.com）
- 端点：`POST /v1beta/models/{model}:generateContent?key={KEY}`
- body：`{"contents":[{"parts":[{"inline_data":{"mime_type":"audio/mpeg","data":"<base64>"}},{"text":"<逐字转写 prompt>"}]}],"generationConfig":{"temperature":0}}`
- 提取：`candidates[0].content.parts[].text`
- **模型时效（本会话教训）**：`gemini-2.5-flash` 对 2026 年新注册用户返回：
  `404 {"error":{"code":404,"message":"This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use ..."}}`
  实测 `gemini-3.6-flash` 可用（2026-08 模型列表中还有 3.5-flash、3.1-flash-lite、3-flash-preview、2.5-pro 等）
- 验证可用模型：`GET /v1beta/models?key={KEY}`（无需付费，200 即 key 有效）
- 免费层：RPM~10 / TPM~25 万 / RPD~250（2025 口径；2026 以 aistudio.google.com/rate-limit 登录页为准）；15 分钟音频 ≈ 2.4 万 token
- 质量：中文流利、语义保真高、无幻觉；英文术语偶错（anthropic→"Dart"）；对低质量 OGG 音频鲁棒性明显下降（MP3 全对 vs OGG 7对8错）
- 免费层 429 时等 20s×(attempt+1) 重试

## 阿里云百炼（DashScope，model: qwen3-asr-flash 等）
- **坑 1：OpenAI 兼容模式只收公网 URL**。`/compatible-mode/v1/chat/completions` + `input_audio.data` 传纯 base64：
  `400 {"error":{"message":"<400> InternalError.Algo.InvalidParameter: The provided URL does not appear to be valid..."}}`
  传 data URL（`data:audio/mpeg;base64,...`）：
  `400 "The dedicated task 'asr' corresponding to the current service does not support this input."`
- **坑 2：兼容模式请求体上限 6,291,456 字节（6.29MB）**：15 分钟段 base64 必超。缩小分段也绕不开 URL-only 问题。
- **✅ 正解：dashscope SDK 本地文件自动上传**
  ```python
  import dashscope
  dashscope.api_key = open('bailian_key.txt').read().strip()
  resp = dashscope.MultiModalConversation.call(
      model='qwen3-asr-flash',
      messages=[{'role': 'user', 'content': [{'audio': '/path/local.mp3'}]}],  # 本地路径，SDK 自动上传
      result_format='message',
      asr_options={'enable_itn': True},   # False 时数字转中文："35%"→"百分之三十五"
  )
  text = resp.output.choices[0].message.content[0].text
  ```
  运行：`uv run --with dashscope python3 bailian_sdk_transcribe.py ...`（uv 在 ~/.hermes/bin/uv）
- key 格式：新版 `sk-ws-` 开头（workspace key），dashscope 兼容端点接受（能返回业务错误而非鉴权错误即有效）
- 模型族：`qwen3-asr-flash`（同步，OpenAI 兼容）/ `qwen3-asr-flash-filetrans`（异步，支持 12h/2GB，但 input 仍是 `file_urls` 公网 URL）/ Paraformer / Fun-ASR
- 文档：help.aliyun.com/zh/model-studio/non-realtime-speech-recognition-user-guide（2026-07 更新，含各模型调用 tab）

## 火山方舟（ark.cn-beijing.volces.com/api/v3）
- **坑：模型未开通**。`chat/completions` 调用未开通的模型：
  `404 {"error":{"code":"ModelNotOpen","message":"Your account {id} has not activated the model {model}. Please activate the model service in the Ark Console..."}}`
  → 控制台 console.volcengine.com/ark → **开通管理** → 开通目标模型后再调
- 方式：`/v3/chat/completions` 或 `/v3/responses`，content 里 `{"type":"input_audio","input_audio":{"data":"<base64>","format":"mp3"}}`
- 限制：base64/URL 25MB、120 分钟；Files API（仅 Responses API）512MB
- 文档示例模型：`doubao-seed-2-0-lite-260428`（音频理解）；2026 年有更新型号，**以控制台"开通管理"里能开通的为准**
- 免费层：新用户送 token（控制台可查）；72 分钟音频 ≈ 11.5 万 token/次

## OpenAI（audio/transcriptions）
- 模型线（2026-08 文档）：`gpt-transcribe`（官方推荐通用）/ `gpt-4o-transcribe` / `gpt-4o-mini-transcribe`（$0.6/h 性价比）/ `gpt-4o-transcribe-diarize`（说话人分离，输出 diarized_json）/ `whisper-1`（翻译）
- 文件 ≤25MB；长音频切段
- 国内中转站：**多数只转 chat 接口**，audio 端点 404。new-api 底座官方支持 create-transcription（docs.newapi.pro 有 Audio Interface 文档），实际是否支持取决于站长配置。OpenRouter 无 transcribe 模型（仅 gpt-audio 对话模型）。用锚点句验证中转站是否偷换模型。

## 硬件/产品导出格式差异（对比时必读）
| 来源 | 导出物 | 处理 |
|---|---|---|
| 钉钉听记 | SRT，文本行带 `HH:MM:SS,mmm` 前缀（用户可选导出选项，非 bug） | 正则 `^\d{2}:\d{2}:\d{2},\d{3}\s*` 清洗 |
| 飞书妙记 | 标准 SRT | 直接用 |
| 通义听悟免费版 | "SRT" 实为**纯文本无时间戳** | 只能按空行分段，无法做字幕/时间轴 |
| 讯飞听见 | 不支持 OGG；普通会员不能上传文件转写 | 产品限制，可能直接出局 |

## ffmpeg 音频质量客观测量
```bash
ffprobe -v quiet -show_format -show_streams in | grep -E "duration|bit_rate|sample_rate|channels|codec_name"
ffmpeg -i in -af ebur128 -f null - 2>&1 | grep -A8 Summary      # 响度 LUFS / 动态范围 LRA
ffmpeg -i in -af astats -f null - 2>&1 | grep -E "RMS level|Peak level|DC offset"  # Peak>0dB=削波风险
ffmpeg -i in -af silencedetect=noise=-38dB:d=2.5 -f null - 2>&1 | grep silence     # 检不出静音=AGC抬底噪
ffmpeg -i in -af astats -f null - 2>&1 | grep -E "Channel|RMS level"               # 双声道 RMS 几乎相同=同源非真立体声
```
判读经验：响度 -27~-30 LUFS 正常；LRA 14 vs 8 = 前者保留自然动态后者强压缩；静音段存在=信号干净。

## 多段录音时间轴陷阱
同期录音的时间戳不可直接对齐（启动时间差/智能暂停导致漂移，实测前段错位 4-17 分钟、60 分钟后对齐）。
用**内容锚点**对齐：搜独特短语在各自转写中的出现位置，再比内容。
