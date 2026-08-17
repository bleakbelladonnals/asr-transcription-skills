---
name: speech-to-text-apis
description: 多平台录音转写（Gemini / 阿里百炼 / 火山方舟）API 调用与对比评测。触发场景：课程/会议录音转文字、多引擎转写质量对比、公众号文章数据采集。包含三家 API 的调用方式、已踩过的坑、现成脚本位置和锚点对比方法。
---

# 多平台录音转写 API

## 触发条件
- 用户有录音（课程/会议 MP3/OGG 等）需要转成文字
- 需要对比多家转写引擎质量（写评测文章）
- 用户录音目录：`~/Documents/luyinwenjian/`，转写脚本在 `~/Documents/转写评测/8.7/`（2026-08 建）
- **视频内容分析**：小红书/YouTube 等平台的视频笔记，正文常只有钩子文案，真实内容在视频里 → 下载视频→ffmpeg 抽音频→Gemini 转写。实测 2026-08-14：小红书视频经 `opencli xiaohongshu download "<完整URL含xsec_token>"`（裸 note_id 会被拒；保存到 cwd 下 `./xiaohongshu-downloads/<note_id>/`），`ffmpeg -y -v quiet -i in.mp4 -ac 1 -ar 16000 -b:a 64k out.mp3` 后，4 分钟视频单段一次转写成功（无需分段）。低成本先试 `yt-dlp --write-sub --write-auto-sub --skip-download`（YouTube 走代理 7897），没字幕再走下载+转写

## 现成脚本（都在录音目录）
| 脚本 | 用途 |
|---|---|
| `gemini_transcribe.py` | Gemini 转写（切段→base64→generateContent） |
| `transcribe_multi.py` | 三平台统一入口（`--provider gemini|bailian|volc`） |
| `bailian_sdk_transcribe.py` | 百炼专用（dashscope SDK，本地文件路径） |

## 三平台调用要点（2026-08 实测）

### Gemini
- 模型：`gemini-3.6-flash`（**gemini-2.5-flash 已对 2026 年新用户关闭**，返回 404 "no longer available to new users"）
- 端点：`https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=KEY`，inline_data base64
- 免费层充足：72 分钟音频 ≈ 11.5 万 token，转一次 0 元
- 可用模型列表查询：`GET /v1beta/models?key=KEY`
- Key 文件：`gemini_key.txt`
- 术语强化：Gemini **没有热词 API**，但它是 LLM 解码——把课程术语表写进转写 prompt（"本音频涉及术语：Claude Code、MCP…"）即可起效。干净音频实测术语已 10/10 全对，prompt 术语表只是低成本加成

### 阿里百炼（坑最多）
- 推荐模型：`qwen3-asr-flash`（同步）或 `qwen3-asr-flash-filetrans`（异步，支持 12h/2GB）
- **OpenAI 兼容模式（chat/completions + input_audio）只接受公网 URL**，且请求体限 6.29MB——base64 会被拒（"URL does not appear to be valid"）
- **正解：用 dashscope SDK**（`uv run --with dashscope python3 ...`），`MultiModalConversation.call(model='qwen3-asr-flash', messages=[{'role':'user','content':[{'audio': 本地文件路径}]}])`，SDK 自动上传
- **同步接口单段音频上限 240 秒**（300 秒报 "The audio is too long"）→ 分段用 3 分钟
- **新版 dashscope SDK 返回 dict 不是对象**：`resp.output["choices"][0]["message"]["content"][0]["text"]`，用 `.text` 会 AttributeError
- Key 格式 `sk-ws-` 开头（workspace key），dashscope 兼容端点可用
- Key 文件：`bailian_key.txt`
- 热词（hotword）：官方支持且免费，**但 qwen3-asr-flash 不在热词支持模型列表**（支持的是更新的 `qwen-audio-3.0-asr-flash` 系列，且要求北京地域 key + `{WorkspaceId}.cn-beijing.maas.aliyuncs.com` base URL）。百炼是最需要热词的引擎（锚点实测仅 55%）。完整机制/格式/限制见 `references/bailian-hotwords.md`
- `asr_options` 官方支持的键：`language`、`enable_lid`（语言识别）、`enable_itn`（数字输出 35%）——走 MultiModalConversation.call 的 **kwargs 透传，SDK 签名里没有显式参数

### 火山方舟
- 模型：`doubao-seed-2-0-lite-260428`（示例；**以控制台"开通管理"实际开通的模型为准**）
- **必须先开通模型**，否则 404 ModelNotOpen（"Please activate the model service in the Ark Console"）
- 端点：`https://ark.cn-beijing.volces.com/api/v3/chat/completions`（OpenAI 兼容，input_audio base64，25MB/120 分钟限制）
- 输出数字为中文（"百分之三十五"），如需阿拉伯数字看模型参数
- Key 文件：`volc_key.txt`

## 通用坑
1. **模型时效性**：文档示例模型可能已过期，先查官方文档/控制台/`models` 列表再定
2. **免费层并行会限流**：多份音频串行跑，别并行
3. 所有平台统一策略：ffmpeg 转 16kHz 单声道 mp3 分段（`-ac 1 -ar 16000 -b:a 64k`），规避 OGG 兼容问题（讯飞听见不支持 OGG）
4. 后台任务输出用 `tail` 会缓冲看不到中间进度；诊断用 `python3 -u` + 直接输出
5. **长录音耗时估算**（给用户报时间用）：5h=300min 录音 → Gemini 20 段(15min/段)×2-5min/段 ≈ 40-100min；百炼 100 段(3min/段)×3-5s/段 ≈ 20-30min。长任务必须断点续传+失败段标记，否则中断全重来
6. **查百炼官方文档**：help.aliyun.com 是 SPA，curl 任何 URL 都返回 200 壳页面、无法判断真假 404，必须用浏览器验证；真实 slug 从页面内链接 href 提取（如提升识别准确率 → `improve-asr-accuracy`，预编译热词 → `custom-hot-words`）；官方入口在 QwenLM/Qwen3-ASR README 的 DashScope API Usage 表格里

## 质量对比方法（锚点法，无金标准时）
- 用内容锚点对齐（不要按时间戳对齐——不同设备录音时间轴会错位 4-5 分钟）
- 固定锚点集：Claude Code（正确拼写 vs Clang/Cloud 错译）、Anthropic、渐进式披露、MCP、GitHub、80% 阈值、CC Switch、品牌名（蜜雪冰城）等
- 检查维度：专业术语正确率、信息丢失（锚点缺失）、幻觉（凭空内容，通义听悟免费版会编英文）、格式（SRT vs 纯文本）、成本（会员折算 vs API 免费额度）

## 已验证结论（2026-08，AI 产品经理课 72 分钟录音）
- 质量：钉钉听记 ≈ Gemini 3.6 Flash（钉钉音频）> 飞书妙记 > 百炼 ≈ 火山 >> 通义听悟免费版（有幻觉）
- 音频质量影响转写：同一引擎在底噪高的飞书 OGG 上术语错译率显著上升
- 输出报告示例：`~/Documents/转写评测/8.7/录音转写对比报告.html`
