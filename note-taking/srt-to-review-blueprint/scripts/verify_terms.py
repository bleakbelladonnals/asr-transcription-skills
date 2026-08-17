#!/usr/bin/env python3
"""校验蓝本正文中是否残留未纠正的转写错误词。

用法:
    python3 verify_terms.py <蓝本.md> <错词表.txt>

错词表每行一个词（转写误作词，如: 大圆模型 / 底膜 / 奔驰mark / 拉后显示 / 日商 ...）。

脚本先剥掉纠错标注（〔原文…〕、（原文…）、[存疑…] 及所在句），再在剩余正文中
搜索错误词，命中即输出上下文（前后各 25 字符）供人工判断。

注意: 纠错记录/存疑清单字段里的错误词是"纠错证据"，属正常出现；剥标注后仍可能
命中这些行，所以命中不代表必错——用上下文人工扫一眼即可。退出码恒为 0（本脚本
是检出工具，不代替人工判断）。
"""
import re
import sys


def main() -> None:
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    doc = open(sys.argv[1], encoding="utf-8").read()
    bad_words = [w.strip() for w in open(sys.argv[2], encoding="utf-8") if w.strip()]

    body = re.sub(r"[（(]原文[^）)]*[)）]", "", doc)      # （原文误作"xx"）标注
    body = re.sub(r"〔[^〕]*〕", "", body)                 # 〔存疑：…〕标注
    body = re.sub(r"[存疑][^。；\n]*", "", body)           # [存疑: …] 句子

    hits = []
    for w in bad_words:
        for m in re.finditer(re.escape(w), body):
            s = max(0, m.start() - 25)
            e = min(len(body), m.end() + 25)
            hits.append((w, body[s:e].replace("\n", " ")))

    if hits:
        print(f"发现 {len(hits)} 处疑似残留（多数在纠错记录/存疑清单里，人工判断）:")
        for w, ctx in hits[:40]:
            print(f"  '{w}': …{ctx}…")
    else:
        print("✓ 未发现错误词残留（或仅存在于已剥除的纠错标注内）")


if __name__ == "__main__":
    main()
