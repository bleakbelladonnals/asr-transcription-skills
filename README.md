# ASR 录音转文字 Skill 全家桶

语音转文字（ASR）从选型到交付的完整 skill 集合：录音转写、引擎横评、API 直连、SRT 后处理、课堂笔记与复习蓝本。

全部为 **2026-08 实机验证**过的方案，遵循零依赖原则（标准库 + ffmpeg），可直接当 Hermes（或任意 agent）skill 使用。

## 管线地图

```
录音硬件（安克AI录音豆 / 钉钉A1录音卡）
   │
   ▼
转写引擎（Gemini / 阿里百炼 dashscope / 火山方舟）
   │  course-transcribe ── 一键转写（分段、去空场、拼接）
   │  asr-transcription ── 引擎选型 + 转写管线方案
   │  speech-to-text-apis ── 多平台 API 直连对比
   ▼
SRT / 转写文本
   │  srt-to-review-blueprint ── 复习蓝本（纠错 + 净化全文稿）
   ▼
课堂笔记 / 复习蓝本
```

配套的**评测方法学**（选型前必看）：
- `asr-transcription-evaluation`：引擎级横评（控制变量、锚点对比、术语召回）
- `asr-benchmarking`：服务/模型 API 评测与集成
- `transcription-quality-evaluation`：产品/引擎端到端对比（双变量拆分 2×2 设计）

## Skill 清单

| Skill | 分类 | 作用 | 关键脚本 |
|-------|------|------|----------|
| `course-transcribe` | note-taking | 课程/会议录音一键转文字（分段、去空场、对比模式） | `scripts/transcribe.py` |
| `asr-transcription` | note-taking | ASR 方案评测与转写管线全案（引擎对比、术语热词、报告模板） | `scripts/gemini_transcribe.py`, `scripts/bailian_sdk_transcribe.py` |
| `srt-to-review-blueprint` | note-taking | SRT → 复习蓝本：转写纠错、净化全文稿、术语校验 | `scripts/preprocess_srt.py`, `scripts/verify_terms.py` |
| `asr-transcription-evaluation` | media | 转写引擎选型与横评（控制变量测试、频段分析、评测报告） | `scripts/transcribe_multi.py`, `scripts/benchmark_eval.py` |
| `speech-to-text-apis` | media | 多平台转写 API 直连对比（Gemini / 百炼 / 方舟） | — |
| `asr-benchmarking` | research | 服务与模型的评测和 API 集成（音频客观分析、术语锚点） | `scripts/transcribe_multi.py`, `scripts/analyze_transcripts.py` |
| `transcription-quality-evaluation` | research | 录音转写产品/引擎端到端对比评测（2×2 音频×引擎、ffmpeg 分析） | `scripts/analyze_srt.py` |

## 安装

### 作为 Hermes skill 安装

保持目录结构整体拷入 `~/.hermes/skills/`（会与现有分类目录合并）：

```bash
rsync -a asr-transcription-skills/ ~/.hermes/skills/
```

或单独安装某个 skill（如 `course-transcribe`）：

```bash
mkdir -p ~/.hermes/skills/note-taking
cp -r note-taking/course-transcribe ~/.hermes/skills/note-taking/
```

### 单独使用脚本

所有 Python 脚本零依赖（标准库 + ffmpeg），`python3 script.py` 直接跑。

## 密钥约定

- API key **一律放脚本同目录的 `*_key.txt`**（如 `gemini_key.txt`、`bailian_key.txt`），一行一个
- 仓库 `.gitignore` 已排除 `*_key.txt` / `*.key` / `keys/`，**不要把真实 key 提交进来**
- 脚本同时支持环境变量（`GEMINI_API_KEY` 等）作为备选

## 版本记录

- 2026-08：全部 skill 实机验证；Gemini 转写类脚本默认用 `gemini-3.6-flash`（`gemini-2.5-flash` 对 2026 年新用户已关闭）
- 2026-08：去除早期失败的自动切静音方案（AGC 抬噪问题），静音处理收敛到 `course-transcribe` 内置 `--mode` 选项