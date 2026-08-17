# ASR 平台速查（2026-08 官方文档 + 实测）

## Google Gemini
- 端点: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}`
- body: `contents[].parts = [{inline_data:{mime_type, data(base64)}}, {text:"逐字转写 prompt"}]`
- 模型列表: `GET https://generativelanguage.googleapis.com/v1beta/models?key={key}`
- **gemini-2.5-flash 对 2026 年新注册用户已关闭**（404 "no longer available to new users"）→ 用 gemini-3.6-flash（实测可用；备选 gemini-3.5-flash / gemini-3.1-flash-lite）
- 免费层约: RPM~10 / TPM~250k / RPD~250（以 aistudio.google.com/rate-limit 登录页为准；文档页 2026 改版只给"支出速率"表，模型速率表需登录看）
- 音频 inline_data 建议 ≤15 分钟/段；429 限流重试

## 阿里云百炼（Model Studio）
- 非实时语音识别文档: `help.aliyun.com/zh/model-studio/asr-model/`（2026-07-31 更新）
- 模型:
  - `qwen3-asr-flash`（同步，支持 OpenAI 兼容）
  - `qwen3-asr-flash-filetrans` / `qwen-audio-3.0-asr-flash-filetrans` / `fun-asr` / `paraformer`（异步，请求头 `X-DashScope-Async: enable`，支持单文件 12h/2GB）
- OpenAI 兼容模式（**仅 Qwen3-ASR-Flash 系列**）: base_url `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`，chat.completions + `input_audio{data, format}`
- 老 dashscope 兼容端点: `https://dashscope.aliyuncs.com/compatible-mode/v1`（可能仍可用，404 则换 workspace 版）
- 异步接口 input 为 `file_urls`（需公网 URL）；本地文件走 OpenAI 兼容 base64
- Key: bailian.console.aliyun.com 右上角 API-KEY（sk- 开头）；新用户送免费额度

## 火山方舟（Ark）
- 音频理解文档: `docs.volcengine.com/docs/82379/2377589`
- 端点: `https://ark.cn-beijing.volces.com/api/v3/chat/completions`（或 /responses）
- 模型示例: `doubao-seed-2-0-lite-260428`（**以控制台"开通管理"开通的模型为准**，2026-08 已有 doubao-seed-2-1-* 系列）
- 限制: Base64/URL ≤25MB 且 ≤120 分钟；Files API ≤512MB（仅 Responses API）
- **必须先控制台开通模型**，否则报"模型未开通"
- Key: console.volcengine.com/ark/region:cn-beijing/apikey（UUID 格式）

## OpenAI（供对比/中转站参考）
- 模型线（官方文档确认）: `gpt-transcribe`（旗舰推荐）/ `gpt-4o-transcribe-diarize`（说话人分离，diarized_json）/ `gpt-4o-mini-transcribe`（~$0.6/h）/ `whisper-1`（仅翻译）
- 25MB 文件限制，72 分钟课需切 3-4 段
- OpenRouter **无** transcribe 模型（只有 openai/gpt-audio 对话模型）；new-api 系中转站支持 /v1/audio/transcriptions

## 国产产品踩坑（2026-08 实测）
- 通义听悟免费版: 幻觉严重（凭空英文客服话术、"我他妈"误听、无意义字母）、导出非标准 SRT（无时间戳）——只适合体验，不适合做复习蓝本
- 讯飞听见: 不支持 OGG；普通会员不能上传文件转写（只能 app 内录）
- 钉钉听记: 术语识别强（Claude Code 8/8 对、"替我审批"对），导出 SRT 文本行带时间戳前缀
- 飞书妙记: 中文流畅、标点好、MCP/anthropic/vibe coding/PRD/workflow 全对，但 Claude Code 6/6 错成 Clang/Clash code
- 两家的 AI 纪要（总结）都有"合理推测写成事实"（钉钉:"回滚功能""定时触发"逐字稿无；飞书:"4点启动"存疑），必须对照逐字稿核验

## 各平台 key 文件约定（transcribe_multi.py）
- `gemini_key.txt`: 一行 key
- `bailian_key.txt`: 第 1 行 key，第 2 行可选 base_url
- `volc_key.txt`: 第 1 行 key，第 2 行可选 base_url
