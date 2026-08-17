# 录音转写产品/模型格局（2026-08 实测快照，会过时，用时先核对）

## API / 模型层
- **OpenAI gpt-transcribe 家族**（官方文档 2026-08 确认的最新推荐）：
  - `gpt-transcribe`：通用文件转录首选（继任 gpt-4o-transcribe）
  - `gpt-4o-transcribe-diarize`：说话人分离专用，`diarized_json` 输出，支持 known_speaker_names/references
  - `gpt-live-transcribe`：Realtime/流式转录；`gpt-4o-mini-transcribe`：低成本档；`whisper-1`：仅翻译等旧用途
  - 文件上限 25MB，长录音需切分
- **开源可本地部署**：
  - 阿里 FunASR 系：`Fun-ASR-Nano-2512`（2025-12，中英日+中文方言，LLM-ASR，需 GPU）；`SenseVoiceSmall`（5 语+情感标签，CPU 可跑，快）；配套 FSMN-VAD 分段、CAM++ 说话人分离、标点恢复
  - `Qwen3-ASR-1.7B/0.6B`（2026-06 发布，52 语言/方言，Apache-2.0，HF 英文榜 WER ~4.98、RTFx ~796）；论文 arxiv 2601.21337
  - whisper large-v3-turbo：下载量最大的通用基线，中文已被阿里系超越
- **HF Open ASR Leaderboard**（hf-audio/open_asr_leaderboard，2026-08-05 更新）数据直取：
  - 英文短语音：`https://huggingface.co/datasets/hf-audio/open-asr-leaderboard-results/resolve/main/english_short_latest.csv`（列：model, avg cleaned, RTFx, Size, # Languages…）
  - 长语音：`https://huggingface.co/datasets/hf-audio/leaderboard_longform/resolve/main/longform_latest.csv`（列：model_id, Average, RTFx…）
  - 榜上 Top（英文，2026-08）：modulate/vfast、Hojo-ASR-V1、azure-speech-06-2026、elevenlabs scribe_v2、bosonai higgs-audio-v3 等；**无中文榜**，中文无权威公开排行榜

## 中文消费级产品（定价 2026-08 实测）
| 产品 | 硬件 | 订阅 | 实测要点 |
|---|---|---|---|
| 安克AI录音豆（飞书×安可创新，2026-01 发布） | 899 元（豆+舱） | 飞书轻享 69 元/月，购机送 6 个月（~1200-1500 分钟/月） | 字节系模型；SRT 导出标准；DSP 压缩强（LRA 8.2）、峰值超 0dB 削波风险、AGC 抬底噪无静音段 |
| 钉钉 DingTalk A1 录音卡（2025-08 发布） | 旗舰 799 / Lite 499 元 | 旗舰含 1300 分钟/月，年付 500+ | 通义系（钉钉听记）；术语识别强（Claude Code 8/8 对）；导出文本行带时间戳前缀；信号更干净（动态 13.9 LU、有真静音） |
| 通义听悟 | 0 | 免费额度 | **导出无时间戳（纯文本段落）**；免费版幻觉严重（英文客服话术/乱码/脏话误听），不适合复习蓝本 |
| 讯飞听见 | 0（录音笔另购） | 有免费试用 | 官方自报准确率 98%；**不支持 OGG；普通会员不能上传文件转写**（2026-08 实测出局） |

## 商业模式速记（产品经理视角素材）
- 剃刀-刀片模式：硬件（899/799）平本或微利获客，69 元/月订阅是利润引擎
- 免费额度漏斗：1300 分钟/月 ≈ 21.7 小时，精准卡在重度用户（每天开会/上课者）用量线上
- 卖的不是"转写"是"省时间+数据资产化"（自动归档/检索/纪要）；同源模型不同产品线质量可差很大（钉钉听记 vs 通义听悟免费版 = 产品管线工程化差距）
- 用户算账参考：按量 API 约 2-6 元/小时（国内主流），会员年付 500+ ≈ 42 元/月；仅要逐字稿→免费额度+本地/按量；要自动总结归档→订阅合理

## 2026-08-07 实测结论（4 引擎对比，供复用）
- 质量排序：钉钉听记 ≈ 飞书妙记 >> 通义听悟免费版；各有胜负：钉钉术语准（Claude Code 全对），飞书中文流畅+专业词全（anthropic/vibe coding/workflow）
- 通义听悟免费版不适合做复习蓝本（幻觉+无时间戳双硬伤）
- 同时段双设备录音时间轴前段错位 4-5 分钟、后段对齐（设备启动差异/智能暂停）——跨产品对比必须用内容锚点对齐
