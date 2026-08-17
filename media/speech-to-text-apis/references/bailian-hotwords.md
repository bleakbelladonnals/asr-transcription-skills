# 百炼 ASR 热词（hotword）机制 — 2026-08 源码+官方文档双验证

> 验证来源：dashscope SDK 1.26.6 源码（pip download wheel 解包 grep）、dashscope/dashscope-sdk-python GitHub 仓库 samples/tests、阿里云官方文档「提升识别准确率」页（help.aliyun.com/zh/model-studio/improve-asr-accuracy）。
> 结论一句话：**热词免费且有效，但当前主用的 qwen3-asr-flash 不在支持列表，需换 Qwen-Audio-3.0-ASR-Flash 系列 + 北京地域 key。**

## 三种提升准确率的方式

| 方式 | 原理 | 配置 | 适用 |
|---|---|---|---|
| 预编译热词 | 预先建带权重的词表，解码时提升匹配概率 | 先建词表拿 `vocabulary_id`，识别时传入 | 词汇稳定、跨请求复用（产品名/医学术语） |
| 即时热词 | 请求内联带权重的词 | `parameters.vocabulary` 直接传 dict | 临时性、会话级（人名/临时术语） |
| 上下文增强 | 传对话历史/领域语料，模型用上下文修正 | 非实时走 `input.messages`（音频消息之前），实时走 `input.context` | 词汇动态变化、需要语境理解专名 |

预编译+即时同时配置时**仅即时生效**。

## 热词格式与权重

预编译（`VocabularyService.create_vocabulary`）：
```python
import dashscope
from dashscope.audio.asr import VocabularyService
dashscope.api_key = os.environ.get('DASHSCOPE_API_KEY')
dashscope.base_http_api_url = 'https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/api/v1'  # 北京地域

service = VocabularyService()
vocabulary_id = service.create_vocabulary(
    prefix='courseterms',                    # 仅数字+小写字母，<10 字符
    target_model="qwen-audio-3.0-asr-flash", # 必须与识别时模型一致，否则热词不生效
    vocabulary=[{"text": "Claude Code", "weight": 4, "lang": "en"}])
# 还有 list/query/update/delete_vocabulary；用完 delete 释放配额（每账号上限 10 个列表）
```

即时热词（识别请求 parameters 里传，无需预建）：
```json
{"parameters": {"vocabulary": {"张三": 5, "语音实验室": 50}}}
```

权重：`[1,5]`，推荐 4 起测；`50` = 超级热词（召回率大幅提升，上限 50 个/请求，仅 Qwen-Audio-3.0-ASR-Flash 系列支持）。
文本规范：含非 ASCII 时总字符 ≤15；纯 ASCII 时按空格分段 ≤7 段。"Claude Code"（2 段 ASCII）合规。

## ⚠️ 模型支持列表（关键坑）

支持热词的模型（文档明确列出，地域仅华北2北京/新加坡）：
- 实时：`qwen-audio-3.0-asr-flash-streaming`、`fun-asr-realtime`(含各日期版)、`paraformer-realtime-v2`
- 非实时：`qwen-audio-3.0-asr-flash-filetrans`、`qwen-audio-3.0-asr-flash`、`fun-asr-flash-2026-06-15`、`fun-asr`、`paraformer-v2`

**`qwen3-asr-flash` / `qwen3-asr-flash-filetrans` 不在列表**——这是本机当前主用的百炼模型（8.7 脚本），热词大概率不生效（服务端忽略或报错，未实测）。要用热词就得换 `qwen-audio-3.0-asr-flash`。

地域/账号要求：热词 API 与识别 API **必须同一账号**；需北京地域 API key + `{WorkspaceId}.cn-beijing.maas.aliyuncs.com` base URL（默认 `dashscope.aliyuncs.com` 的 key 不行）。这是额外配置门槛。

## 限制与计费
- 预编译列表：每账号 ≤10 个，所有模型共享
- 热词数量：Qwen-Audio-3.0 系列/Fun-ASR 主版本 ≤2000 个/请求；Paraformer 等 ≤500 个
- 超级热词（weight=50）≤50 个
- **全部免费**

## 相关 SDK 结构备忘
- `dashscope.audio.asr.VocabularyService`（audio/asr/vocabulary.py）— 预编译热词，默认 model="speech-biasing"
- `dashscope.audio.asr.AsrPhraseManager`（asr_phrase_manager.py）— **传统 ASR 专用**（model="asr"，走 fine-tunes `compile_asr_phrase`），返回 finetuned_output 作为 phrase_id，与 qwen3-asr 无关
- `MultiModalConversation.call` 无显式 asr_options 参数，全部走 **kwargs 透传
- Python SDK GitHub 仓库：`dashscope/dashscope-sdk-python`（不是 aliyun/dashscope）；离线查源码：`pip download dashscope --no-deps` 解包 grep

## 阿里云 help 文档研究技巧（通用）
- help.aliyun.com 是 SPA：**curl 任何 URL 都返回 200 壳页面**，HTTP 状态码不可信；真假 404 必须浏览器打开看标题/正文
- 文档 slug 从页面内链接 href 提取（browser_console 跑 `document.querySelectorAll('a')` 过滤关键词）
- 已确认的 slug：`improve-asr-accuracy`（提升识别准确率，含热词全文档）、`custom-hot-words`（预编译热词 API 参考）、`qwen-speech-recognition`（Qwen3-ASR FileTrans API，入口来自 QwenLM/Qwen3-ASR README）
