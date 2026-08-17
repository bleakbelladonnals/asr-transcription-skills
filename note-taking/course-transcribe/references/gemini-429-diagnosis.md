# Gemini 429 限流定位手册（2026-08-09 实测）

## 症状

验证/转写时 `gemini-3.6-flash` 反复 `HTTP 429`（脚本退避重试 5 次），随后出现 `HTTP 400: <!DOCTYPE html>`（GFE 拦截页）。等 45-60s 再试依然 429，提示的 "retry in Xs" 不断顺延。**这不是 key 失效也不是模型下线。**

## 错误签名（关键识别特征）

```json
{"error": {"code": 429,
  "message": "Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20, model: gemini-3.6-flash ...",
  "status": "RESOURCE_EXHAUSTED"}}
```

`model: <名字>` 点名的才是被限流的模型 —— **限流是模型级，不是 key 级**。免费层 flash 系约 20 请求/分钟/模型。

## 判定树（照此顺序排查）

1. `ps aux | grep -iE "transcribe|gemini|bailian"` 排除本机其他进程在消耗
2. `--list-models` 成功 **≠** 配额正常（models.list 是独立端点/指标，不走 generateContent 配额）
3. curl 文本探针打同模型 → 若 429：确认该模型配额耗尽
4. curl 音频探针打另一 flash 模型（如 gemini-3.5-flash）→ 若成功：回退路径成立

## curl 探针命令（key 在 ~/Documents/转写评测/8.7/gemini_key.txt，走代理 127.0.0.1:1082）

```bash
KEY=$(cat ~/Documents/转写评测/8.7/gemini_key.txt)

# 文本探针：测指定模型当前配额
curl -s -x http://127.0.0.1:1082 \
  "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent?key=$KEY" \
  -H "Content-Type: application/json" \
  -d '{"contents":[{"parts":[{"text":"说一个字"}]}]}'

# 音频探针：测备选模型（复用真实音频，验证 ASR 通路）
B64=$(base64 -i /tmp/test_20s.mp3 | tr -d '\n')
curl -s -x http://127.0.0.1:1082 \
  "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent?key=$KEY" \
  -H "Content-Type: application/json" \
  -d "{\"contents\":[{\"parts\":[{\"inline_data\":{\"mime_type\":\"audio/mpeg\",\"data\":\"$B64\"}},{\"text\":\"请逐字转写\"}]}],\"generationConfig\":{\"temperature\":0}}"
```

## 处置

| 现象 | 处置 |
|------|------|
| 同模型 429、他模型通 | 改 `MODEL_GEMINI`（2026-08-09 实测 gemini-3.5-flash 音频转写一次成功），或 `--engine bailian` |
| 全部模型 429 | key 级/日配额（RPD）耗尽 → 等次日重置，期间用百炼 |
| 429 后 HTML 400 | 限流副作用，等更久或换模型，勿判模型下线 |
| "retry in Xs" 反复顺延 | 动态估算；key 若被其他场景共用（Chrome Gemini 插件、其他 Hermes 会话、同学共享）会一直顺延，死等无用 |

## 环境备忘

- 本机系统 python3 是 3.9.6；脚本验证用 Hermes venv 的 3.11：`/Users/bleak/.hermes/hermes-agent/venv/bin/python3.11`
- `--list-models` 需要占位 audio 位置参数：`transcribe.py x.mp3 --list-models`
- 验证音频生成：`say -v Tingting "今天讲 Claude Code 和 MCP 的用法" -o /tmp/test_20s.aiff && ffmpeg -v error -i /tmp/test_20s.aiff -ac 1 -ar 16000 -b:a 64k -y /tmp/test_20s.mp3`
