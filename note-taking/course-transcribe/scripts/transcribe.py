#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
transcribe.py — 课堂录音转文字一键脚本（course-transcribe skill 核心）
技术栈: 飞书安可录音豆（采集） + Gemini API（主转写） + 阿里百炼（备选/交叉校对）

用法:
    python3 transcribe.py 输入音频 [选项]

引擎选择:
    --engine gemini    主转写（默认）: gemini-3.6-flash，15 分钟/段
    --engine bailian   备选: qwen-audio-3.0-asr-flash，5 分钟/段（服务端上限 300 秒）
    --engine compare   双引擎交叉校对（两套都跑 + 锚点术语并排对比）

主要选项:
    --prefix 前缀            输出文件名前缀（默认: 音频文件名）
    --seg-min 分钟           分段分钟数（gemini 默认 15 / bailian 默认 5）
    --hotwords "词1:4,词2:3" 即时热词，逗号分隔 "词:权重"（权重 1-5，推荐 4；50=超级热词）
    --hotwords-file 路径     热词文件，每行一个 "词:权重"（或裸词，默认权重 4）
    --key-file 路径          单一引擎模式的 key 文件（默认脚本同目录 gemini_key.txt / bailian_key.txt）
    --gemini-key-file / --bailian-key-file   compare 模式各自的 key 文件
    --no-resume              关闭断点续传（默认开: <前缀>.cache/ 目录缓存已成功段）
    --no-dropout-check       关闭断录检测
    --list-models            列出可用模型并退出（gemini 走 API 实测；百炼给文档提示）

输出:
    <前缀>.txt              全文
    <前缀>.seg.txt          带段级时间标记
    compare 模式额外输出: <前缀>_gemini.txt / <前缀>_bailian.txt / <前缀>.compare.txt

依赖: 仅 Python 标准库 + ffmpeg/ffprobe；百炼引擎另需 dashscope SDK
      （无 uv 时: python3 -m venv /tmp/transcribe-venv && /tmp/transcribe-venv/bin/pip install dashscope）
"""

import argparse
import base64
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

# ---------------- 常量 ----------------

MODEL_GEMINI = "gemini-3.6-flash"          # 2026-08 实测可用；gemini-2.5-flash 对新用户已下线(404)
MODEL_BAILIAN = "qwen-audio-3.0-asr-flash" # 2026-08 实测：支持即时热词、上限 300 秒、带句子时间戳
BAILIAN_LEGACY = "qwen3-asr-flash"         # 旧模型：无热词(参数被忽略)、上限 240 秒、Claude Code 常错

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
BAILIAN_SEG_MAX = 300                      # qwen-audio-3.0-asr-flash 服务端处理上限（秒）

HERE = os.path.dirname(os.path.abspath(__file__))
GEMINI_KEY_FILE = os.path.join(HERE, "gemini_key.txt")
BAILIAN_KEY_FILE = os.path.join(HERE, "bailian_key.txt")

MIME_MAP = {
    ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wav": "audio/wav",
    ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".webm": "audio/webm",
    ".aac": "audio/aac", ".flac": "audio/flac", ".wma": "audio/x-ms-wma",
    ".opus": "audio/ogg", ".amr": "audio/amr", ".silk": "audio/silk",
}

DEFAULT_ANCHORS = [
    "Claude Code", "MCP", "Anthropic", "渐进式披露", "Codex",
    "VS Code", "token", "ChatGPT", "skill.md", "Agent",
]

VERBATIM_PROMPT = (
    "请将这段音频【逐字转写】为简体中文文本。要求：\n"
    "1. 一字不差地转写所有语音内容，包括口语词、重复、停顿语气词（嗯、啊、然后）\n"
    "2. 不要总结、不要修改、不要润色、不要翻译\n"
    "3. 英文术语（如 Claude Code、MCP、API、GitHub）按原样保留英文\n"
    "4. 说话人切换时用换行分隔，不要添加说话人标签\n"
    "5. 只输出转写文本，不要任何解释"
)

TERM_PROMPT_HEAD = (
    "\n\n【术语表：以下专有名词在本音频中会出现，必须按给出形式准确转写，"
    "不得改写、音译或按发音近似转写】\n"
)


# ---------------- 基础工具 ----------------

def log(msg):
    print(msg, flush=True)


def run_cmd(cmd, check=True, capture=True):
    return subprocess.run(cmd, capture_output=capture, text=capture, check=check)


def get_duration_sec(path):
    out = run_cmd(["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                   "-of", "csv=p=0", path])
    return float(out.stdout.strip())


def check_ffmpeg():
    for tool in ("ffmpeg", "ffprobe"):
        try:
            run_cmd([tool, "-version"], capture=True)
        except FileNotFoundError:
            print("错误: 未找到 %s。请先安装 ffmpeg: brew install ffmpeg" % tool)
            sys.exit(1)


def load_key(path, env_name, label):
    """key 读取顺序: 指定路径 > 脚本同目录默认文件 > 环境变量"""
    if path is None:
        path = GEMINI_KEY_FILE if env_name == "GEMINI_API_KEY" else BAILIAN_KEY_FILE
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            key = f.read().strip()
        if key:
            return key
    env_key = os.environ.get(env_name, "").strip()
    if env_key:
        return env_key
    print("错误: 未找到 %s API Key。" % label)
    print("  方式A: 创建 %s，粘贴 key 保存（一行）" % path)
    print("  方式B: 运行前设置环境变量 %s=你的key" % env_name)
    sys.exit(1)


def split_audio(path, seg_min, tmpdir):
    """ffmpeg 切成 <seg_min> 分钟一段（16kHz 单声道 64kbps mp3），返回 [(段文件, 起始秒)]"""
    dur = get_duration_sec(path)
    seg_sec = seg_min * 60
    segs = []
    start = 0.0
    n = 0
    while start < dur:
        n += 1
        out = os.path.join(tmpdir, "seg%03d.mp3" % n)
        run_cmd(["ffmpeg", "-v", "error", "-ss", "%.1f" % start, "-t", str(seg_sec),
                 "-i", path, "-ac", "1", "-ar", "16000", "-b:a", "64k", "-y", out])
        segs.append((out, start))
        start += seg_sec
    return segs


def check_dropout(path, frame_sec=0.5, drop_db=20.0, quiet_db=-40.0):
    """断录检测：分帧 RMS 能量分析（0.5s 帧，相邻帧骤降 >20dB 且当前帧接近静音计数）。
    正常电平骤降至近静音的跳变 >20dB 即疑似断录。返回 (断录次数, 最静帧dB)。"""
    frame_bytes = int(16000 * 2 * frame_sec)
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000",
           "-f", "s16le", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    prev_db = None
    dropouts = 0
    min_db = 0.0
    try:
        while True:
            chunk = proc.stdout.read(frame_bytes)
            if len(chunk) < frame_bytes:
                break
            samples = struct.unpack("<%dh" % (len(chunk) // 2), chunk)
            mean_sq = sum(s * s for s in samples) / len(samples)
            rms = math.sqrt(mean_sq)
            db = 20.0 * math.log10(rms / 32768.0) if rms > 0 else -90.0
            if db < min_db:
                min_db = db
            if prev_db is not None and (prev_db - db) > drop_db and db < quiet_db:
                dropouts += 1
            prev_db = db
    finally:
        proc.stdout.close()
        proc.wait()
    return dropouts, min_db


# ---------------- 热词 ----------------

def parse_hotwords(arg=None, path=None):
    """解析热词: "Claude Code:4,MCP:3" 或 文件每行 "词:权重"/裸词。返回 {"词": 权重}"""
    words = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" in line:
                    w, _, wt = line.rpartition(":")
                    words[w.strip()] = int(wt.strip())
                else:
                    words[line] = 4
    if arg:
        for item in arg.split(","):
            item = item.strip()
            if not item:
                continue
            if ":" in item:
                w, _, wt = item.rpartition(":")
                words[w.strip()] = int(wt.strip())
            else:
                words[item] = 4
    return words


def gemini_term_prompt(hotwords):
    """Gemini 无热词 API，把术语表写进 prompt 引导（实测能把 Claude Code 从 Cloud Code 纠回）"""
    if not hotwords:
        return ""
    lines = ["- %s" % w for w in hotwords]
    return TERM_PROMPT_HEAD + "\n".join(lines)


# ---------------- Gemini ----------------

def gemini_list_models(key):
    """列出 gemini 可用模型（模型时效检查用）"""
    url = "%s?key=%s&pageSize=200" % (GEMINI_API_BASE, key)
    req = urllib.request.Request(url, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    return [m.get("name", "") for m in result.get("models", [])]


def call_gemini(key, audio_path, mime, prompt, retries=5, timeout=300):
    with open(audio_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    body = {
        "contents": [{"parts": [
            {"inline_data": {"mime_type": mime, "data": data}},
            {"text": prompt},
        ]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 8192},
    }
    req = urllib.request.Request(
        "%s/%s:generateContent?key=%s" % (GEMINI_API_BASE, MODEL_GEMINI, key),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            text = "".join(p.get("text", "") for p in
                           result["candidates"][0]["content"]["parts"])
            if not text.strip():
                raise RuntimeError("Gemini 返回空文本")
            return text.strip()
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")[:500]
            except Exception:
                pass
            if e.code in (429, 503) and attempt < retries - 1:
                wait = 15 * (attempt + 1)
                log("    HTTP %d 限流/繁忙，等待 %ds 后重试 (%d/%d)"
                    % (e.code, wait, attempt + 1, retries))
                time.sleep(wait)
                continue
            if e.code in (404, 400) and ("not found" in err_body.lower()
                                         or "no longer available" in err_body.lower()
                                         or "model" in err_body.lower()):
                raise RuntimeError(
                    "模型 %s 不可用（可能已下线/未开通）。运行 --list-models 查看可用模型。%s"
                    % (MODEL_GEMINI, err_body[:200]))
            raise RuntimeError("Gemini HTTP %d: %s" % (e.code, err_body[:200]))
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                log("    网络错误(%s)，%ds 后重试 (%d/%d)"
                    % (getattr(e, "reason", e), 10 * (attempt + 1), attempt + 1, retries))
                time.sleep(10 * (attempt + 1))
                continue
            raise
    raise RuntimeError("Gemini 重试次数耗尽")


# ---------------- 百炼 ----------------

def import_dashscope():
    try:
        import dashscope  # noqa: F401
        return dashscope
    except ImportError:
        print("错误: 百炼引擎需要 dashscope SDK（未安装）。")
        print("  安装方式: python3 -m venv /tmp/transcribe-venv && "
              "/tmp/transcribe-venv/bin/pip install dashscope")
        print("  运行方式: /tmp/transcribe-venv/bin/python3 transcribe.py ...")
        sys.exit(1)


def call_bailian(key, audio_path, vocabulary=None, retries=4):
    """qwen-audio-3.0-asr-flash 转写。返回 (text, sentence_dict or None)"""
    dashscope = import_dashscope()
    dashscope.api_key = key
    messages = [{"role": "user", "content": [{"audio": audio_path}]}]
    kw = dict(
        model=MODEL_BAILIAN, messages=messages, result_format="message",
        format="mp3", sample_rate="16000",  # qwen-audio-3.0-asr-flash 必需
        asr_options={"enable_itn": True},   # 数字输出 35% 而非"百分之三十五"
    )
    if vocabulary:
        kw["vocabulary"] = vocabulary      # 即时热词（免费，权重 1-5 或 50）
    for attempt in range(retries):
        try:
            resp = dashscope.MultiModalConversation.call(**kw)
            if resp.status_code == 200:
                out = resp.output or {}
                # 新模型: output.text + output.output.sentence（带毫秒时间戳）
                text = out.get("text")
                sentence = None
                if isinstance(out.get("output"), dict):
                    sentence = out["output"].get("sentence")
                if not text:
                    # 兼容旧模型 choices 结构
                    try:
                        content = out["choices"][0]["message"]["content"][0]
                        text = content.get("text") or content["text"]
                    except Exception:
                        raise RuntimeError("百炼响应解析失败: %s" % str(out)[:200])
                return text.strip(), sentence
            err_code = getattr(resp, "code", None)
            err_msg = getattr(resp, "message", None)
            if err_code in ("AUDIO_DURATION_TOO_LONG",) or "too long" in str(err_msg).lower():
                raise RuntimeError(
                    "音频超过服务端处理上限(%ds)。当前分段过长，请用更小的 --seg-min"
                    % BAILIAN_SEG_MAX)
            # 额度/限流类错误不空转重试
            if err_code in ("Throttling", "Throttling.RateQuota", "InvalidApiKey",
                            "InvalidParameter", "ModelNotFound", "UnsupportedModel") \
                    or (resp.status_code in (401, 403)):
                raise RuntimeError("百炼 %s: %s（非重试类错误）" % (err_code, err_msg))
            if attempt < retries - 1:
                wait = 10 * (attempt + 1)
                log("    百炼失败(%s %s)，%ds 后重试 (%d/%d)"
                    % (err_code, err_msg, wait, attempt + 1, retries))
                time.sleep(wait)
                continue
            raise RuntimeError("百炼重试耗尽: %s %s" % (err_code, err_msg))
        except SystemExit:
            raise
        except RuntimeError:
            raise
        except Exception as e:
            if attempt < retries - 1:
                wait = 10 * (attempt + 1)
                log("    百炼异常(%s)，%ds 后重试 (%d/%d)" % (e, wait, attempt + 1, retries))
                time.sleep(wait)
                continue
            raise


# ---------------- 断点续传 ----------------

def load_cached(cache_dir, engine, i):
    p = os.path.join(cache_dir, "%s_%03d.txt" % (engine, i))
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return f.read()
    return None


def save_cache(cache_dir, engine, i, text):
    os.makedirs(cache_dir, exist_ok=True)
    with open(os.path.join(cache_dir, "%s_%03d.txt" % (engine, i)),
              "w", encoding="utf-8") as f:
        f.write(text)


# ---------------- 输出 ----------------

def fmt_ts(sec):
    sec = max(0, int(sec))
    return "%02d:%02d" % (sec // 60, sec % 60)


def write_outputs(prefix, segs_results, engine, seg_min):
    """segs_results: [(段号, 起始秒, 文本, sentence_or_None)]"""
    full_lines = []
    seg_lines = []
    for i, start_sec, text, sentence in segs_results:
        full_lines.append(text)
        if sentence and isinstance(sentence, dict):
            b = (start_sec + sentence.get("begin_time", 0) / 1000.0)
            e = (start_sec + sentence.get("end_time", 0) / 1000.0)
            if e <= start_sec:
                e = start_sec + seg_min * 60.0
            mark = "===== [%s - %s] 段 %d =====" % (fmt_ts(b), fmt_ts(e), i)
        else:
            mark = "===== [%s - %s] 段 %d =====" % (
                fmt_ts(start_sec), fmt_ts(start_sec + seg_min * 60), i)
        seg_lines.append("\n%s\n%s" % (mark, text))
    with open(prefix + ".txt", "w", encoding="utf-8") as f:
        f.write("\n\n".join(full_lines))
    with open(prefix + ".seg.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(seg_lines))
    log("  全文: %s.txt" % prefix)
    log("  分段: %s.seg.txt" % prefix)


def check_anchors(text, anchors):
    return [a for a in anchors if a not in text]


def write_compare(prefix, gemini_text, bailian_text, anchors):
    out = ["# 双引擎交叉校对（Gemini vs 百炼）\n"]
    g_missing = check_anchors(gemini_text, anchors)
    b_missing = check_anchors(bailian_text, anchors)
    out.append("## 锚点术语检查")
    out.append("Gemini 缺失: %s" % (", ".join(g_missing) if g_missing else "无（全部命中）"))
    out.append("百炼 缺失: %s" % (", ".join(b_missing) if b_missing else "无（全部命中）"))
    out.append("\n## Gemini 全文\n")
    out.append(gemini_text)
    out.append("\n\n## 百炼全文\n")
    out.append(bailian_text)
    with open(prefix + ".compare.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    log("  校对: %s.compare.txt" % prefix)


# ---------------- 转写编排 ----------------

def run_gemini(args, key, segs, seg_min):
    mime = MIME_MAP.get(os.path.splitext(args.audio)[1].lower(), "audio/mpeg")
    prompt = VERBATIM_PROMPT + gemini_term_prompt(args.hotwords)
    cache_dir = args.prefix + ".cache" if not args.no_resume else None
    results = []
    total = len(segs)
    for i, (seg_path, start_sec) in enumerate(segs, 1):
        cached = load_cached(cache_dir, "gemini", i) if cache_dir else None
        if cached is not None:
            log("  [%d/%d] 段 %d 已缓存，跳过" % (i, total, i))
            results.append((i, start_sec, cached, None))
            continue
        mm = int(start_sec // 60)
        ss = int(start_sec % 60)
        log("  [%d/%d] Gemini 转写 %02d:%02d 开始的段落..." % (i, total, mm, ss))
        try:
            text = call_gemini(key, seg_path, mime, prompt)
            if cache_dir:
                save_cache(cache_dir, "gemini", i, text)
        except Exception as e:
            log("  段 %d 失败: %s" % (i, e))
            text = "[段 %d 转写失败: %s]" % (i, e)
        results.append((i, start_sec, text, None))
    write_outputs(args.prefix, results, "gemini", seg_min)


def run_bailian(args, key, segs, seg_min):
    cache_dir = args.prefix + ".cache" if not args.no_resume else None
    results = []
    total = len(segs)
    for i, (seg_path, start_sec) in enumerate(segs, 1):
        cached = load_cached(cache_dir, "bailian", i) if cache_dir else None
        if cached is not None:
            log("  [%d/%d] 段 %d 已缓存，跳过" % (i, total, i))
            results.append((i, start_sec, cached, None))
            continue
        mm = int(start_sec // 60)
        ss = int(start_sec % 60)
        log("  [%d/%d] 百炼转写 %02d:%02d 开始的段落..." % (i, total, mm, ss))
        try:
            text, sentence = call_bailian(key, seg_path, args.hotwords or None)
            if cache_dir:
                save_cache(cache_dir, "bailian", i, text)
        except Exception as e:
            log("  段 %d 失败: %s" % (i, e))
            text, sentence = "[段 %d 转写失败: %s]" % (i, e), None
        results.append((i, start_sec, text, sentence))
    write_outputs(args.prefix, results, "bailian", seg_min)


def main():
    parser = argparse.ArgumentParser(description="课堂录音转文字一键脚本")
    parser.add_argument("audio", help="输入音频文件路径")
    parser.add_argument("--engine", choices=["gemini", "bailian", "compare"],
                        default="gemini")
    parser.add_argument("--prefix", default=None)
    parser.add_argument("--seg-min", type=int, default=None)
    parser.add_argument("--hotwords", default=None)
    parser.add_argument("--hotwords-file", default=None)
    parser.add_argument("--key-file", default=None,
                        help="单一引擎模式下的 key 文件（gemini 引擎→gemini key；bailian 引擎→百炼 key）")
    parser.add_argument("--gemini-key-file", default=None,
                        help="compare 模式下 Gemini key 文件（默认: 脚本同目录 gemini_key.txt）")
    parser.add_argument("--bailian-key-file", default=None,
                        help="compare 模式下百炼 key 文件（默认: 脚本同目录 bailian_key.txt）")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--no-dropout-check", action="store_true")
    parser.add_argument("--list-models", action="store_true")
    args = parser.parse_args()

    check_ffmpeg()

    if not os.path.exists(args.audio):
        print("错误: 音频不存在: %s" % args.audio)
        sys.exit(1)

    args.hotwords = parse_hotwords(args.hotwords, args.hotwords_file)

    # 模型时效检查
    if args.list_models:
        if args.engine in ("bailian", "compare"):
            print("百炼模型可用性以官方文档为准: https://help.aliyun.com/zh/model-studio/models")
            print("本脚本模型: %s（上限 %ds）；旧模型 %s（无热词，勿用）"
                  % (MODEL_BAILIAN, BAILIAN_SEG_MAX, BAILIAN_LEGACY))
        if args.engine in ("gemini", "compare"):
            key = load_key(args.key_file, "GEMINI_API_KEY", "Gemini")
            try:
                models = gemini_list_models(key)
                hits = sorted(set(m for m in models
                                  if "flash" in m.lower() or "pro" in m.lower()))
                print("Gemini 可用模型（含 flash/pro）:")
                for m in hits[:40]:
                    print("  ", m)
                print("本脚本模型: %s" % MODEL_GEMINI)
            except Exception as e:
                print("列出 Gemini 模型失败: %s" % e)
        return

    # 分段默认值（compare 模式两引擎各用最优段长）
    if args.seg_min is not None:
        seg_min = args.seg_min
    elif args.engine == "bailian":
        seg_min = 5
    elif args.engine == "compare":
        seg_min = 5  # 兜底（gemini 分支会覆盖为 15）
    else:
        seg_min = 15
    if args.engine in ("bailian", "compare") and seg_min * 60 > BAILIAN_SEG_MAX:
        print("警告: 百炼服务端上限 %ds，分段已自动降为 %d 分钟"
              % (BAILIAN_SEG_MAX, BAILIAN_SEG_MAX // 60))
        seg_min = BAILIAN_SEG_MAX // 60

    args.prefix = args.prefix or os.path.splitext(
        os.path.basename(args.audio))[0]

    # 断录检测（必须：漏录内容转写救不回）
    if not args.no_dropout_check:
        log("断录检测中...（分帧能量分析）")
        try:
            dropouts, min_db = check_dropout(args.audio)
            if dropouts > 0:
                print("⚠️  检测到 %d 处疑似断录（电平骤降>20dB），最长内容可能丢失！"
                      "建议回听确认，必要时重录/补录。" % dropouts)
            else:
                log("  断录检测通过（0 处骤降，最静帧 %.0fdB）" % min_db)
        except Exception as e:
            log("  断录检测失败(跳过): %s" % e)

    ext = os.path.splitext(args.audio)[1].lower()
    if ext not in MIME_MAP:
        print("不支持的文件类型: %s（支持: %s）" % (ext, ", ".join(sorted(MIME_MAP))))
        sys.exit(1)

    log("引擎: %s | 音频: %s | 分段: %d 分钟/段 | 热词: %d 个"
        % (args.engine, args.audio, seg_min, len(args.hotwords)))

    with tempfile.TemporaryDirectory() as tmpdir:
        if args.engine == "gemini":
            key = load_key(args.key_file, "GEMINI_API_KEY", "Gemini")
            segs = split_audio(args.audio, seg_min, tmpdir)
            log("共切 %d 段（%d 分钟/段），开始转写..." % (len(segs), seg_min))
            run_gemini(args, key, segs, seg_min)
        elif args.engine == "bailian":
            key = load_key(args.key_file, "DASHSCOPE_API_KEY", "百炼")
            segs = split_audio(args.audio, seg_min, tmpdir)
            log("共切 %d 段（%d 分钟/段），开始转写..." % (len(segs), seg_min))
            run_bailian(args, key, segs, seg_min)
        else:  # compare
            gkey = load_key(args.gemini_key_file or args.key_file,
                            "GEMINI_API_KEY", "Gemini")
            bkey = load_key(args.bailian_key_file or args.key_file,
                            "DASHSCOPE_API_KEY", "百炼")
            g_seg_min = 15 if args.seg_min is None else min(seg_min, 15)
            b_seg_min = min(seg_min, BAILIAN_SEG_MAX // 60)
            log("== 第一步: Gemini 全量转写（%d 分钟/段）==" % g_seg_min)
            args.prefix = args.prefix + "_gemini"
            g_segs = split_audio(args.audio, g_seg_min, tmpdir)
            run_gemini(args, gkey, g_segs, g_seg_min)
            g_prefix = args.prefix
            log("\n== 第二步: 百炼全量转写（%d 分钟/段）==" % b_seg_min)
            args.prefix = args.prefix.replace("_gemini", "_bailian")
            b_segs = split_audio(args.audio, b_seg_min, tmpdir)
            run_bailian(args, bkey, b_segs, b_seg_min)
            b_prefix = args.prefix
            base_prefix = os.path.splitext(g_prefix)[0].replace("_gemini", "")
            g_text = open(g_prefix + ".txt", encoding="utf-8").read()
            b_text = open(b_prefix + ".txt", encoding="utf-8").read()
            write_compare(base_prefix, g_text, b_text, DEFAULT_ANCHORS)
            log("compare 完成: %s.compare.txt" % base_prefix)

    log("\n完成！")


if __name__ == "__main__":
    main()
