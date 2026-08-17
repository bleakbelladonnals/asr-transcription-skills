#!/usr/bin/env python3
"""Analyze transcription SRT variants for quality comparison (stdlib only).

Usage:
  python3 analyze_srt.py <file.srt>... [--terms "Claude Code,Clang code"] [--anchor 独特短语]

  --terms   comma-separated key terms -> occurrence counts per file (term-recognition comparison)
  --anchor  unique phrase -> its timestamp positions per file (content-anchor / timeline drift check)

Handles variants: standard SRT, dingtalk-style (timestamp prefix inside text lines),
tongyi-style (plain paragraphs, no timestamps).
"""
import argparse, re, statistics

def ts_to_s(ts):
    h, m, rest = ts.split(':')
    s, ms = rest.split(',')
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

def parse(path):
    with open(path, encoding='utf-8', errors='ignore') as f:
        content = f.read()
    blocks = re.findall(r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\d+\n|\Z)', content, re.S)
    if blocks:
        texts = []
        for idx, start, end, text in blocks:
            text = re.sub(r'^\d{2}:\d{2}:\d{2},\d{3}\s*', '', text.strip().replace('\n', ' '))
            if not text:
                continue
            texts.append((ts_to_s(start), ts_to_s(end), ts_to_s(end) - ts_to_s(start), text))
        return texts, "SRT"
    paras = [p.strip().replace('\n', ' ') for p in re.split(r'\n\s*\n', content) if p.strip()]
    return [(i, i, 0, p) for i, p in enumerate(paras)], "PLAIN(no-ts)"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+')
    ap.add_argument('--terms', default='')
    ap.add_argument('--anchor', default='')
    a = ap.parse_args()

    data = {}
    print(f"{'file':<36}{'fmt':<12}{'blocks':<8}{'chars':<8}{'mean_s':<8}{'<1s%':<7}{'char/min':<9}{'spk'}")
    print('-' * 96)
    for path in a.files:
        texts, fmt = parse(path)
        if not texts:
            print(f"{path[:35]:<36}{fmt:<12}0 blocks (empty file?)")
            continue
        all_text = ' '.join(t[3] for t in texts)
        chars = len(re.sub(r'\s', '', all_text))
        if fmt == 'SRT':
            durations = [t[2] for t in texts]
            total_sec = texts[-1][1] or 1
            short = sum(1 for d in durations if d < 1.0) / len(durations) * 100
            mean_d = statistics.mean(durations)
            cpm = chars / (total_sec / 60)
        else:
            short = mean_d = cpm = float('nan')
        has_spk = bool(re.search(r'说话人|发言人|speaker|Speaker', open(path, encoding='utf-8', errors='ignore').read()))
        print(f"{path[:35]:<36}{fmt:<12}{len(texts):<8}{chars:<8}{mean_d:<8.2f}{short:<7.0f}{cpm:<9.0f}{'Y' if has_spk else 'N'}")
        data[path] = (texts, all_text)

    if a.terms:
        print("\n=== term counts ===")
        for path, (texts, all_text) in data.items():
            hits = []
            for term in [t.strip() for t in a.terms.split(',') if t.strip()]:
                n = len(re.findall(re.escape(term), all_text, re.I))
                if n:
                    hits.append(f"{term}={n}")
            print(f"{path}: {'; '.join(hits) if hits else '(none)'}")

    if a.anchor:
        print(f"\n=== anchor '{a.anchor}' positions (timeline drift check) ===")
        for path, (texts, all_text) in data.items():
            pos = [t for t in texts if a.anchor in t[3]]
            if pos:
                locs = ', '.join(f"{int(t[0]//60):02d}:{int(t[0]%60):02d}" for t in pos[:8])
                print(f"{path}: {locs}")
            else:
                print(f"{path}: (not found)")

if __name__ == '__main__':
    main()
