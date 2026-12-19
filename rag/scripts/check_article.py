#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
单条法条核验 —— 给定《法名》和条号，查证该条是否存在并返回原文。

用法:
    python check_article.py "公司法" 266
    python check_article.py "民法典" 585
    python check_article.py "劳动合同法" 113      # 预期不存在，用于抓错引
    python check_article.py "民法典" 585 --no-text  # 只判存在性，不打印原文

退出码:
    0  条文存在
    1  条文不存在（越界）
    2  法律未找到或抓取失败
    3  参数错误

数据源：LawRefBook/Laws 缓存，与 verify_citations.py 共用 rag\\data\\law_sources。
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from verify_citations import (  # noqa: E402
    cn2int, fetch, load_tree, resolve, strip_prefix, ART_RE
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def split_articles(text):
    """把法规全文切成 {条号: 条文} 字典。"""
    lines = text.split("\n")
    out = {}
    cur = None
    buf = []
    for line in lines:
        s = line.strip()
        m = ART_RE.match(s)
        if m:
            n = cn2int(m.group(1))
            if n:
                if cur is not None:
                    out[cur] = "\n".join(buf).strip()
                cur = n
                buf = [s]
                continue
        if cur is not None:
            buf.append(s)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("law")
    ap.add_argument("article", type=int)
    ap.add_argument("--no-text", action="store_true")
    args = ap.parse_args()

    if args.article <= 0:
        print("条号必须为正整数")
        return 3

    files, best = load_tree()
    paths, matched = resolve(args.law, best)
    if not paths:
        print(f"[未找到] 法规库中没有匹配《{args.law}》的文件")
        print("         可尝试：中华人民共和国公司法 / 公司法 / 个保法 等写法")
        return 2

    articles = {}
    try:
        for p in paths:
            articles.update(split_articles(fetch(p)))
    except Exception as e:
        print(f"[抓取失败] {e}")
        return 2

    if not articles:
        print(f"[解析失败] {matched} 未解析出任何条文")
        return 2

    total = max(articles)

    if args.article in articles:
        print(f"[存在] 《{strip_prefix(matched)}》第{args.article}条（该法共 {total} 条）")
        if not args.no_text:
            print("-" * 60)
            print(articles[args.article])
            print("-" * 60)
        return 0

    print(f"[不存在] 《{strip_prefix(matched)}》共 {total} 条，没有第{args.article}条")
    near = sorted(a for a in articles if abs(a - args.article) <= 3)
    if near:
        print(f"         相邻条号：{', '.join('第%d条' % a for a in near)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
