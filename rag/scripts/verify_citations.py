#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
条文核验器 —— 把抽取到的《法名》第X条 引用，逐条比对权威法规原文。

数据源：LawRefBook/Laws（源自国家法律法规数据库的结构化汇编，含版本日期）
用法:
    python verify_citations.py                # 核验全部
    python verify_citations.py --top 15       # 只核验引用量前 15 的法律
    python verify_citations.py --law 公司法    # 只核验某部

输出:
    rag/data/law_sources/*.md      缓存的法规原文
    rag/data/verification.json     核验结果
    控制台报告                      覆盖度 + 越界清单

核验能力回答两个问题：
    1. 这部法是否存在、当前版本共有多少条
    2. 被引用的条号是否真实存在于该法
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "rag", "data")
SRC_DIR = os.path.join(DATA, "law_sources")
TREE = os.path.join(DATA, "laws_tree.json")
CITES = os.path.join(DATA, "citations.json")
OUT = os.path.join(DATA, "verification.json")

RAW = "https://raw.githubusercontent.com/LawRefBook/Laws/master/"
UA = "Mozilla/5.0 (compatible; LegalKbVerifier/1.0)"

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
ART_RE = re.compile(r"^第([零〇一二两三四五六七八九十百千]{1,8})条")


def cn2int(s):
    total = section = num = 0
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


def strip_prefix(name):
    n = name.replace("中华人民共和国", "")
    return n.strip()


# 别名 -> 仓库中的文件名主干（不含版本日期）
MANUAL = {
    "个保法": "个人信息保护法",
    "民法典": "民法典",
    "民诉法解释": "最高人民法院关于适用《中华人民共和国民事诉讼法》的解释",
    "证据规定": "最高人民法院关于民事诉讼证据的若干规定",
    "民事证据规定": "最高人民法院关于民事诉讼证据的若干规定",
    "担保制度解释": "最高人民法院关于适用《中华人民共和国民法典》有关担保制度的解释",
    "合同编通则解释": "最高人民法院关于适用《中华人民共和国民法典》合同编通则若干问题的解释",
    "建工解释": "最高人民法院关于审理建设工程施工合同纠纷案件适用法律问题的解释（一）",
    "建工司法解释": "最高人民法院关于审理建设工程施工合同纠纷案件适用法律问题的解释（一）",
    "建工解释一": "最高人民法院关于审理建设工程施工合同纠纷案件适用法律问题的解释（一）",
    "九民纪要": "全国法院民商事审判工作会议纪要",
    "破产法解释二": "最高人民法院关于适用《中华人民共和国企业破产法》若干问题的规定（二）",
    "仲裁裁决执行规定": "最高人民法院关于人民法院办理仲裁裁决执行案件若干问题的规定",
    "变更追加规定": "最高人民法院关于民事执行中变更、追加当事人若干问题的规定",
    "税收征管法": "税收征收管理法",
    "公司法解释": "最高人民法院关于适用《中华人民共和国公司法》若干问题的规定（三）",
    "公司法解释三": "最高人民法院关于适用《中华人民共和国公司法》若干问题的规定（三）",
    "民法典婚姻家庭编解释": "最高人民法院关于适用《中华人民共和国民法典》婚姻家庭编的解释（一）",
    "婚姻家庭编解释": "最高人民法院关于适用《中华人民共和国民法典》婚姻家庭编的解释（一）",
    "民法典继承编解释": "最高人民法院关于适用《中华人民共和国民法典》继承编的解释（一）",
    "民法典物权编解释": "最高人民法院关于适用《中华人民共和国民法典》物权编的解释（一）",
    "民法典总则编解释": "最高人民法院关于适用《中华人民共和国民法典》总则编若干问题的解释",
    "侵权责任编解释": "最高人民法院关于适用《中华人民共和国民法典》侵权责任编的解释（一）",
}


def load_tree():
    d = json.load(open(TREE, encoding="utf-8"))
    files = [i["path"] for i in d["tree"]
             if i["type"] == "blob" and i["path"].endswith(".md")
             and not i["path"].startswith("DLC/")]
    # stem -> newest path（文件名带版本日期，取字典序最大即最新）
    by_stem = defaultdict(list)
    for p in files:
        base = p.split("/")[-1][:-3]
        m = re.match(r"^(.*?)\((\d{4}-\d{2}-\d{2})\)$", base)
        stem = m.group(1) if m else base
        by_stem[stem].append((p, m.group(2) if m else ""))
    best = {}
    for stem, items in by_stem.items():
        items.sort(key=lambda x: x[1])
        best[stem] = items[-1][0]
    return files, best


KIND_WORDS = ["解释", "规定", "纪要", "办法", "条例", "细则", "答复", "批复"]


def resolve(law, best):
    """
    把引用中的法律名解析为仓库文件路径（可能是多个，如民法典分编）。

    关键约束：司法解释类文件（名称含"解释/规定/纪要"等）不得匹配到它所要解释的母法，
    否则会出现"《民法典婚姻家庭编解释》第3条 → 民法典共1118条"这类假阳性。
    """
    name = strip_prefix(law)
    if name in MANUAL:
        name = MANUAL[name]
    name = strip_prefix(name)

    if name in best:
        return [best[name]], name

    if name == "民法典":
        paths = [p for s, p in best.items() if p.startswith("民法典/") and s != "_index"]
        return paths, "民法典（分编）"

    alt = re.sub(r"[《》〈〉（）()]", "", name)
    if alt in best:
        return [best[alt]], alt

    name_kinds = [w for w in KIND_WORDS if w in name]
    cands = []
    for stem in best:
        stem_kinds = [w for w in KIND_WORDS if w in stem]
        # 类型必须一致：解释类只能配解释类，母法只能配母法
        if name_kinds:
            if not any(w in stem for w in name_kinds):
                continue
        else:
            if stem_kinds:
                continue
        if name in stem or stem in name:
            cands.append(stem)

    if not cands:
        return [], None
    cands.sort(key=lambda s: abs(len(s) - len(name)))
    return [best[cands[0]]], cands[0]


def fetch(path, retries=3):
    safe = re.sub(r'[\\/:*?"<>|]', "_", path.replace("/", "__"))
    local = os.path.join(SRC_DIR, safe)
    if os.path.exists(local) and os.path.getsize(local) > 200:
        return open(local, encoding="utf-8").read()
    url = RAW + urllib.parse.quote(path)
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                text = r.read().decode("utf-8", errors="replace")
            os.makedirs(SRC_DIR, exist_ok=True)
            with open(local, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            return text
        except Exception as e:
            last = e
            if attempt < retries:
                time.sleep(2 * attempt)
    raise last


def article_numbers(text):
    nums = set()
    for line in text.split("\n"):
        m = ART_RE.match(line.strip())
        if m:
            n = cn2int(m.group(1))
            if n:
                nums.add(n)
    return nums


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=0)
    ap.add_argument("--law", default=None)
    args = ap.parse_args()

    if not os.path.exists(TREE):
        print("缺少 laws_tree.json，先运行抓取步骤")
        return 1
    if not os.path.exists(CITES):
        print("缺少 citations.json，先运行 extract_citations.py")
        return 1

    files, best = load_tree()
    cites = json.load(open(CITES, encoding="utf-8"))

    ranked = sorted(cites.items(), key=lambda x: -sum(x[1].values()))
    if args.law:
        ranked = [(k, v) for k, v in ranked if args.law in k]
    if args.top:
        ranked = ranked[:args.top]

    results = {}
    total_cites = covered = 0
    bad = []

    for law, arts in ranked:
        paths, matched = resolve(law, best)
        if not paths:
            results[law] = {"found": False, "reason": "未在法规库中匹配到"}
            continue
        try:
            nums = set()
            for p in paths:
                nums |= article_numbers(fetch(p))
            if not nums:
                results[law] = {"found": False, "reason": "文件已取到但未解析出条号", "paths": paths}
                continue
            valid, invalid = [], []
            for a, cnt in arts.items():
                a = int(a)
                (valid if a in nums else invalid).append((a, cnt))
            n_cites = sum(c for _, c in arts.items())
            total_cites += n_cites
            covered += sum(c for _, c in valid)
            results[law] = {
                "found": True,
                "matched_name": matched,
                "paths": paths,
                "total_articles": max(nums),
                "article_count": len(nums),
                "citations": n_cites,
                "valid": len(valid),
                "invalid": len(invalid),
                "invalid_list": sorted(a for a, _ in invalid),
            }
            for a, cnt in invalid:
                bad.append((law, a, cnt, max(nums)))
        except Exception as e:
            results[law] = {"found": False, "reason": f"抓取失败: {e}"}

    json.dump(results, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- 报告 ----
    found = [k for k, v in results.items() if v.get("found")]
    missing = [k for k, v in results.items() if not v.get("found")]
    print()
    print("=" * 78)
    print(f"核验法律 {len(results)} 部 | 成功定位 {len(found)} 部 | 未定位 {len(missing)} 部")
    print(f"可核验引用 {total_cites} 处 | 条号存在 {covered} 处 | 越界 {total_cites - covered} 处")
    if total_cites:
        print(f"条号命中率 {covered / total_cites * 100:.1f}%")
    print("=" * 78)

    if bad:
        print()
        print("越界引用（条号超出该法总条数）：")
        for law, a, cnt, mx in sorted(bad, key=lambda x: (-x[2], x[0]))[:25]:
            print(f"  《{strip_prefix(law)}》第{a}条  出现{cnt}次  (该法共{mx}条)")
        if len(bad) > 25:
            print(f"  ...另有 {len(bad) - 25} 部法律存在越界引用")

    if missing:
        print()
        print("未定位的法律（多为地方文件、纪要或名称变体）：")
        for k in missing[:15]:
            print(f"  {k}  <- {results[k].get('reason','')}")
        if len(missing) > 15:
            print(f"  ...共 {len(missing)} 部")

    print()
    print(f"明细已写入 {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
