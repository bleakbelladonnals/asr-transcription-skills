#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gemini_transcribe.py — 用 Google Gemini API 转写长音频（零依赖，仅用标准库）

用法:
    GEMINI_API_KEY=*** python3 gemini_transcribe.py 输入音频 [输出前缀] [分段分钟数]

示例:
    GEMINI_API_KEY=*** python3 gemini_transcribe.py "08-07下午两点半钉钉.mp3" 钉钉_gemini 15

说明:
    - 自动用 ffmpeg 把长音频切成若干段（默认 15 分钟/段），逐段转写后拼接
    - 输出: <前缀>.txt (全文) 和 <前缀>.seg.txt (带段级时间标记)
    - key 两种方式: 同目录 gemini_key.txt 文件（推荐）或环境变量 GEMINI_API_KEY
    - 免费层配额有限，如遇 429 会自动等待重试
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

MODEL = "gemini-2.5-flash"   # 可换: gemini-3.5-flash / gemini-3.1-flash-lite / gemini-2.5-pro
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gemini_key.txt")

MIME_MAP = {
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".webm": "audio/webm",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}

VERBATIM_PROMPT = (
    "请将这段音频【逐字转写】为简体中文文本。要求：\n"
    "1. 一字不差地转写所有语音内容，包括口语词、重复、停顿语气词（嗯、啊、然后）\n"
    "2. 不要总结、不要修改、不要润色、不要翻译\n"
    "3. 英文术语（如 Claude Code、MCP、API、GitHub）按原样保留英文\n"
    "4. 说话人切换时用换行分隔，不要添加说话人标签\n"
    "5. 只输出转写文本，不要任何解释"
)


def get_duration_sec(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True
    )
    return float(out.stdout.strip())


def split_audio(path: str, seg_min: int, tmpdir: str):
    """用 ffmpeg 切成 <seg_min> 分钟一段，返回 [(段文件, 起始秒)]"""
    dur = get_duration_sec(path)
    seg_sec = seg_min * 60
    segs = []
    n = 0
    start = 0.0
    while start < dur:
        n += 1
        out = os.path.join(tmpdir, f"seg{n:03d}.mp3")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{start:.1f}", "-t", str(seg_sec),
             "-i", path, "-ac", "1", "-ar", "16000", "-b:a", "64k", "-y", out],
            check=True
        )
        segs.append((out, start))
        start += seg_sec
    return segs


def call_gemini(api_key: str, audio_path: str, mime: str, retries: int = 5) -> str:
    with open(audio_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")

    body = {
        "contents": [{
            "parts": [
                {"inline_data": {"mime_type": mime, "data": data}},
                {"text": VERBATIM_PROMPT},
            ]
        }],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 8192},
    }
    req = urllib.request.Request(
        f"{API_BASE}/{MODEL}:generateContent?key={api_key}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            text = "".join(
                p.get("text", "") for p in
                result["candidates"][0]["content"]["parts"]
            )
            if not text.strip():
                raise RuntimeError("Gemini 返回空文本")
            return text.strip()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                wait = 20 * (attempt + 1)
                print(f"    429 限流，等待 {wait}s 后重试 ({attempt+1}/{retries})")
                time.sleep(wait)
                continue
            raise
    raise RuntimeError("重试次数耗尽")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key and os.path.exists(KEY_FILE):
        with open(KEY_FILE, encoding="utf-8") as f:
            api_key = f.read().strip()
    if not api_key:
        print("错误: 未找到 API Key，两种方式任选其一：")
        print("  方式A: 在脚本同目录创建 gemini_key.txt，把 key 粘贴进去保存")
        print("  方式B: 运行前设置环境变量  GEMINI_API_KEY=你的key")
        print("获取 key: https://aistudio.google.com/apikey (需代理)")
        sys.exit(1)

    audio = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(audio)[0] + "_gemini"
    seg_min = int(sys.argv[3]) if len(sys.argv) > 3 else 15

    ext = os.path.splitext(audio)[1].lower()
    mime = MIME_MAP.get(ext)
    if not mime:
        print(f"不支持的文件类型: {ext}")
        sys.exit(1)

    print(f"模型: {MODEL} | 音频: {audio} | 分段: {seg_min} 分钟/段")

    with tempfile.TemporaryDirectory() as tmpdir:
        segs = split_audio(audio, seg_min, tmpdir)
        print(f"共切 {len(segs)} 段，开始转写...")

        full_lines = []
        seg_lines = []
        for i, (seg_path, start_sec) in enumerate(segs, 1):
            mm = int(start_sec // 60)
            ss = int(start_sec % 60)
            print(f"  [{i}/{len(segs)}] 转写 {mm:02d}:{ss:02d} 开始的段落...")
            try:
                text = call_gemini(api_key, seg_path, mime)
            except Exception as e:
                print(f"  段 {i} 失败: {e}")
                text = f"[段 {i} 转写失败: {e}]"
            full_lines.append(text)
            seg_lines.append(f"\n===== [{mm:02d}:{ss:02d} - {mm + seg_min:02d}:{ss:02d}] 段 {i} =====\n{text}")

        with open(f"{prefix}.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(full_lines))
        with open(f"{prefix}.seg.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(seg_lines))

    print(f"\n完成！输出:")
    print(f"  全文:   {prefix}.txt")
    print(f"  分段:   {prefix}.seg.txt")


if __name__ == "__main__":
    main()
