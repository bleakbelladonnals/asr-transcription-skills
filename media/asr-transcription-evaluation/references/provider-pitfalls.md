# 平台坑位与修复记录（2026-08 实测）

## Gemini
- **模型生命周期**：`gemini-2.5-flash` 对 2026 年新注册用户返回 404 `This model models/gemini-2.5-flash is no longer available to new users`。用 `GET https://generativelanguage.googleapis.com/v1beta/models?key=KEY` 查实际可用模型。2026-08 可用：gemini-3.6-flash / gemini-3.5-flash / gemini-3.1-flash-lite / gemini-2.5-flash（老用户）/ gemini-2.5-pro。
- 调用：`POST /v1beta/models/{model}:generateContent?key={key}`，`contents[].parts[]` 里 `inline_data {mime_type, data(base64)}` + 逐字转写文本 prompt。
- 免费层配额：文档改版后只在登录后的 AI Studio（aistudio.google.com/rate-limit）显示；音频按 token 计（约 1.6k token/分钟），15 分钟段 ≈ 2.4 万 token，免费层一天可转几十小时。
- 转写质量：temperature=0 + 逐字转写 prompt（保留口语/重复/英文术语原样）。gemini-3.6-flash 中文转写质量与钉钉听记相当（Claude Code 锚点 10/10）。
- 注意：anthropic 人名会错成 "Dart"（Gemini 特有错译）。

## 阿里云百炼（DashScope）
- **OpenAI 兼容模式**（`/compatible-mode/v1`，模型 qwen3-asr-flash）：**只接受公网音频 URL**——本地 base64 报 `The provided URL does not appear to be valid`；data URL 报 `The dedicated task asr ... does not support this input`；请求体上限 **6.29MB**。
- **本地文件必须用 dashscope SDK**：`pip/uv install dashscope`，`dashscope.MultiModalConversation.call(model='qwen3-asr-flash', messages=[{'role':'user','content':[{'audio':'/local/path.mp3'}]}], result_format='message', asr_options={'enable_itn':True})`。SDK 自动处理本地文件上传。
- **SDK 返回 dict 不是对象**：`resp.output["choices"][0]["message"]["content"][0]["text"]`。用 `.text` 属性访问 → AttributeError → 每段失败重试空转 ~2.5 分钟（本次最大时间坑，表现是"任务跑不完"）。
- **同步接口单段 ≤240 秒**：300s 报 `The audio is too long`。稳妥用 3 分钟段（24 段/72 分钟）。异步 filetrans 接口支持 12h/2GB 但需要公网 URL。
- enable_itn=True 输出阿拉伯数字（35%）；False 输出中文（百分之三十五）。跨引擎对比注意。
- 新用户免费额度；`sk-ws-` 开头的 workspace key 可直接用。

## 火山方舟（Ark）
- **ModelNotOpen (404)**：模型必须在控制台「开通管理」激活，否则报 `Your account ... has not activated the model doubao-seed-2-0-lite-260428. Please activate the model service in the Ark Console`。这是账号侧问题，不是代码问题。
- 调用：`POST https://ark.cn-beijing.volces.com/api/v3/chat/completions`，messages content 里 `input_audio {format:'mp3', data:base64}`；25MB / 120 分钟限制。
- 模型 ID 带日期后缀（`doubao-seed-2-0-lite-260428`）；以控制台开通列表为准（可能有更新型号）。
- 输出数字为中文（百分之三十五）——与别家格式不一致，对比时需归一化。

## 通用
- **免费层串行 > 并行**：两任务并行抢额度互相限流，重试堆积（12 段并行跑了 16 分钟没完，串行 3-5 分钟完）。
- **OGG 兼容性**：讯飞听见不认 OGG 且普通会员不能上传文件；统一 ffmpeg 转 16kHz 单声道 mp3（64kbps，3-15 分钟分段）再上传，一步规避所有平台的格式/大小问题。
- **中转站**：OpenRouter 无 audio transcription 端点（只有 gpt-audio 对话模型）；国内中转站需确认支持 `/v1/audio/transcriptions`（new-api 底座支持 create-transcription，但很多站没配音频渠道）。
- **分段时长与平台限制对照**：OpenAI 25MB；Gemini inline 约 20MB；百炼兼容 6.29MB（base64 后）；火山 25MB/120min；百炼 SDK 同步 240s/段。

## 诊断技巧
- 脚本"跑不完"先查是不是**响应结构解析 bug 导致重试空转**（ps 看 CPU 0% + 不在读文件 = 等网络或重试循环）；用 `python3 -u` 流式输出 + 最小 2-3 段诊断脚本定位，不要反复全量跑。
- 验证某平台是否可用：先用 20 秒小样本直调，成功再全量。
