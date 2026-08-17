---
name: asr-benchmarking
description: 语音转写（ASR）服务与模型的评测和 API 集成：音频质量客观分析（ffmpeg）、转写质量对比（术语锚点/幻觉/结构）、AI 纪要核验、Gemini/阿里百炼/火山方舟/OpenAI 等平台批量转写调用。用于"录音转文字哪个最好"、录音硬件（录音豆/录音卡/录音笔）对比评测、公众号评测文章的数据准备。
---

# ASR 转写评测与多平台 API 集成

## 触发场景
- 用户问"录音转文字做的最好的模型/产品是什么"
- 对比录音硬件/云转写产品的音频质量、转写质量、纪要质量、成本、生态
- 把同一段音频批量交给多个转写引擎（Gemini、百炼、火山、OpenAI、剪映）做横向对比
- 为评测文章/课程作业准备可溯源数据

## 核心方法论

### 1. 双变量拆分（评测设计灵魂）
"端到端质量"= 采集端 × 转写端，必须拆开测：
- **采集端**（硬件麦克风/DSP/AGC）：同期多设备同位置录制同一内容，比音频文件本身
- **转写端**（模型/引擎）：同一音频文件喂不同引擎，比转写结果
混着测只能得出"谁家成品好"，说不清"是硬件好还是模型好"。

### 2. 音频质量客观指标（ffmpeg，macOS 自带 ffprobe）
```bash
# 基本参数：编码/码率/采样率/声道/时长
ffprobe -v quiet -show_format -show_streams f.mp3 | grep -E "duration|bit_rate|sample_rate|channels|codec_name"
# 响度与动态范围（前5分钟即可）
ffmpeg -v info -i f.mp3 -t 300 -af ebur128 -f null - 2>&1 | grep -A8 Summary   # I=LUFS 响度, LRA=动态范围
# 电平/削波：Peak >0dB = 削波风险
ffmpeg -v info -i f.mp3 -af astats -f null - 2>&1 | grep -E "RMS level|Peak level|DC offset"
# 静音段检测：-38dB 阈值找不到静音 = AGC 抬底噪
ffmpeg -v info -i f.mp3 -af silencedetect=noise=-38dB:d=2.5 -f null - 2>&1 | grep silence_
# 多声道是否同源：两声道 RMS 几乎相等 = 非真立体声，转写无额外信息
ffmpeg -v info -ss 2160 -t 30 -i f.ogg -af astats -f null - 2>&1 | grep -E "Channel|RMS level"
```
解读要点：码率差（128k MP3 vs 65k Opus）≠ 音质差一半（Opus 效率高 2 倍）；LRA 小 = 压缩狠；Peak 超 0dB = 削波；"找不到静音"= 底噪被抬升。实测例：钉钉录音卡动态 13.9 LU/有静音段 vs 飞书录音豆 8.2 LU/无静音段/Peak 1.38dB 削波风险。

### 3. 转写质量对比（无金标准也能比）
- **结构指标**：块数、总字数、片段均长/中位、<1s 占比（碎片化）、每分钟字数、说话人标记
- **术语锚点对齐（最强武器）**：选 3-5 句含专有名词的话做"固定测试集"，每份转写查同一句。实例：同一句"…只能用 Claude Code"，钉钉听记 46:14 全对，飞书妙记 46:25 错成 "Clash code"——铁证级对比
- **幻觉检查**：凭空英文/无意义字母（AN、DK）/误听脏话（"我他妈"）
- **AI 纪要核验**：逐字稿对照纪要每条事实，标出"合理推测被写成事实"（如"回滚功能""定时触发"逐字稿根本没有）
- **对齐方式**：按内容锚点对齐，**不能按时间戳对齐**——不同设备录音时间轴会错位（智能暂停/启动时间差，实测前段错位 4-17 分钟、后段对齐 2-3 秒）

### 4. 多平台 API 转写（统一策略）
- **所有平台统一喂 16kHz 单声道 mp3 分段**（ffmpeg 转）：一次解决 OGG 不兼容（讯飞踩坑）、25MB 限制、token 限额
- 默认 15 分钟/段（≈2.4 万 token），72 分钟课 = 5 段
- prompt 强制逐字：保留口语/重复/语气词，英文术语原样，temperature=0
- **模型 ID 时效性铁律**：API 模型不是永久可用（gemini-2.5-flash 对 2026 年新用户返回 404 "no longer available to new users"）。确定模型 ID 的顺序：**模型列表 API/平台控制台 > 官方最新文档 > 记忆**。调不通先列模型列表（Gemini: GET /v1beta/models?key=）
- **先读官方最新文档再定模型**（用户明确要求的工作流）

### 5. 交付形态（用户偏好）
- 用户不写代码：脚本必须零第三方依赖（标准库 + ffmpeg），key 用**同目录 key 文件**（gemini_key.txt / bailian_key.txt / volc_key.txt，粘贴即用），不要以环境变量/装包教程为主
- 报告：中文、结论先行、表格化、数据可溯源（每行标注来源）
- 成本敏感：优先免费额度与按量 API，给出每小时的账
- 评测结论要能直接改写成公众号/人人都是产品经理文章（用户常需素材包+大纲）

## 支持文件
- `scripts/transcribe_multi.py` — Gemini/百炼/火山三平台统一转写（切段→上传→拼接，零依赖，已实测）
- `scripts/analyze_transcripts.py` — 多份 SRT/转写文本的结构统计与术语检查对比
- `references/asr-providers-2026.md` — 各平台端点/模型/限制/计费/踩坑（2026-08 官方文档+实测）

## Pitfalls
- 搜索引擎（必应/百度/搜狗/DDG/Google）对脚本抓取全部反爬 → 查中文产品信息用**搜狗微信搜索**（weixin.sogou.com/weixin?type=2&query=，能出公众号文章摘要）或直接访问官方文档/API
- OpenRouter 无 transcribe 模型（只有 gpt-audio 对话模型，长音频不现实）
- new-api 系中转站支持 /v1/audio/transcriptions；甄别中转站三步：问是否支持 audio 接口 → 试转 30 秒 → 用锚点句验证没被偷换模型
- 通义听悟免费版：幻觉严重 + 导出非标准 SRT（无时间戳）≠ 通义实验室真实力（百炼 API 是另一回事，勿以免费版下结论）
- 讯飞听见：普通会员不能上传文件转写、不支持 OGG
- 钉钉听记 SRT 文本行带时间戳前缀（导出选项所致，可正则清洗）
- 飞书妙记英文术语弱（Claude Code→Clang/Clash 全错），但中文流畅、MCP/anthropic/vibe coding 全对
- 转写质量实测排名（2026-08，中文课程录音场景）：钉钉听记 ≈ 飞书妙记 >> 通义听悟免费版；纪要（AI 总结）两家都有幻觉，必须对照逐字稿
