#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bailian_sdk_transcribe.py — 阿里百炼 Qwen3-ASR-Flash 转写脚本
必须用 dashscope SDK（OpenAI 兼容模式只收公网 URL，本地文件走 SDK 自动上传）。
⚠️ 同步接口单段上限 240 秒 → 用 3 分钟段。
⚠️ 新版 SDK 返回 dict：resp.output["choices"][0]["message"]["content"][0]["text"]。

运行: uv run --with dashscope python3 bailian_sdk_transcribe.py 音频 [输出前缀] [分段分钟]
Key: 同目录 bailian_key.txt（一行 sk- 开头）
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KEY_FILE = os.path.join(HERE, "bailian_key.txt")
MODEL = "qwen3-asr-flash"


def read_key():
    if not os.path.exists(KEY_FILE):
        print(f"错误: 缺少 {KEY_FILE}")
        sys.exit(1)
    with open(KEY_FILE, encoding="utf-8") as f:
        key = f.read().strip()
    if not key:
        print("错误: key 为空")
        sys.exit(1)
    return key


def get_duration_sec(path):
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def split_audio(path, seg_min, tmpdir):
    dur = get_duration_sec(path)
    seg_sec = seg_min * 60
    segs, start, n = [], 0.0, 0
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


def transcribe_seg(key, seg_path, retries=4):
    import dashscope
    dashscope.api_key = key
    messages = [{"role": "user", "content": [{"audio": seg_path}]}]
    for attempt in range(retries):
        try:
            resp = dashscope.MultiModalConversation.call(
                model=MODEL, messages=messages, result_format="message",
                asr_options={"enable_itn": True},
            )
            if resp.status_code == 200:
                content = resp.output["choices"][0]["message"]["content"][0]
                return content.get("text") or content["text"].strip()
            raise RuntimeError(f"status {resp.status_code}: {str(resp.output)[:200]}")
        except Exception as e:
            if attempt < retries - 1:
                wait = 15 * (attempt + 1)
                print(f"    失败({e})，{wait}s 后重试 ({attempt+1}/{retries})")
                time.sleep(wait)
            else:
                raise


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    audio = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(os.path.basename(audio))[0] + "_bailian"
    seg_min = int(sys.argv[3]) if len(sys.argv) > 3 else 3  # 同步接口单段上限 240s
    if not os.path.exists(audio):
        print(f"错误: 音频不存在: {audio}")
        sys.exit(1)

    key = read_key()
    print(f"模型: {MODEL} | 音频: {audio} | 分段: {seg_min} 分钟")

    with tempfile.TemporaryDirectory() as tmpdir:
        segs = split_audio(audio, seg_min, tmpdir)
        print(f"共切 {len(segs)} 段，开始转写...")
        full_lines, seg_lines = [], []
        for i, (seg_path, start_sec) in enumerate(segs, 1):
            mm, ss = int(start_sec // 60), int(start_sec % 60)
            print(f"  [{i}/{len(segs)}] 转写 {mm:02d}:{ss:02d} 开始的段落...")
            try:
                text = transcribe_seg(key, seg_path)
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
