#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analyze_transcripts.py — 多份转写稿的结构统计与术语识别对比
用法: python3 analyze_transcripts.py "file1.srt" "file2.srt" ...
兼容: 标准SRT / 钉钉式(文本行带时间戳前缀) / 通义式(纯文本段落无时间戳)
用途: 无金标准时用结构指标+术语锚点对比各家转写质量; 术语正则可按需修改 TERMS。
"""
import re
import statistics
import sys


def ts_to_s(ts):
    h, m, rest = ts.split(':')
    s, ms = rest.split(',')
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse(path):
    with open(path, encoding='utf-8', errors='ignore') as f:
        content = f.read()
    blocks = re.findall(
        r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\d+\n|\Z)',
        content, re.S)
    if blocks:
        texts = []
        for idx, start, end, text in blocks:
            # 钉钉导出: 文本行可能带时间戳前缀
            text = re.sub(r'^\d{2}:\d{2}:\d{2},\d{3}\s*', '',
                          text.strip().replace('\n', ' '))
            if text:
                texts.append((ts_to_s(start), ts_to_s(end),
                              ts_to_s(end) - ts_to_s(start), text))
        fmt = 'SRT'
    else:
        paras = [p.strip().replace('\n', ' ')
                 for p in re.split(r'\n\s*\n', content) if p.strip()]
        texts = [(i, i, 0, p) for i, p in enumerate(paras)]
        fmt = 'PLAIN'
    return texts, fmt, content


def main():
    files = sys.argv[1:]
    if not files:
        print(__doc__)
        return
    print(f"{'文件':<26}{'格式':<7}{'块数':<7}{'字数':<8}{'均长s':<8}{'<1s%':<7}{'字/分':<6}{'说话人'}")
    print('-' * 78)
    all_texts = {}
    for path in files:
        texts, fmt, content = parse(path)
        name = path.split('/')[-1][:24]
        all_text = ' '.join(t[3] for t in texts)
        chars = len(re.sub(r'\s', '', all_text))
        if fmt == 'SRT':
            durs = [t[2] for t in texts]
            mean = statistics.mean(durs)
            short = sum(1 for d in durs if d < 1) / len(durs) * 100
            cpm = chars / (texts[-1][1] / 60)
        else:
            mean = short = cpm = float('nan')
        spk = '有' if re.search(r'说话人|speaker', content, re.I) else '无'
        print(f"{name:<26}{fmt:<7}{len(texts):<7}{chars:<8}{mean:<8.2f}{short:<7.0f}{cpm:<6.0f}{spk}")
        all_texts[name] = all_text

    # 术语锚点: 按需修改为正测试集 (可加"幻觉英文"类正则做幻觉检查)
    TERMS = {
        "Claude Code(对)": r'Claude\s*[Cc]ode',
        "Clang/Clash(错)": r'[Cc]lang\s*[Cc]ode|[Cc]lash\s*[Cc]ode',
        "MCP": r'\bMCP\b',
        "anthropic": r'[Aa]nthropic',
        "渐进式披露": r'渐进式披露|渐进式暴露|渐进',
        "vibe coding": r'[Vv]ibe\s*[Cc]oding',
    }
    print("\n=== 术语识别（按需修改 TERMS） ===")
    for name, txt in all_texts.items():
        row = [name]
        for label, pat in TERMS.items():
            row.append(f"{label}={len(re.findall(pat, txt))}")
        print(' | '.join(row))


if __name__ == '__main__':
    main()
