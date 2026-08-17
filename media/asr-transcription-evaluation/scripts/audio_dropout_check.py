#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audio_dropout_check.py — 录音断录/漏录检测（0.5s 帧 RMS 能量分析）

用法:
    python3 audio_dropout_check.py 音频1 [音频2 ...]

输出（每段音频）:
    平均电平 dBFS / 低电平帧占比（<-60/-50/-45/-40/-35 dBFS）
    最长连续低电平段（<-45dBFS，>4s 即疑似漏录）
    电平骤降事件数（>-25dBFS 骤降至 <-40dBFS 且落差 >20dB）

判读:
    骤降事件 > 0 或最长低电平段 > 4s → 疑似断录/漏录，需人耳复听确认。
    2026-08 实测参考: 钉钉录音卡 102 次骤降 + 11s 漏录；飞书录音豆 0 次。
    ⚠️ "动态范围大/有静音段"可能正是断录特征——客观指标必须结合人耳听感。
"""
import array
import math
import os
import subprocess
import sys
import tempfile
import wave

FRAME_SEC = 0.5
DROP_FROM = -25.0   # 骤降前电平阈值
DROP_TO = -40.0     # 骤降后电平阈值
DROP_DELTA = 20.0   # 最小落差 dB
LOW_LEVEL = -45.0   # 低电平阈值
LOW_RUN_ALERT = 4.0 # 连续低电平告警秒数


def analyze(path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmpname = tmp.name
    subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000",
                    "-f", "wav", "-y", tmpname], check=True)
    w = wave.open(tmpname, "rb")
    sr = w.getframerate()
    frame_size = int(sr * FRAME_SEC)
    samples = array.array("h")
    samples.frombytes(w.readframes(w.getnframes()))
    w.close()
    os.unlink(tmpname)

    rms_list = []
    for i in range(0, len(samples), frame_size):
        chunk = samples[i:i + frame_size]
        if not chunk:
            break
        s = sum(x * x for x in chunk) / len(chunk)
        rms_amp = math.sqrt(s)
        dbfs = 20 * math.log10(rms_amp / 32768.0) if rms_amp > 0 else -120
        rms_list.append(dbfs)

    total = len(rms_list)
    avg = sum(rms_list) / total

    lows = {th: sum(1 for r in rms_list if r < th) for th in (-60, -50, -45, -40, -35)}

    runs, cur_start = [], None
    for i, r in enumerate(rms_list):
        if r < LOW_LEVEL and cur_start is None:
            cur_start = i
        elif r >= LOW_LEVEL and cur_start is not None:
            runs.append((cur_start * FRAME_SEC, (i - cur_start) * FRAME_SEC))
            cur_start = None
    if cur_start is not None:
        runs.append((cur_start * FRAME_SEC, (len(rms_list) - cur_start) * FRAME_SEC))
    runs.sort(key=lambda x: -x[1])
    max_run = runs[0][1] if runs else 0.0

    drops = 0
    for i in range(1, len(rms_list)):
        if rms_list[i - 1] > DROP_FROM and rms_list[i] < DROP_TO \
                and (rms_list[i - 1] - rms_list[i]) > DROP_DELTA:
            drops += 1

    print(f"=== {os.path.basename(path)}（{total*FRAME_SEC/60:.0f} 分钟，{total} 帧×{FRAME_SEC}s） ===")
    print(f"  平均电平: {avg:.1f} dBFS")
    print(f"  低电平帧占比: <-60dB:{lows[-60]/total*100:.2f}%  <-50dB:{lows[-50]/total*100:.2f}%  "
          f"<-45dB:{lows[-45]/total*100:.2f}%  <-40dB:{lows[-40]/total*100:.2f}%  <-35dB:{lows[-35]/total*100:.2f}%")
    flag = " ⚠️ 疑似漏录/断录（需人耳复听）" if max_run >= LOW_RUN_ALERT or drops > 0 else ""
    print(f"  最长连续低电平(<-45dB): {max_run:.1f} 秒{flag}")
    print(f"  电平骤降事件(>{DROP_FROM}→<{DROP_TO}dB 跳变): {drops} 次")
    print(f"  最长 6 个低电平段: " + ", ".join(f"{s:.0f}s起({d:.1f}s)" for s, d in runs[:6]))
    print()
    return drops, max_run


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    for p in sys.argv[1:]:
        if os.path.exists(p):
            analyze(p)
        else:
            print(f"跳过（不存在）: {p}")
