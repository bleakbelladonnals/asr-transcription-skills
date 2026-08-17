---
name: course-transcribe
description: 课堂录音转文字一键流程。用户提到课程/会议录音转写、录音转文字、转写蓝本前置处理、音频转 txt/seg 时触发。技术栈固定：飞书安可录音豆（采集）+ Gemini API（主转写）+ 阿里百炼 qwen-audio-3.0-asr-flash（备选/交叉校对）。所有参数与踩坑均经 2026-08 实测验证，不要自行更换模型或接口。
---

# 课堂录音转文字（course-transcribe）

一条命令完成「课程录音 → 高质量中文转写文本」，术语准确优先，成本趋近 0（免费额度）。

## 触发条件

- 用户提到：课程录音转写 / 录音转文字 / 把录音转成文本 / 转写后做复习蓝本
- 输入一般是录音豆导出的 OGG/MP3（存于 `~/Documents/luyinwenjian/<日期>/`）

## 技术栈（2026-08 实测定案，勿改）

| 环节 | 工具 | 角色 |
|------|------|------|
| 采集 | 飞书安可录音豆（硬件） | 录音（0 断录已验证；弃用钉钉A1录音卡 102 次断录） |
| 主转写 | Gemini `gemini-3.6-flash` | 免费层主力，15 分钟/段，约 40-80 分钟转完 5 小时课 |
| 备选/校对 | 百炼 `qwen-audio-3.0-asr-flash` | 5 分钟/段（服务端上限 300s），5 小时课约 20-30 分钟 |
| 热词 | 百炼即时热词 / Gemini prompt 术语表 | 免费，生僻术语纠偏 |

> ⚠️ **模型选型实测结论（2026-08）**：百炼**不要用旧模型 qwen3-asr-flash**——它无热词（预编译被服务端拒绝 `preprocess service not found`、即时热词参数被静默忽略）、术语常错（Claude Code → Cloud Code）。`qwen-audio-3.0-asr-flash` 全面更优：模型更强 + 热词生效 + 响应自带句子级毫秒时间戳。gemini-2.5-flash 对 2026 年新用户已下线（404），勿用教程旧模型名。

## 快速开始

```bash
# 1. 前置：key 文件（一次性）
#    scripts/ 目录下放 gemini_key.txt（Google AI Studio 获取，需代理）和 bailian_key.txt（sk- 开头）
#    或用 --key-file / --gemini-key-file / --bailian-key-file 指定已有 key

# 2. 主转写（默认 Gemini，5 小时课约 1 小时）
python3 transcribe.py "~/Documents/转写评测/8.7/录音.ogg"

# 3. 备选/交叉校对
python3 transcribe.py 录音.ogg --engine bailian              # 百炼单独转
python3 transcribe.py 录音.ogg --engine compare              # 双引擎 + 锚点术语对比报告
```

## 完整工作流

### 第 1 步：录音采集（硬件，课前）
1. 录音豆放**讲台/离声源 1-2 米**（独立设备，不依赖手机位置）
2. 课后导出音频（OGG/MP3 均可，脚本自动处理）
3. 脚本内置**断录检测**（分帧 RMS：0.5s 帧，相邻帧骤降 >20dB 计数）——检测到疑似断录会警告，漏录内容转写救不回，宁可重录

### 第 2 步：音频预处理（脚本自动）
- ffmpeg 统一转 **16kHz 单声道 mp3 64kbps**（ASR 标准输入）
- 分段：Gemini **15 分钟/段**（规避免费层 TPM/请求体限制）；百炼 **5 分钟/段**（qwen-audio-3.0-asr-flash 服务端硬上限 300s，超了报 `AUDIO_DURATION_TOO_LONG`）
- 分段**串行**调用（免费层并发会互相限流）

### 第 1.5 步：噪音段裁剪（可选，转写前先问用户录音是否有大段空场）
- 工具：`~/Documents/工具脚本/noise_handler.py`（零依赖：标准库+ffmpeg）
- 四种动作：`analyze` 音量分析给阈值建议 / `detect` 只列低音量段时间戳 / `cut -o 输出` 裁剪拼接 / `silence -o 输出` 静音保时长
- **绝对静音法**：`-t -35 -d 2`（默认），适合有课间休息/无人声空场的录音
- **相对峰值法**：`-r 25`（低于峰值 25dB 算低音量段），适合无绝对静音但主讲人（近场）与讨论声（远场）音量差大的录音——先 `analyze` 看峰值，再定相对值
- ⚠️ 2026-08 实测：8.13 上午/下午 ogg 全程 mean -27~-34dB 无静音段，-r 25 检出 177 段全是 <25s 句间停顿（主讲人几乎全程在说话），**无大段空场 → 不需要裁剪**。先跑 detect 确认有没有可裁剪段再动手，别盲裁
- ⚠️ 若噪音是**嘈杂人声**（下课喧哗/讨论，音量不低），能量法失效 → 用 trim_smart.py（Gemini 预听定位，见下）
- ⚠️ brew ffmpeg 8.1 无 libvorbis、原生 vorbis/opus 编码器标记 experimental 报错——ogg 输出统一用 `-c:a libopus`

### 第 1.75 步：省云转写额度（用户明确要"省 API 额度"时用）
- 工具：`~/Documents/工具脚本/trim_smart.py`（零依赖：标准库+ffmpeg+Gemini key）
- **原理**：Gemini 免费层"预听"10 分钟段（0 成本），判断每段是否有主讲人讲课内容（JSON 返回），裁掉课间/课前闲聊/无主题嘈杂讨论，精简音频再上传飞书妙记/钉钉听记——省按月云转写额度（用户 1300 分钟/月）
- 用法：`python3 trim_smart.py 录音.ogg`（只定位出报告）→ 确认后 `python3 trim_smart.py 录音.ogg -o 精简版.ogg`（裁剪）
- 参数：`--seg-min 10`（默认；3-4h 建议 10）、`--mode loose`（保留所有有人讲话段，只删纯空场；默认 strict 只留讲课）、`--margin 0.5`、`--key-file`（默认找 ~/Documents/转写评测/8.7/gemini_key.txt）
- 输出：`<前缀>.content.txt` 报告（各段判定+摘要+有价值时间轴）+ `.content.json` 结构化 + `-o` 裁剪音频
- 断点续传：`<前缀>.cache/listen_NNN.json`，中断重跑自动跳过；单段失败按有内容处理不致命（2026-08 实测第 14 段遇 ConnectionReset 导致整进程退出，已修）
- **2026-08 实测**：gemini-3.6-flash 判定精准（能识别段内边界如"前83秒讲课，后段课间"、"中间接听电话除外"）；8.13 上午 2.33h → 有效 1:32:32（66.2%），裁掉 34%；14 段全量约 25 分钟（免费层限流 ~2 分钟/段，**必须串行**，并发互限流）
- ⚠️ key 位置：`~/Documents/转写评测/8.7/gemini_key.txt`（skill scripts/ 下没有 key 文件）
- ⚠️ Gemini 免费层模型级限流：3.6-flash 持续 429 时换 3.5-flash（改脚本 MODEL 常量）

### 第 3 步：Gemini 主转写（脚本自动）
- 模型 `gemini-3.6-flash`，端点 `POST /v1beta/models/{model}:generateContent?key=`
- `generationConfig.temperature = 0`（杜绝发挥），逐字转写 prompt（保留口语词/英文术语原样）
- 429/503（限流/繁忙）指数退避重试：15s/30s/45s/60s/75s
- 热词：无热词 API，术语表写进 prompt（`--hotwords`），实测能把 Claude Code 从 Cloud Code 纠回

### 第 4 步：百炼备选/交叉校对（脚本自动）
- 模型 `qwen-audio-3.0-asr-flash`，必须用 dashscope SDK 传**本地文件路径**（OpenAI 兼容模式只支持公网 URL 且请求体限 6.29MB）
- 必传 `format="mp3", sample_rate="16000"`（缺了报 `UNSUPPORTED_FORMAT: format is empty`）
- `asr_options={"enable_itn": True}`（数字输出 35% 而非"百分之三十五"）
- 即时热词 `vocabulary={"Claude Code": 4}`（免费，权重 1-5 推荐 4，50=超级热词最多 50 个）
- 响应解析：新模型 `output.text` + `output.output.sentence`（毫秒时间戳）；兼容旧模型 choices 结构
- 非重试类错误（InvalidApiKey/Throttling/额度）直接报错不空转

### 第 5 步：交叉校对（--engine compare）
- Gemini 15min 段 + 百炼 5min 段全量跑，输出 `<前缀>.compare.txt`：锚点术语（Claude Code、MCP、Anthropic、Codex 等 10 个）缺失对比 + 双引擎全文
- 已知各家盲区：飞书妙记 Claude Code → Clang/Clash；qwen3-asr-flash → Cloud Code；Gemini/百炼新版在干净音频上全对

### 第 6 步：输出
- `<前缀>.txt` 全文 + `<前缀>.seg.txt` 段级时间标记（百炼用句子级毫秒时间戳）
- 断点续传：成功段缓存到 `<前缀>.cache/`，中断后重跑自动跳过；失败段不缓存，重跑自动重试
- 如需 SRT：录音豆硬件自带（飞书妙记导出标准 SRT），API 转写输出纯文本

## 参数速查

```bash
python3 transcribe.py 输入音频 [选项]
  --engine gemini|bailian|compare   引擎（默认 gemini）
  --prefix 前缀                     输出前缀（默认音频名）
  --seg-min 分钟                    分段（gemini 默认 15 / bailian 默认 5）
  --hotwords "Claude Code:4,MCP:3"  热词，逗号分隔 词:权重
  --hotwords-file 路径              热词文件，每行 词:权重（或裸词=权重4）
  --key-file 路径                   单一引擎 key 文件
  --gemini-key-file / --bailian-key-file   compare 模式各自的 key 文件
  --no-resume / --no-dropout-check  关闭断点续传 / 断录检测
  --list-models                     模型时效检查（gemini 走 API 实测）
```

## 错误处理

| 现象 | 处理 |
|------|------|
| Gemini 429/503 | 自动指数退避重试 5 次（15s 起）；**429 是模型级配额**——错误点名限流模型，换同系 flash（如 gemini-3.5-flash）即可恢复，或换百炼引擎 |
| Gemini 404 "no longer available" | 模型下线，`--list-models` 查看可用模型后更新脚本 MODEL_GEMINI |
| Gemini 400 返回 HTML 错误页 | 限流频繁触发 GFE 风控（HTML 而非 JSON），**不是模型下线**；等 1-2 分钟或换模型/换引擎 |
| Gemini 429 持续不恢复 | 免费层配额是**模型级独立池**：3.6-flash 超限不影响 3.5-flash。换模型或百炼引擎，勿死等 |
| 429 风暴后的 HTML 400 | 限流副作用非模型下线（GFE 返回 `<!DOCTYPE html>` 400 页，脚本判死）。等更久或换模型，勿误判 |
| 百炼 `AUDIO_DURATION_TOO_LONG` | 段超过 300s，自动降段或减小 --seg-min |
| 百炼 `UNSUPPORTED_FORMAT` | 缺 format 参数（脚本已内置） |
| 百炼 `InvalidApiKey` | compare 模式 key 混用（--key-file 只给一个引擎），改用 --gemini-key-file/--bailian-key-file |
| 检测到断录 | 警告输出，回听确认，必要时重录 |
| dashscope 未安装 | `python3 -m venv /tmp/transcribe-venv && /tmp/transcribe-venv/bin/pip install dashscope`，用该 venv 的 python 跑 |

## Gemini 配额排查（2026-08 实测）

- **配额是模型级的，不是 key 级的**：429 错误里的 `generate_content_free_tier_requests, limit: 20` 表示**该模型**每分钟 20 次；一个模型超限不影响其他模型（3.6-flash 持续 429 时 3.5-flash 实测正常转写）
- **"Please retry in Xs" 是动态倒计时，可能一直不恢复**：连续多轮等待后仍 429，说明撞了日限（RPD）或配额被其他场景消耗（浏览器插件、其他会话），**不要死等**
- **排查方法（curl A/B 对照）**：同 key 换模型发请求——换模型后正常 = 模型级限流；全 429 = key 级问题
- **查看配额**：AI Studio 页面 `https://aistudio.google.com/rate-limits`（登录后按模型看 RPM/TPM/RPD）；429 错误自带 `https://ai.dev/rate-limit` 显示实时恢复倒计时
- **临时兜底**：`MODEL_GEMINI` 改 `gemini-3.5-flash`（同为免费层、实测可用）或直接 `--engine bailian`（不受 Gemini 配额影响）

## 验证（安装后必跑一次）

```bash
# 20 秒测试音频（say 命令生成中文语音）
say -v Tingting "今天讲 Claude Code 和 MCP 的用法" -o /tmp/test_20s.aiff
ffmpeg -v error -i /tmp/test_20s.aiff -ac 1 -ar 16000 -b:a 64k -y /tmp/test_20s.mp3
HTTPS_PROXY=http://127.0.0.1:1082 HTTP_PROXY=http://127.0.0.1:1082 python3 transcribe.py /tmp/test_20s.mp3 --seg-min 1 --prefix /tmp/test_out
# 期望：断录检测通过、1 段转写成功、输出 /tmp/test_out.txt + .seg.txt
```

## 注意事项（踩坑清单，2026-08 实测）

1. **模型时效**：API 模型会下线。`--list-models` 确认后再用；文档示例模型可能已过期（gemini-2.5-flash 已对新手关闭）
2. **Gemini 免费层**：RPM/TPM/RPD 限制 + 偶发 503 high demand，串行 + 退避重试；一天多次转 5 小时课可能撞日限额，分开转或换百炼。**429 是模型级而非 key 级**：错误形如 "Quota exceeded ... limit: 20, model: gemini-3.6-flash"，点名限流模型——换同系 flash 立即恢复（2026-08-09 实测 3.6-flash 全天 429 时 3.5-flash 音频转写一次成功）。`--list-models` 走独立端点，成功≠配额正常
3. **百炼 300s 上限**（qwen-audio-3.0-asr-flash）：5 分钟段最稳；旧模型 qwen3-asr-flash 是 240s
4. **qwen3-asr-flash 无热词**：预编译被服务端拒绝；即时热词参数被忽略（抓包确认进了请求体但无效）——换 qwen-audio-3.0-asr-flash
5. **百炼 OpenAI 兼容模式**：只支持公网 URL；请求体 6.29MB 上限；base64/data URL 无效
6. **dashscope SDK dict 响应**：新版返回 dict，`output["choices"][0]["message"]["content"][0]["text"]`；qwen-audio-3.0-asr-flash 是 `output["text"]`——用 `.text` 属性访问会 AttributeError 导致重试空转
7. **串行调用**：免费层并发互限流
8. **录音可靠性**：转写前断录检测（分帧 RMS）；漏录救不回
9. **热词文本规范**：≤15 字符（含非 ASCII 时）；纯 ASCII 空格分段 ≤7；权重 1-5（推荐 4）或 50（超级热词 ≤50 个）；热词免费
10. **网络**：Gemini 需要代理，且 **urllib 不读 macOS 系统代理设置——必须显式 `export HTTPS_PROXY=http://127.0.0.1:1082 HTTP_PROXY=http://127.0.0.1:1082`** 再跑（curl 加 `-x http://127.0.0.1:1082`）；百炼国内直连
11. **--list-models 需要占位音频参数**：argparse 强制 audio 位置参数，须 `python3 transcribe.py x.mp3 --list-models` 才能列出模型
11. **429 风暴会伪装成 400**：连续 429 后 Google 边缘（GFE）返回 HTML 错误页（HTTP 400，body 是 `<!DOCTYPE html>`），脚本只重试 429/503 所以直接判死报 "Gemini HTTP 400"——这是限流副作用不是模型下线。429 提示的 "retry in Xs" 是动态估算：key 若被其他场景共用（浏览器插件/其他会话）会不断顺延，别死等，直接换模型或换百炼。定位手册见 references/gemini-429-diagnosis.md

## 关键文件

- `scripts/transcribe.py`：一键转写脚本（零第三方依赖，仅标准库+ffmpeg；百炼引擎需 dashscope SDK）
- `references/gemini-429-diagnosis.md`：Gemini 429 限流定位手册（curl 探针命令 + 判定树 + 换模型回退）
- key 文件：`gemini_key.txt` / `bailian_key.txt`（脚本同目录，一行一个 key）
- 相关资产：`~/Documents/转写评测/8.7/` 下有 benchmark_eval.py（评测）、anchors.json（锚点词表）、Benchmark设计方案.md
- `references/github-release-checklist.md`：本 skill 发布为 GitHub 公开 repo 的安全清单（key 自检、.gitignore、git 身份）
