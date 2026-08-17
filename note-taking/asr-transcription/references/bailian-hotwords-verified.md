# 百炼热词三路实测（2026-08，含抓包证据）

> 实测环境：dashscope SDK 1.26.6、8.7 课程录音 60s 片段（含 2 处 "Claude Code" + 2 处 "Codex"）、用户百炼 key。
> 结论先行：**qwen3-asr-flash 无热词能力（两路全死）；qwen-audio-3.0-asr-flash 即时热词实测生效，且模型本身更强**。

## 实测矩阵

| 模型 | 热词方式 | 结果 |
|---|---|---|
| qwen3-asr-flash | 预编译（VocabularyService） | ❌ HTTP 400 `InvalidParameter: preprocess service not found for 'qwen3-asr-flash'` |
| qwen3-asr-flash | 即时（parameters.vocabulary） | ❌ 静默忽略。抓包确认 `"parameters": {"vocabulary": {"Claude Code": 4}}` 进了请求体，转写结果与无热词逐字相同（Claude Code → **Cloud Code 2/2 全错**） |
| qwen3-asr-flash | 无热词 | ❌ Claude Code → Cloud Code 2/2 全错（本模型对 Claude Code 的基线就很差） |
| **qwen-audio-3.0-asr-flash** | 即时热词 | ✅ Claude Code 2/2 + Codex 2/2 全对 |
| **qwen-audio-3.0-asr-flash** | 无热词 | ✅ Claude Code 2/2 全对（模型本身升级，比 qwen3-asr-flash 强） |

结论：qwen-audio-3.0-asr-flash 上热词是锦上添花（模型已对），但对更生僻/嘈杂场景有价值（权重影响输出，如 Codex 大小写受 weight 影响）。

## qwen-audio-3.0-asr-flash 调用要点（与 qwen3-asr-flash 的差异）

```python
resp = dashscope.MultiModalConversation.call(
    model="qwen-audio-3.0-asr-flash",
    messages=[{"role": "user", "content": [{"audio": "本地.mp3"}]}],
    result_format="message",
    format="mp3",            # 必需！缺失报 UNSUPPORTED_FORMAT: format is empty
    sample_rate="16000",     # 必需
    asr_options={"enable_itn": True},
    vocabulary={"Claude Code": 4, "Codex": 4},   # 即时热词，可选
)
```

- **响应结构不同**：成功时 `resp.output` 顶层是 `{"text": 全文, "output": {"sentence": {"begin_time": ms, "end_time": ms, "text": ...}}, "usage": {"duration": 秒}}`——**不是** choices 结构；解析先查 `output["text"]`，兼容旧结构 `output["choices"][0]["message"]["content"][0]["text"]` 兜底
- **sentence 时间戳是段级**（一段一个对象，begin/end 是毫秒、相对该段输入音频），可拼 seg 标记 `[mm:ss - mm:ss]`
- **服务端处理上限 300 秒**：10 分钟段报 `AUDIO_DURATION_TOO_LONG: audio duration (600000.0ms) over service process (300s)`；5 分钟（300s）正好 OK。旧模型 qwen3-asr-flash 是 240s（300s 必报 too long）
- **计费**：0.00022 元/秒（≈0.79 元/小时），免费额度 36,000 秒（10 小时，90 天有效），**仅华北2（北京）地域有免费额度**；qwen3-asr-flash 同价同 10h 免费（北京/弗吉尼亚/新加坡）
- 官方文档入口：help.aliyun.com/zh/model-studio/qwen-speech-recognition（重定向到非实时语音识别指南）；热词文档：help.aliyun.com/zh/model-studio/improve-asr-accuracy

## 热词规则（官方文档 + SDK 源码确认）

- **即时热词**：`parameters.vocabulary` dict `{"词": 权重}`；权重 [1,5]（推荐 4，5=强制）或 **50=超级热词**（召回大幅提升，最多 50 个）；单请求 ≤2000 词；**免费**
- **预编译热词**：`dashscope.audio.asr.VocabularyService`（`create_vocabulary(target_model, prefix, vocabulary=[{"text":..., "weight":4}])` → vocabulary_id，list/query/update/delete 齐全）；每账号 ≤10 个列表；转写时传 vocabulary_id；热词表与识别必须同账号
- 热词文本规范：含非 ASCII 字符时总长 ≤15 字符；纯 ASCII 按空格分段 ≤7 段；必须是真实词语（"Claude Code" 合规）
- 文档列的支持模型是 **Qwen-Audio-3.0-ASR-Flash 系列**（qwen-audio-3.0-asr-flash / -streaming / -filetrans、Fun-ASR、Paraformer）——**qwen3-asr-flash 不在列表**（实测确证）
- 预编译+即时同时配置时仅即时生效；热词与识别接口需同一账号
- ⚠️ 文档要求热词用北京地域 key + `{WorkspaceId}.cn-beijing.maas.aliyuncs.com` base URL；但本次实测**默认地域（dashscope.aliyuncs.com）即时热词也生效**——非流式同步接口未强制北京

## Gemini 侧对照（热词需求）

- Gemini 无热词 API；**prompt 术语表实测有效**：把 `【术语表：以下专有名词必须按给出形式准确转写，不得改写/音译】- Claude Code（不是 Cloud Code、Claw、Clang）...` 追加进逐字转写 prompt
- 实测同段音频：Gemini 无术语表时曾把 Claude Code 错成 Cloud Code；带术语表 2/2 全对。术语本来就对的场景无副作用 → **建议默认带术语表**
- Gemini 免费层高峰会报 **503 "This model is currently experiencing high demand"**——重试逻辑必须同时处理 429 和 503

## 调研方法备忘（阿里云文档抓取）

- help.aliyun.com 是 SPA：任意 URL 都返回 HTTP 200 壳页，必须用浏览器渲染 + `document.querySelector('article')` 或 JS 提取正文；目录链接的 href 才是真 slug
- dashscope SDK 源码：GitHub `dashscope/dashscope-sdk-python`（org 是 dashscope，不是 aliyun）；PyPI JSON API `pypi.org/pypi/dashscope/json` 可拿版本
- 验证"参数是否被服务端忽略"的最快方法：monkeypatch `requests.Session.post` 打印请求体（`data` 参数），对比有无该参数时的输出
