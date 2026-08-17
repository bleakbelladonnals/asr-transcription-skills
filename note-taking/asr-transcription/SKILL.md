---
name: asr-transcription
description: 语音转文字（ASR）方案评测与转写管线。多引擎对比（录音硬件/转写模型/纪要 AI）的完整方法论：双变量拆分、锚点对齐、幻觉检测、ffmpeg 音频质量指标；以及在线转写 API 接入（Gemini 脚本、OpenAI 兼容中转站）。用于"哪个转写方案好/要不要续会员/写转写产品评测文/批量转写录音"类任务。
---

# ASR 评测与转写管线

覆盖两类任务：
1. **评测**：对比不同录音硬件+转写引擎+纪要 AI 的质量（如飞书录音豆 vs 钉钉录音卡 vs 通义听悟），产出对比矩阵
2. **转写**：用在线 API（Gemini 免费层等）批量转写长音频（用户明确不装本地转写——在意磁盘空间）

## 核心方法论（评测类任务）

### 1. 双变量拆分（最重要）
贵硬件 = 采集端 + 转写端 + 总结端。**必须分开测**：
- **采集端（硬件）**：同期多设备录同一场内容，比录音文件本身
- **模型端（引擎）**：同一份高质量音频喂给不同转写服务，比转写文本
- **总结端（纪要）**：各家 AI 纪要单独比，并**对照逐字稿回验**

### 2. 控制变量
- 同一音频文件比引擎；同一场景同期录制比硬件
- 每段 5-15 分钟足够；总测试量控制在免费额度内
- 测试音频里埋"地雷"：专业术语、易错英文名、数字——方便算保留率

### 3. 固定锚点测试集（跨引擎对比）
选 3-5 个有辨识度的句子/术语，每个引擎都查一遍，输出"通过/部分/失败"。本会话验证过的锚点类型：
- 英文产品名：`Claude Code`（飞书妙记全程错成 Clang/Clash code，钉钉听记 8/8 对——同一声源铁证对比）
- 专业词：`渐进式披露`（各引擎差异极大）
- 英文缩写：`MCP`、`anthropic`、`vibe coding`
- 幻觉检查：通义听悟免费版凭空编英文客服话术、无意义字母（"AN""DK"）、误听脏话

### 4. 纪要幻觉检测
AI 纪要会把"合理推测"写成事实（本会话抓到：`回滚功能`、`定时触发/事件驱动`、`选题爬取`都是逐字稿里没有的编造）。**纪要必须对照逐字稿逐条回验**，术语错误两家互不交叉。

### 5. 输出物
对比矩阵：音频质量表 + 转写质量表 + 纪要质量表 + 产品可用性（格式/导出/额度限制）+ 成本账。结论先行，数据可溯源。

**评分维度量化**（基于锚点计数折算，满分 100）：专业术语准确率 / 整体信息保留 / 幻觉与乱码控制 / 中文口语流畅度 / 综合转写质量。

**成本折算公式**（用户口径：API 按量价 vs 会员折算价）：
- 会员折算：`年费 ÷ 12 ÷ 月度额度分钟 × 60 ≈ 元/小时`（钉钉 500+/年÷1300 分钟/月 ≈ 1.9 元/时；飞书 69 元/月÷~1300 分钟 ≈ 2.8-3.5 元/时）
- API：新用户免费额度通常可覆盖个人月用量（本次 6 引擎实测总花费 0 元）；超出按量以官网为准
- 报告注明"本次实测成本"与"长期折算成本"两列

**HTML 报告模板**：`templates/asr_report_template.html`——自包含 CSS 单文件（hero 头 + 九节：测试方法/音频质量/术语锚点表/综合评分/幻觉与信息丢失/成本/格式可用性/结论/踩坑记录），锚点表用「钉钉音频 / 飞书音频」双列（支撑"测转写必须先控制音频变量"论点）。用户要求的交付形态。

## 音频质量客观指标（ffmpeg，全片或抽段）
```bash
# 编码/时长/码率/声道
ffprobe -v quiet -show_format -show_streams in.mp3 | grep -E "duration|bit_rate|sample_rate|channels|codec_name"
# 响度/动态范围 (EBU R128)
ffmpeg -i in.mp3 -af ebur128 -f null - 2>&1 | grep -A8 Summary
# 峰值/RMS/削波（Peak 超 0dB = 削波风险）
ffmpeg -i in.mp3 -af astats -f null - 2>&1 | grep -E "RMS level|Peak level"
# 静音段（-38dB 阈值找不到静音 = AGC 抬底噪/压缩强）
ffmpeg -i in.mp3 -af silencedetect=noise=-38dB:d=2.5 -f null - 2>&1 | grep silence
# 双声道是否同源（RMS 几乎相同 = 非真立体声，对转写无额外信息）
ffmpeg -i in.ogg -af astats -f null - 2>&1 | grep -E "Channel|RMS level"
```
判读：响度 -27~-30 LUFS 正常；LRA 8 vs 14 = 压缩强弱；静音段存在 = 信号干净。

## SRT 解析与统计（Python 标准库）
- 标准 SRT 正则：`r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\d+\n|\Z)'`（re.S）
- 统计：块数、总字数、均长/中位片段时长、<1s 占比（碎片化）、每分钟字数（中文 ~280-310 正常）
- 术语检查：对清洗后全文跑 `re.findall(正确/错译 pattern)` 计数
- 清洗：钉钉导出文本行带 `HH:MM:SS,mmm` 前缀（用户可选导出选项，不是 bug）；通义听悟免费版导出是**纯文本无时间戳**（非标准 SRT）

## 跨产品时间轴陷阱
不同设备同期录音的时间戳**不可信**（本会话发现前 40 分钟错位 4-17 分钟、60 分钟后对齐——疑似某台设备中途暂停或启动时间差）。**必须用内容锚点对齐**（搜独特短语在各自 SRT 的出现时间），不能用时间戳直接对齐跨产品转写。

## 转写引擎现状速查（2026-08 实测，详见 references/asr-landscape-2026.md）
- 质量实测（综合）：**钉钉听记 ≈ Gemini 3.6 Flash > 飞书妙记 > 百炼 ≈ 火山 > 通义听悟免费版**（幻觉+无时间戳双硬伤）
- **百炼引擎换代（2026-08 实测）**：`qwen-audio-3.0-asr-flash` 全面优于 `qwen3-asr-flash`（Claude Code 2/2 对 vs 2/2 错、300s 上限 vs 240s、热词可用 vs 无热词、带句子时间戳）——新任务默认用新模型，详见 references/bailian-hotwords-verified.md
- **音频质量决定转写上限（量化证据）**：同一引擎在较差音频（AGC 抬底噪/强压缩/轻微削波）上术语错译率飙升——Gemini 的 Claude Code 错译 0→8 次、百炼 8→18、火山 6→17。结论：先比音频再比模型，测引擎必须控制音频变量
- 场景差异：百炼/火山在**中英混杂课堂**场景表现平平（Claude Code 错译率高），纯中文会议可能更好，需单独验证
- 格式差异：火山 doubao-seed 默认输出中文数字（"百分之三十五"而非 35%），对比时注意
- 讽刺点：钉钉听记与通义听悟同属通义实验室系，质量天差地别 = 产品管线工程化差异，不是底层模型差异
- 讯飞听见：普通会员不能上传文件转写、不支持 OGG——产品限制直接出局（写进文章的素材）

## 在线转写接入
- **⚠️ 调模型前先验证可用性（用户明确要求，勿再犯）**：模型 ID 会下线/改版。调用前先查官方文档或 API 模型列表——Gemini `GET /v1beta/models?key=KEY`；火山/百炼以控制台"开通管理/模型列表"为准。教训：gemini-2.5-flash 对 2026 新用户 404 "no longer available to new users"。
- **Gemini**：`scripts/gemini_transcribe.py`（零依赖，ffmpeg 切 15 分钟段 → REST 逐段转写 → 拼接；key 放同目录 gemini_key.txt 或环境变量 GEMINI_API_KEY；temperature=0 + 逐字转写 prompt 防总结）。⚠️ 2026-08 实测默认用 `gemini-3.6-flash`（可用，中文质量高，Claude Code 10/10）；`gemini-2.5-flash` 新用户 404。备选 `gemini-3.5-flash`/`gemini-3.1-flash-lite`/`gemini-2.5-pro`。**重试要覆盖 429 和 503 两种**（免费层高峰常报 503 "high demand"，指数退避 15s/30s/45s...）。**无热词 API，但 prompt 术语表实测有效**：把 `【术语表：…必须按此准确转写】` + 词表（如 "Claude Code（不是 Cloud Code、Claw、Clang）"）追加进转写 prompt——实测把 Gemini 从 Cloud Code 错译拉回 Claude Code 全对；术语本来就对的场景无副作用，建议默认带上
- **阿里百炼**：⚠️ OpenAI 兼容模式（`/compatible-mode/v1/chat/completions` + `input_audio`）**只收公网音频 URL**——base64 报 "The provided URL does not appear to be valid"；data URL 报 "task `asr` does not support this input"；请求体上限 6.29MB（15 分钟 64kbps mp3 base64 必超）。**正解：dashscope SDK** `MultiModalConversation.call(model="qwen3-asr-flash", messages=[{"role":"user","content":[{"audio":"本地文件路径"}]}], asr_options={"enable_itn": True})`——SDK 自动上传本地文件，无需公网 URL。运行：`uv run --with dashscope python3 scripts/bailian_sdk_transcribe.py 音频 前缀 6`。key 支持新版 `sk-ws-` 开头（workspace key）。注意 `enable_itn=False` 时数字转中文（35%→"百分之三十五"），对比测试用 True
- **百炼模型选型（2026-08 实测，重要）**：**默认用 `qwen-audio-3.0-asr-flash` 而非 `qwen3-asr-flash`**——新模型：①Claude Code 无热词也 2/2 全对（旧模型 2/2 全错成 Cloud Code）；②即时热词可用；③服务端上限 300 秒/段（旧模型 240s）；④响应带句子级毫秒时间戳（`output.output.sentence`）。代价：必须传 `format="mp3"` + `sample_rate="16000"`（缺了报 `UNSUPPORTED_FORMAT: format is empty`）；响应结构不同（`output.text` 全文 + `output.output.sentence`，不再是 choices）。免费额度 36000 秒（10 小时，**仅华北2北京地域**），单价 0.00022 元/秒。旧模型 qwen3-asr-flash **不支持热词**（见 references/bailian-hotwords-verified.md）
- **百炼热词（免费）**：即时热词在请求 `parameters.vocabulary` 传 dict `{"Claude Code": 4}`（SDK: `MultiModalConversation.call(..., vocabulary={...})`，权重 1-5 推荐 4，50=超级热词，单请求 ≤2000 词）。**只对 qwen-audio-3.0-asr-flash 等新模型生效**；qwen3-asr-flash 会静默忽略（抓包确认参数进请求体但无效）。预编译热词走 `dashscope.audio.asr.VocabularyService.create_vocabulary(target_model, prefix, vocabulary=[{"text":..., "weight":4}])` 拿 vocabulary_id（每账号限 10 个列表）。文档：help.aliyun.com/zh/model-studio/improve-asr-accuracy
- **火山方舟**：`chat/completions`（或 responses）+ `input_audio`（base64 或 URL），25MB/120 分钟上限，512MB 走 Files API（仅 Responses API）。⚠️ **必须先控制台"开通管理"开通模型**，否则 `ModelNotOpen` 404（报错含账号 ID 和模型名）。模型 ID（如 `doubao-seed-2-0-lite-260428`）以控制台为准
- **OpenAI 兼容中转**：官方 SDK 一行 `base_url` 指向中转站即可。**甄别：必须确认中转站支持 `/v1/audio/transcriptions`**（new-api 底座支持该接口；OpenRouter **没有** transcribe 模型，只有 gpt-audio 对话模型，长音频不现实）。中转站可能偷换模型——用锚点句验证
- 免费额度：Gemini 免费层（RPM~10/TPM~25万/RPD~250，2025 口径；2026 具体以 aistudio.google.com/rate-limit 登录后为准）；15 分钟音频 ≈ 2.4 万 token，免费层一天可转几十小时

## 坑清单
- 各家导出格式/选项不同：钉钉带时间戳前缀、通义纯文本、飞书标准 SRT——脚本清洗后再对比
- **后台跑长任务调试**：`2>&1 | tail` 会缓冲到进程结束才输出，长时间"无输出"≠卡住；用 `lsof -p PID | grep seg` 看当前在读哪个段文件来判断进度；CPU 0% + 不在读文件 = 卡在网络等待（查重试循环）；真实耗时判断用「单段计时 + 段数」估算，超预期数倍 = 有段在静默重试
- 免费层并行跑多份会互相限流（重试堆积，表现为"每段 2.5 分钟"假慢）→ 串行跑
- **长音频转写脚本（断点续传类）三个必做**：①**只有成功的段才写缓存**——失败段（含限流耗尽）写缓存会导致重跑跳过失败段、静默复用失败标记；②Gemini 重试必须同时覆盖 429+503；③compare/双引擎模式**各引擎用各自最优分段**（gemini 15min vs 百炼 ≤5min），共用段长会让百炼超 300s 上限或 gemini 白白多切段
- **compare 双引擎脚本的 key 参数必须分离**：`--key-file` 单参数会被两个引擎共用（gemini key 被当百炼 key → InvalidApiKey）；双引擎模式需要独立的 `--gemini-key-file`/`--bailian-key-file`
- **SDK 返回类型变化**：dashscope 新版返回 dict 不是对象，`resp.output["choices"][0]["message"]["content"][0]["text"]`；用 `.text` 抛 AttributeError 进重试循环空转
- "免费版/免费层"≠"厂商真实力"：通义听悟免费版烂，不代表百炼商用 API 烂；结论只对测试的档位成立
- 双声道不一定是立体声：先验相关性再下结论
- 用户不装本地转写：推荐方案时优先在线/API，除非用户主动要求本地部署

## 支持文件
- `scripts/gemini_transcribe.py` — Gemini 长音频转写脚本（零依赖）
- `scripts/bailian_sdk_transcribe.py` — 百炼 SDK 转写脚本（绕开 URL-only 限制，`uv run --with dashscope` 运行）
- `templates/asr_report_template.html` — 对比报告 HTML 模板（九节结构 + CSS，锚点矩阵/评分/成本表占位）
- `references/asr-provider-quirks.md` — 四平台调用细节、报错原文与修复、ffmpeg 质量测量命令（本会话踩坑全记录）
- `references/bailian-hotwords-verified.md` — 百炼热词三路实测（qwen3-asr-flash 无热词/新模型有热词，含抓包证据、300s 上限、响应结构、计费）
- `references/asr-landscape-2026.md` — 2026 模型/产品/定价/中转站速查
- `references/feishu-vs-dingtalk-test-2026-08.md` — 本方法论的完整实测样例（数据+锚点+幻觉案例）
