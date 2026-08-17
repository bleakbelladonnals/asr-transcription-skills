#!/usr/bin/env python3
"""SRT 预处理：清洗内嵌时间戳、去空块、合并碎片块、拼接为时间线语料。

用法:
    python3 preprocess_srt.py <srt1> <srt2> ... [-o 输出.md] [--min-chars 8] [--max-gap 1.5]

参数:
    <srt...>      按时间顺序排列的 SRT 文件（文件名作为锚点前缀）
    -o 输出.md     清洗后语料（默认 stdout）
    --min-chars    碎片块阈值（字，默认 8）：长度<=阈值的块尝试并入前块
    --max-gap      合并最大时间间隙（秒，默认 1.5）；与前块时间重叠的短块也并入

输出:
    1. 清洗后语料（Markdown），每行一个合并块，行首锚点形如 【morning#123】
    2. 统计信息（原始块数/合并后块数/总字数/微块占比）打印到 stderr

注意:
    - SRT 时间轴常互相重叠（同一语音流反复切分），顺序以文件内块序为准
    - 文本行首常内嵌起始时间戳（转写工具残留），脚本会剥掉
"""
import re
import sys
import argparse

def parse_ts(s: str) -> float:
    """'00:00:01,080' -> 1.08 秒"""
    s = s.replace(',', '.')
    h, m, sec = s.split(':')
    return int(h) * 3600 + int(m) * 60 + float(sec)

def parse_srt(path: str):
    """解析单个 SRT，返回 [(start, end, text), ...]，text 已剥内嵌时间戳。"""
    raw = open(path, encoding='utf-8').read()
    blocks = re.split(r'\n\s*\n', raw)
    out = []
    for b in blocks:
        lines = [l for l in b.split('\n') if l.strip()]
        if len(lines) < 2:
            continue
        if '-->' not in lines[1]:
            # 容错：时间戳可能在第一行
            if '-->' not in lines[0]:
                continue
            ts_line, text_lines = lines[0], lines[1:]
        else:
            ts_line, text_lines = lines[1], lines[2:]
        m = re.match(r'(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})', ts_line)
        if not m:
            continue
        t = ' '.join(text_lines).strip()
        # 剥文本行首内嵌时间戳（如 "00:00:01,080细节，它"）
        t = re.sub(r'^\d{2}:\d{2}:\d{2},\d{3}\s*', '', t).strip()
        if t:
            out.append((parse_ts(m.group(1)), parse_ts(m.group(2)), t))
    return out

def merge_blocks(parsed, min_chars=8, max_gap=1.5):
    """合并碎片块：短块(<=min_chars) 且与前块时间重叠或间隙<=max_gap 时并入前块。
    返回 [(anchor, text), ...]，anchor 取合并组首个原始块号。"""
    merged = []
    cur_anchor = None
    cur_start, cur_end, cur_text = None, None, ''
    for idx, (s, e, t) in enumerate(parsed, 1):
        if cur_text == '':
            cur_anchor = idx
            cur_start, cur_end, cur_text = s, e, t
            continue
        gap = s - cur_end
        if len(t) <= min_chars and gap <= max_gap:
            # 并入前块
            cur_text = cur_text + t
            cur_end = max(cur_end, e)
        else:
            merged.append((cur_anchor, cur_text))
            cur_anchor = idx
            cur_start, cur_end, cur_text = s, e, t
    if cur_text:
        merged.append((cur_anchor, cur_text))
    return merged

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('srts', nargs='+')
    ap.add_argument('-o', '--output', default=None)
    ap.add_argument('--min-chars', type=int, default=8)
    ap.add_argument('--max-gap', type=float, default=1.5)
    args = ap.parse_args()

    total_raw = 0
    total_chars = 0
    lines_out = []
    for path in args.srts:
        prefix = re.sub(r'\.srt$', '', path.split('/')[-1])
        parsed = parse_srt(path)
        merged = merge_blocks(parsed, args.min_chars, args.max_gap)
        total_raw += len(parsed)
        for anchor, text in merged:
            lines_out.append(f"【{prefix}#{anchor}】{text}")
            total_chars += len(text)

    corpus = '\n'.join(lines_out)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(corpus + '\n')
    else:
        print(corpus)

    n_merged = len(lines_out)
    micro = sum(1 for l in lines_out if len(re.sub(r'【[^】]+】', '', l)) <= 8)
    print(f"统计: 原始块数={total_raw} 合并后块数={n_merged} 总字数={total_chars} "
          f"合并后微块(≤8字)={micro}({micro/max(n_merged,1)*100:.0f}%)", file=sys.stderr)

if __name__ == '__main__':
    main()
