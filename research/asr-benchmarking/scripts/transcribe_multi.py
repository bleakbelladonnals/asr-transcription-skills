#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
transcribe_multi.py — 多平台录音转写脚本（Gemini / 阿里百炼 / 火山方舟）
零第三方依赖，仅标准库 + ffmpeg。音频统一切段转 16kHz 单声道 mp3 后上传，
天然规避 OGG 兼容性问题和各平台大小限制。

用法:
    python3 transcribe_multi.py --provider gemini|bailian|volc --audio 音频文件 [选项]

选项:
    --out 前缀        输出文件前缀 (默认: 音频名_<provider>)
    --seg 分钟         分段长度 (默认 15)
    --model 模型ID     覆盖默认模型 (以各平台控制台为准)

Key 文件 (放在脚本同目录):
    gemini_key.txt      Gemini API Key (一行)
    bailian_key.txt     第1行: 百炼 API Key; 第2行: base_url (默认 dashscope 兼容端点)
    volc_key.txt        第1行: 方舟 API Key; 第2行: base_url (默认 ark 北京)

模型默认值 (2026-08 官方文档确认，注意模型 ID 时效性——以控制台为准):
    gemini:  gemini-3.6-flash            (已实测可用; 2.5-flash 对新用户已关闭)
    bailian: qwen3-asr-flash             (百炼 OpenAI 兼容模式)
    volc:    doubao-seed-2-0-lite-260428 (方舟音频理解文档示例)
"""

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))

VERBATIM_PROMPT = (
    "请将这段音频【逐字转写】为简体中文文本。要求：\n"
    "1. 一字不差地转写所有语音内容，包括口语词、重复、语气词（嗯、啊、然后）\n"
    "2. 不要总结、不要修改、不要润色、不要翻译\n"
    "3. 英文术语（如 Claude Code、MCP、API、GitHub）按原样保留英文\n"
    "4. 只输出转写文本，不要任何解释\n"
)

DEFAULTS = {
    "gemini": {
        "model": "gemini-3.6-flash",
        "key_file": "gemini_key.txt",
    },
    "bailian": {
        "model": "qwen3-asr-flash",
        "key_file": "bailian_key.txt",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "volc": {
        "model": "doubao-seed-2-0-lite-260428",
        "key_file": "volc_key.txt",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
    },
}


def read_key_file(name, lines_needed=1):
    path = os.path.join(HERE, name)
    if not os.path.exists(path):
        print(f"错误: 缺少 key 文件 {name}（放在脚本同目录）")
        sys.exit(1)
    with open(path, encoding="utf-8") as f:
        lines = [l.strip() for l in f if l.strip()]
    if len(lines) < lines_needed:
        print(f"错误: {name} 内容不足（需要 {lines_needed} 行）")
        sys.exit(1)
    return lines


def get_duration_sec(path):
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def split_audio(path, seg_min, tmpdir):
    dur = get_duration_sec(path)
    seg_sec = seg_min * 60
    segs = []
    start = 0.0
    n = 0
    while start < dur:
        n += 1
        out = os.path.join(tmpdir, f"seg{n:03d}.mp3")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{start:.1f}", "-t", str(seg_sec),
             "-i", path, "-ac", "1", "-ar", "16000", "-b:a", "64k", "-y", out],
            check=True)
        segs.append((out, start))
        start += seg_sec
    return segs


def http_post(url, body, headers, retries=4, timeout=300):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")[:300]
            if e.code in (429, 500, 502, 503) and attempt < retries - 1:
                wait = 15 * (attempt + 1)
                print(f"    HTTP {e.code}，等待 {wait}s 重试 ({attempt+1}/{retries})")
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {e.code}: {detail}")


def transcribe_gemini(key, model, seg_path, mime):
    with open(seg_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    body = {
        "contents": [{"parts": [
            {"inline_data": {"mime_type": mime, "data": b64}},
            {"text": VERBATIM_PROMPT},
        ]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 8192},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    result = http_post(url, body, {"Content-Type": "application/json"})
    return "".join(p.get("text", "") for p in result["candidates"][0]["content"]["parts"]).strip()


def transcribe_openai_compat(key, base_url, model, seg_path, mime):
    """百炼 / 火山方舟 共用: OpenAI 兼容 chat.completions + input_audio(base64)"""
    with open(seg_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
                {"type": "text", "text": VERBATIM_PROMPT},
            ],
        }],
        "temperature": 0,
    }
    url = f"{base_url.rstrip('/')}/chat/completions"
    result = http_post(url, body, {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
    })
    return result["choices"][0]["message"]["content"].strip()


def main():
    args = sys.argv[1:]
    if not args or "--provider" not in args:
        print(__doc__)
        sys.exit(1)

    def arg(name, default=None):
        if name in args:
            i = args.index(name)
            if i + 1 < len(args):
                return args[i + 1]
        return default

    provider = arg("--provider")
    audio = arg("--audio")
    if provider not in DEFAULTS:
        print(f"错误: provider 必须是 {list(DEFAULTS.keys())}")
        sys.exit(1)
    if not audio or not os.path.exists(audio):
        print(f"错误: 音频文件不存在: {audio}")
        sys.exit(1)

    cfg = DEFAULTS[provider]
    model = arg("--model", cfg["model"])
    prefix = arg("--out", os.path.splitext(os.path.basename(audio))[0] + f"_{provider}")
    seg_min = int(arg("--seg", "15"))

    print(f"平台: {provider} | 模型: {model} | 音频: {audio} | 分段: {seg_min} 分钟")

    if provider == "gemini":
        key = read_key_file("gemini_key.txt")[0]
        fn = lambda p, m: transcribe_gemini(key, model, p, m)
    else:
        lines = read_key_file(cfg["key_file"], 1)
        key = lines[0]
        base_url = lines[1] if len(lines) > 1 else cfg["base_url"]
        print(f"base_url: {base_url}")
        fn = lambda p, m: transcribe_openai_compat(key, base_url, model, p, m)

    with tempfile.TemporaryDirectory() as tmpdir:
        segs = split_audio(audio, seg_min, tmpdir)
        print(f"共切 {len(segs)} 段，开始转写...")
        full_lines, seg_lines = [], []
        for i, (seg_path, start_sec) in enumerate(segs, 1):
            mm, ss = int(start_sec // 60), int(start_sec % 60)
            print(f"  [{i}/{len(segs)}] 转写 {mm:02d}:{ss:02d} 开始的段落...")
            try:
                text = fn(seg_path, "audio/mpeg")
            except Exception as e:
                print(f"  段 {i} 失败: {e}")
                text = f"[段 {i} 转写失败: {e}]"
            full_lines.append(text)
            seg_lines.append(f"\n===== [{mm:02d}:{ss:02d} - {mm+seg_min:02d}:{ss:02d}] 段 {i} =====\n{text}")

        with open(f"{prefix}.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(full_lines))
        with open(f"{prefix}.seg.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(seg_lines))

    print(f"\n完成！输出: {prefix}.txt / {prefix}.seg.txt")


if __name__ == "__main__":
    main()
