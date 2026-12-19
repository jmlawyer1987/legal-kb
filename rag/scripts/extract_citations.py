#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
条文引用抽取器 —— 从语料中提取全部《法名》第X条 引用，形成核验清单。

用法:
    python extract_citations.py                 # 统计并生成清单
    python extract_citations.py --report        # 只看报告，不写文件
    python extract_citations.py --law 民法典     # 只看某一部法

输出:
    rag/data/citations.json      {法律名: {条号: 出现次数}}
    rag/data/citation_sites.jsonl 逐条引用的出处（文件、条号、上下文）

设计目的:
    核验的前提是知道"要核验什么"。抽取后再去权威法规库比对，
    才能回答"这条法条真的存在吗、编号对吗"。
"""

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORPUS = os.path.join(ROOT, "corpus", "markdown")
DATA = os.path.join(ROOT, "rag", "data")
OUT_STATS = os.path.join(DATA, "citations.json")
OUT_SITES = os.path.join(DATA, "citation_sites.jsonl")

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}

# 《法名》第X条 ；容忍空格、全角括号、书名号内嵌"中华人民共和国"
CITE_RE = re.compile(
    r"《([^》]{2,40})》\s*第\s*([0-9]{1,4}|[零〇一二两三四五六七八九十百千]{1,8})\s*条"
)

# 常见简称归一化
ALIAS = {
    "民法典": "中华人民共和国民法典",
    "中华人民共和国民法典": "中华人民共和国民法典",
    "公司法": "中华人民共和国公司法",
    "民事诉讼法": "中华人民共和国民事诉讼法",
    "民诉法": "中华人民共和国民事诉讼法",
    "劳动合同法": "中华人民共和国劳动合同法",
    "劳动法": "中华人民共和国劳动法",
    "刑法": "中华人民共和国刑法",
    "仲裁法": "中华人民共和国仲裁法",
    "担保法": "中华人民共和国担保法",
    "合同法": "中华人民共和国合同法",
    "行政诉讼法": "中华人民共和国行政诉讼法",
    "刑事诉讼法": "中华人民共和国刑事诉讼法",
    "社会保险法": "中华人民共和国社会保险法",
    "劳动争议调解仲裁法": "中华人民共和国劳动争议调解仲裁法",
    "企业破产法": "中华人民共和国企业破产法",
    "证券法": "中华人民共和国证券法",
    "著作权法": "中华人民共和国著作权法",
    "商标法": "中华人民共和国商标法",
    "专利法": "中华人民共和国专利法",
    "个人信息保护法": "中华人民共和国个人信息保护法",
    "数据安全法": "中华人民共和国数据安全法",
    "网络安全法": "中华人民共和国网络安全法",
    "税收征收管理法": "中华人民共和国税收征收管理法",
    "企业所得税法": "中华人民共和国企业所得税法",
    "招标投标法": "中华人民共和国招标投标法",
    "建筑法": "中华人民共和国建筑法",
    "城市房地产管理法": "中华人民共和国城市房地产管理法",
    "土地管理法": "中华人民共和国土地管理法",
    "婚姻法": "中华人民共和国婚姻法",
    "继承法": "中华人民共和国继承法",
    "侵权责任法": "中华人民共和国侵权责任法",
    "物权法": "中华人民共和国物权法",
}


def cn2int(s):
    """中文数字转整数：五百六十二 -> 562；十二 -> 12；二十 -> 20。"""
    if s.isdigit():
        return int(s)
    total = 0
    section = 0
    num = 0
    for ch in s:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if num == 0:
                num = 1
            section += num * unit
            num = 0
        else:
            return None
    return total + section + num


def normalize_law(name):
    n = name.strip().replace(" ", "").replace("\u3000", "")
    n = n.replace("（", "(").replace("）", ")")
    # 去掉括号内的版本说明，如《公司法》(2023)
    n = re.sub(r"\([^)]*\)$", "", n)
    return ALIAS.get(n, n)


def iter_files():
    for layer in ("wiki", "private"):
        d = os.path.join(CORPUS, layer)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.lower().endswith(".md"):
                continue
            if name.lower().startswith(("readme", "_", "draft")):
                continue
            yield layer, os.path.join(d, name), name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--law", default=None)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    os.makedirs(DATA, exist_ok=True)

    stats = defaultdict(Counter)
    sites = []
    files = 0

    for layer, path, name in iter_files():
        files += 1
        text = open(path, encoding="utf-8").read()
        for m in CITE_RE.finditer(text):
            law_raw, num_raw = m.group(1), m.group(2)
            law = normalize_law(law_raw)
            num = cn2int(num_raw)
            if num is None or num <= 0 or num > 3000:
                continue
            stats[law][num] += 1
            ctx = text[max(0, m.start() - 40):m.end() + 40].replace("\n", " ")
            sites.append({
                "law": law, "law_raw": law_raw, "article": num,
                "file": name, "layer": layer,
                "context": re.sub(r"\s{2,}", " ", ctx).strip(),
            })

    if not stats:
        print("未抽取到任何条文引用")
        return 1

    total = sum(sum(c.values()) for c in stats.values())
    print()
    print("=" * 74)
    print(f"扫描文件 {files} 篇，抽取条文引用 {total} 处，涉及法律 {len(stats)} 部")
    print("=" * 74)
    print()
    print(f"{'法律':<34}{'引用次数':>8}{'涉及条数':>8}{'条号范围':>14}")
    print("-" * 74)
    for law, c in sorted(stats.items(), key=lambda x: -sum(x[1].values())):
        nums = sorted(c)
        rng = f"{nums[0]}-{nums[-1]}" if len(nums) > 1 else str(nums[0])
        shown = law if len(law) <= 32 else law[:31] + "…"
        print(f"{shown:<34}{sum(c.values()):>8}{len(nums):>8}{rng:>14}")

    if args.law:
        law = normalize_law(args.law)
        print()
        print(f"=== {law} 被引条号明细 ===")
        if law in stats:
            for n, cnt in sorted(stats[law].items()):
                print(f"  第{n}条  出现 {cnt} 次")
        else:
            print("  未找到该法律的引用")

    if not args.report:
        with open(OUT_STATS, "w", encoding="utf-8") as f:
            json.dump({k: dict(sorted(v.items())) for k, v in stats.items()},
                      f, ensure_ascii=False, indent=1)
        with open(OUT_SITES, "w", encoding="utf-8", newline="\n") as f:
            for s in sites:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        print()
        print(f"清单已写入 {OUT_STATS}")
        print(f"出处已写入 {OUT_SITES}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
