# ASR 转写模型/产品速查（2026-08 检索实证）

> 检索日期 2026-08，来源：OpenAI 官方文档、HF Open ASR Leaderboard（2026-08-05 更新）、GitHub、产品官网。价格以官网为准。

## OpenAI 语音转写家族（官方文档确认）
- `gpt-transcribe` — 官方现推荐的通用文件转录旗舰（继任 gpt-4o-transcribe）
- `gpt-4o-transcribe-diarize` — 说话人分离专用（`diarized_json` 输出、known_speaker_names）
- `gpt-4o-mini-transcribe` — 低成本档（约 $0.6/小时；4o-transcribe 约 $6/小时）
- `gpt-live-transcribe` — 实时/流式（Realtime 路径）
- `whisper-1` — 仅翻译等旧用途
- 限制：文件 ≤25MB → 长音频必须切段（15-25 分钟/段）

## 开源模型（2026-08）
- **Qwen3-ASR-1.7B / 0.6B**（2026-06 发布）：52 语言/方言（zh/en/yue 居首），Apache-2.0；HF 英文短语音榜 avg WER ~4.98、RTFx ~796（快且准）；基于 Qwen3-Omni
- **FunASR Fun-ASR-Nano-2512**（2025-12）：中英日+中文方言，LLM-ASR，需 GPU；配套 FSMN-VAD、CAM++ 说话人分离、标点
- **SenseVoiceSmall**：5 语+情感标签，CPU 可跑，快
- **whisper large-v3-turbo**：仍是下载量最大的通用基线（HF 下载榜第一，8.3M）

## HF Open ASR Leaderboard（2026-08-05，英文短语音 avg WER）
Top：modulate/vfast 4.43、HojoAI/Hojo-ASR-V1 4.46、microsoft/azure-speech-06-2026 4.51、reson8/resonant-1 4.62、bosonai/higgs-audio-v3-stt 4.62、AutoArk-AI/ARK-ASR-3B 4.64、elevenlabs/scribe_v2 4.65、zoom/scribe_v1 4.65、MOSS-Transcribe-preview-2B 4.66、Qwen3-ASR-1.7B 4.98。
Longform：elevenlabs/scribe_v2 7.3、assemblyai/universal-3-pro 8.3、reson8、speechmatics、CohereLabs/cohere-transcribe-03-2026 9.7、parakeet-tdt-0.6b-v3 10.7、whisper-large-v3-turbo 11.0。
数据源：`hf-audio/open-asr-leaderboard-results`（english_short_latest.csv）、`hf-audio/leaderboard_longform`（longform_latest.csv）。注意：榜上无中文评测，中文无权威公开榜。

## 中文产品
- **通义听悟**：小时音频 5 分钟出稿、说话人区分、章节/待办；免费额度。⚠️ 免费版实测：导出非标准 SRT（纯文本无时间戳）+ 严重幻觉（编英文话术/误听脏话/skill→sql）——结论只对免费档成立，商用 API（百炼 Paraformer）未测
- **讯飞听见**：标称准确率 98%（第三方评测口径）、小时 5 分钟出稿、人工精修服务。⚠️ 普通会员不能上传文件转写、不支持 OGG
- **剪映网页版「识别字幕」**：免费中文强，可导出 SRT，适合交叉校对
- **飞书妙记**：与录音豆同引擎，标准 SRT 导出

## AI 录音硬件（2026）
- **安克 AI 录音豆**（飞书×安可创新，899 元）：豆+充电舱；含 6 个月飞书轻享（约 1200-1500 分钟/月），续费 69 元/月；2026-01 发布，7 天破万台
- **钉钉 DingTalk A1 录音卡**：旗舰 799 / Lite 499；贴手机背；含 1300 分钟/月（≈21.7 小时），续费年付 500+；2025-08 发布，主打教育/政务（人民日报两会用）
- 商业模式：剃刀-刀片（硬件获客+订阅变现），免费额度精准卡在重度用户用量线上；售价里硬件 BOM 约 1/3

## 国内 API 接入
- **中转站**：new-api 底座支持 `/v1/audio/transcriptions`（官方文档确认）；甄别：问客服/试转 30s/用锚点句验证是否偷换模型；⚠️ 多数只转 chat 接口
- **OpenRouter**：❌ 无 transcribe 模型（仅 openai/gpt-audio 对话模型，长音频不现实）
- **硅基流动 SiliconFlow**：托管开源 ASR（SenseVoice/whisper），OpenAI 兼容，人民币个人可注册
- **Gemini API**：aistudio.google.com/apikey 免费拿 key（需代理）；免费层 2025 口径 RPM~10/TPM~25万/RPD~250，2026 以 aistudio.google.com/rate-limit 登录后为准；音频 ≈1.6k token/分钟 → 15 分钟段 ≈2.4 万 token；**2026-08 实测主力 `gemini-3.6-flash`**（gemini-2.5-flash 对新用户已 404 "no longer available"）；长音频用 ffmpeg 切段 + inline_data；高峰会 503 "high demand"，重试需覆盖 429+503
- **百炼（阿里云 Model Studio）**：`qwen-audio-3.0-asr-flash`（2026 新，推荐）0.00022 元/秒、免费 10 小时（仅北京地域）、300s/段上限、**支持即时热词**（parameters.vocabulary，免费）；旧模型 `qwen3-asr-flash` 同价、240s 上限、**无热词**（预编译被拒+即时静默忽略）。热词文档：help.aliyun.com/zh/model-studio/improve-asr-accuracy。详见 asr-transcription 的 references/bailian-hotwords-verified.md
