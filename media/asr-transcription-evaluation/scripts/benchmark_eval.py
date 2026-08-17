#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
benchmark_eval.py — 语音转写引擎 Benchmark 评分脚本（零依赖，仅标准库）

用法:
    python3 benchmark_eval.py <金标准.txt> <引擎转写1.txt> [引擎转写2.txt ...] [--anchors anchors.json] [--out 报告.html]

⚠️ 金标准与被评引擎必须来自同一份音频（跨音频 CER 无意义）。

维度（自动计算）:
    语义保真度          金标准每句在转写中的最佳匹配相似度均值（适配整理式听写金标准）
    CER 字错率          字级参考值——仅当金标准为逐字稿时可作排名依据；
                        整理式听写金标准下字面措辞差异会放大 CER，仅作参考
    幻觉率              转写中金标准不存在的长片段占比（>15 字 insert 块）
    信息完整率          金标准关键句在转写中的覆盖比例
    术语准确率          锚点词正确识别比例（--anchors 提供时计算，硬通货不受措辞风格影响）

权重（语义级金标准）: 语义 40% + 锚点 25% + 幻觉 20% + 完整 15%（无锚点 50/25/25）
等级: S≥85  A≥70  B≥55  C<55
"""
import difflib
import html as html_mod
import json
import os
import re
import sys

HALLUC_MIN_BLOCK = 15      # 幻觉片段最小长度（字）
KEY_SENT_MIN = 10          # 关键句最小长度（字）
KEY_SENT_COUNT = 20        # 提取关键句数量


def clean_text(t):
    return re.sub(r'\s+', '', t)


def cer_score(gold, hyp):
    """字错率：difflib 匹配块近似（errors = len(g)+len(h)-2*matched）"""
    g, h = clean_text(gold), clean_text(hyp)
    if not g:
        return 0.0, 0.0, 0.0
    sm = difflib.SequenceMatcher(None, g, h)
    matched = sum(b.size for b in sm.get_matching_blocks())
    errors = len(g) + len(h) - 2 * matched
    cer = errors / len(g)
    score = max(0.0, min(100.0, 100 - cer * 1000))  # CER 5%→50分
    return cer, score, len(g)


def hallucination_rate(gold, hyp):
    """幻觉率：hyp 中与 gold 无匹配的连续长块占比"""
    g, h = clean_text(gold), clean_text(hyp)
    if not h:
        return 0.0, 100.0
    sm = difflib.SequenceMatcher(None, g, h)
    halluc_chars = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        # j 侧为 hyp 索引：插入长度 = j2-j1（勿用 i2-i1，insert 时为 0）
        if tag == 'insert' and (j2 - j1) >= HALLUC_MIN_BLOCK:
            halluc_chars += (j2 - j1)
    rate = halluc_chars / len(h)
    score = max(0.0, min(100.0, 100 - rate * 10000))  # 0.5%→50分
    return rate, score


def info_completeness(gold, hyp):
    """信息完整率：金标准关键句在 hyp 中的覆盖（前缀 10 字精确匹配）"""
    g = clean_text(gold)
    h = clean_text(hyp)
    sents = [s for s in re.split(r'[。！？；\n]', g) if len(s) >= KEY_SENT_MIN]
    sents = sorted(sents, key=len, reverse=True)[:KEY_SENT_COUNT]
    if not sents:
        return 1.0, 100.0
    hit = sum(1 for s in sents if s[:10] in h)
    rate = hit / len(sents)
    return rate, rate * 100


def anchor_accuracy(text, anchors):
    """术语准确率：锚点正确形式命中率"""
    if not anchors:
        return None, None
    hit = 0
    for a in anchors:
        forms = a if isinstance(a, list) else [a]
        if any(f in text for f in forms):
            hit += 1
    return hit / len(anchors), hit / len(anchors) * 100


def semantic_fidelity(gold, hyp):
    """语义保真度：金标准每句在 hyp 中最佳匹配句的平均相似度
    （适配整理式听写金标准——用户把口语理顺/改词时，字级 CER 失真，
    语义句匹配才是有效指标；注意此指标会偏向措辞简化型引擎，锚点分才是硬通货）"""
    g = re.sub(r'\s+', '', gold)
    h = re.sub(r'\s+', '', hyp)
    sents = [s for s in re.split(r'[。！？；\n]', g) if len(s) > 10]
    if not sents:
        return 0.0
    total = 0.0
    for s in sents:
        w = len(s) + 6
        best = 0.0
        for i in range(0, max(1, len(h) - 5), 4):
            seg = h[i:i + w]
            r = difflib.SequenceMatcher(None, s, seg).ratio()
            if r > best:
                best = r
        total += best
    return total / len(sents)


def load_anchors(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f).get("anchors", [])


def grade(score):
    return "S" if score >= 85 else "A" if score >= 70 else "B" if score >= 55 else "C"


def evaluate(gold, hyp_text, anchors):
    cer, cer_s, gchars = cer_score(gold, hyp_text)
    hall, hall_s = hallucination_rate(gold, hyp_text)
    compl, compl_s = info_completeness(gold, hyp_text)
    anch, anch_s = anchor_accuracy(hyp_text, anchors)
    sem = semantic_fidelity(gold, hyp_text)
    sem_s = sem * 100

    # 语义级评分（金标准为整理式听写时）：语义 40 + 锚点 25 + 幻觉 20 + 完整 15
    if anch_s is None:
        total = sem_s * 0.50 + hall_s * 0.25 + compl_s * 0.25
    else:
        total = sem_s * 0.40 + anch_s * 0.25 + hall_s * 0.20 + compl_s * 0.15

    return {
        "cer": cer, "cer_s": cer_s, "hall": hall, "hall_s": hall_s,
        "compl": compl, "compl_s": compl_s, "anchor": anch, "anchor_s": anch_s,
        "sem": sem, "sem_s": sem_s, "chars": len(clean_text(hyp_text)),
        "gold_chars": gchars, "total": total, "grade": grade(total),
    }


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    args = sys.argv[1:]
    out_path = anchors_path = None
    if "--out" in args:
        i = args.index("--out"); out_path = args[i + 1]; del args[i:i + 2]
    if "--anchors" in args:
        i = args.index("--anchors"); anchors_path = args[i + 1]; del args[i:i + 2]

    gold_path, engine_files = args[0], args[1:]
    if not os.path.exists(gold_path):
        print(f"错误: 金标准文件不存在: {gold_path}")
        sys.exit(1)
    with open(gold_path, encoding="utf-8", errors="ignore") as f:
        gold = f.read()
    anchors = load_anchors(anchors_path) if anchors_path else []

    results = []
    for ef in engine_files:
        if not os.path.exists(ef):
            print(f"跳过（不存在）: {ef}")
            continue
        with open(ef, encoding="utf-8", errors="ignore") as f:
            hyp = f.read()
        r = evaluate(gold, hyp, anchors)
        r["name"] = os.path.splitext(os.path.basename(ef))[0]
        results.append(r)

    if not results:
        print("无有效转写文件")
        sys.exit(1)

    print(f"\n{'引擎':<18}{'语义保真':<9}{'锚点分':<7}{'幻觉率':<8}{'幻觉分':<7}{'完整率':<8}{'完整分':<7}{'CER(参考)':<9}{'字数':<7}{'综合':<7}{'等级'}")
    print("-" * 105)
    for r in sorted(results, key=lambda x: -x["total"]):
        anch = f"{r['anchor_s']:.0f}" if r["anchor_s"] is not None else "-"
        print(f"{r['name'][:16]:<18}{r['sem_s']:<9.1f}{anch:<7}{r['hall']*100:<8.2f}%{r['hall_s']:<7.0f}{r['compl']*100:<8.1f}%{r['compl_s']:<7.0f}{r['cer']*100:<9.1f}%{r['chars']:<7}{r['total']:<7.1f}{r['grade']}")

    if out_path:
        rows = ""
        for r in sorted(results, key=lambda x: -x["total"]):
            anch = f"{r['anchor_s']:.0f}" if r["anchor_s"] is not None else "—"
            rows += f"""
            <tr>
              <td><b>{html_mod.escape(r['name'])}</b></td>
              <td>{r['sem']*100:.1f}%</td>
              <td><div class="bar"><div class="fill" style="width:{r['sem_s']:.0f}%"></div></div><span class="num">{r['sem_s']:.0f}</span></td>
              <td>{anch}</td>
              <td>{r['hall']*100:.2f}%</td>
              <td><div class="bar"><div class="fill" style="width:{r['hall_s']:.0f}%"></div></div><span class="num">{r['hall_s']:.0f}</span></td>
              <td>{r['compl']*100:.1f}%</td>
              <td>{r['cer']*100:.1f}%</td>
              <td>{r['chars']:,}</td>
              <td class="total">{r['total']:.1f}</td>
              <td><span class="grade g-{r['grade']}">{r['grade']}</span></td>
            </tr>"""
        doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>转写引擎 Benchmark 评分报告</title>
<style>body{{font-family:-apple-system,"PingFang SC",sans-serif;background:#f6f8fb;color:#1a2333;padding:32px;}}
.wrap{{max-width:1100px;margin:0 auto;}} h1{{font-size:22px;}} h2{{font-size:15px;color:#5a6b85;font-weight:500;}}
table{{width:100%;border-collapse:collapse;background:#fff;border-radius:10px;overflow:hidden;font-size:13.5px;}}
th{{background:#eef2f9;padding:10px;text-align:left;}} td{{padding:8px 10px;border-top:1px solid #e3e9f2;}}
.bar{{display:inline-block;width:70px;height:8px;background:#eef2f9;border-radius:4px;vertical-align:middle;}}
.fill{{height:100%;background:#2563eb;border-radius:4px;}} .num{{margin-left:6px;font-size:12px;color:#5a6b85;}}
.total{{font-weight:700;font-size:15px;}}
.grade{{display:inline-block;padding:2px 10px;border-radius:14px;font-weight:700;}}
.g-S{{background:#e8f5ee;color:#0e9f6e;}} .g-A{{background:#e0f2fe;color:#0369a1;}}
.g-B{{background:#fef3e2;color:#d97706;}} .g-C{{background:#feeaea;color:#dc2626;}}
.note{{font-size:12px;color:#5a6b85;margin-top:12px;}}</style></head><body><div class="wrap">
<h1>🎙️ 语音转写引擎 Benchmark 评分报告</h1>
<h2>金标准: {html_mod.escape(os.path.basename(gold_path))}（{results[0]['gold_chars']:,} 字，整理式听写/语义级）｜锚点: {len(anchors)} 个｜生成时间: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M')}</h2>
<table><thead><tr><th>引擎</th><th>语义保真度</th><th>保真得分</th><th>锚点分</th><th>幻觉率</th><th>幻觉得分</th><th>信息完整率</th><th>CER(参考)</th><th>转写字数</th><th>综合分</th><th>等级</th></tr></thead>
<tbody>{rows}</tbody></table>
<p class="note">评分方法（语义级金标准）：综合分 = 语义保真×40% + 锚点×25% + 幻觉控制×20% + 信息完整×15%（无锚点时 50/25/25）。语义保真 = 金标准每句在转写中的最佳匹配相似度均值；CER 为字级参考值，因金标准为整理式听写（非逐字稿），字面措辞差异会放大 CER，仅作参考不作排名依据；锚点分为硬指标（不受措辞风格影响）。S≥85 A≥70 B≥55 C&lt;55。⚠️ 金标准与被评引擎必须同一份音频。</p>
</div></body></html>"""
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(doc)
        print(f"\nHTML 报告已生成: {out_path}")


if __name__ == "__main__":
    main()
