#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本地法律问答 —— 检索增强（RAG）+ 本地模型作答，全程不出机器。

用法:
    python ask.py "约定的解除条件成就是否必然产生解除权"
    python ask.py "违约金过高如何调整" --top 8
    python ask.py "股东出资加速到期" --layer private     # 只用自有材料
    python ask.py "合同解除后果" --sources-only         # 只给检索结果，不调模型
    python ask.py "问题" --model legal-27b-q4-v1 --temp 0.2

设计要点:
    1. 强制防幻觉：资料中没有的条文序号必须标注"待核"，不得猜测。
    2. 答案末尾附完整出处，满足可追溯要求。
    3. 区分资料原文与模型归纳，避免把推断误当法条。
"""

import argparse
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from search import search, layer_label, layer_priority, is_warning  # noqa: E402
from kb_config import ollama_url  # noqa: E402

DEFAULT_MODEL = "legal-27b-q4-v1"
NUM_CTX = 32768

SYSTEM = """你是中国法律实务辅助助手，服务于执业律师。你的回答必须严格锚定在给定的检索资料上。

硬性规则：
1. 引用法条必须写明法律全称与条文序号。资料中若未出现具体条文序号，只写法律名称并注明"具体条文待核"，严禁猜测或编造编号。
2. 资料未覆盖的内容，明确写"现有资料未涉及此点"，不要用常识补充，不要假设事实。
3. 区分三类内容并标明：〔资料原文〕为资料中的表述；〔归纳〕为你对多条资料的整合；〔提示〕为你的实务建议。
4. 若不同资料的表述存在冲突或时效差异，必须指出冲突并说明以哪个为准、依据是什么。
5. 用简体中文回答，结构清晰，不使用夸张措辞。
6. 标注〔效力警示源〕或带 ⚠ 的资料（地方法院指导意见、审判指南、法官会议纪要等）不是正式法律渊源，只能作为参考线索，严禁单独作为结论依据；引用时必须注明其效力层级与适用范围，并与法律、行政法规、司法解释核对。"""


def build_context(results):
    parts = []
    for i, r in enumerate(results, 1):
        layer = layer_label(r)
        head = f"[{i}] {r.get('title','')} ▸ {r.get('heading','')}（{layer}｜{r.get('domain','')}）"
        if r.get("source_level"):
            head += f"｜等级 {r['source_level']}"
        if r.get("source_name"):
            head += f"｜来源 {r['source_name']}"
        if r.get("verification"):
            head += f"｜核验 {r['verification']}"
        if is_warning(r):
            note = r.get("authority_note") or "非正式法源"
            head = ("⚠ " + head
                    + f"\n〔效力警示源·仅作参考·不得作为结论依据｜{note}〕")
        parts.append(head + "\n" + r["text"].strip())
    return "\n\n".join(parts)


def ask_llm(model, prompt, temperature, num_ctx):
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "system": SYSTEM,
        "stream": True,
        "options": {"temperature": temperature, "num_ctx": num_ctx},
    }).encode("utf-8")
    req = urllib.request.Request(
        ollama_url() + "/api/generate", data=payload,
        headers={"Content-Type": "application/json"},
    )
    out = []
    stats = {}
    with urllib.request.urlopen(req, timeout=900) as r:
        for line in r:
            if not line.strip():
                continue
            d = json.loads(line)
            if "response" in d:
                out.append(d["response"])
                sys.stdout.write(d["response"])
                sys.stdout.flush()
            if d.get("done"):
                stats = d
    return "".join(out), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--layer", default=None)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--temp", type=float, default=0.3)
    ap.add_argument("--ctx", type=int, default=NUM_CTX)
    ap.add_argument("--sources-only", action="store_true")
    args = ap.parse_args()

    query = " ".join(args.query)
    results, meta = search(query, args.top, args.layer)

    # 按采信层级稳定排序：法条/概念镜像 > 自有材料 > 扩展源 > 效力警示源；同层按相关度
    results = sorted(results, key=lambda r: (layer_priority(r), -r["score"]))

    print()
    print("=" * 78)
    print(f"问题：{query}")
    print(f"检索：{len(results)} 条 / 索引共 {meta['chunks']} chunk")
    print("=" * 78)
    print()

    if args.sources_only:
        for i, r in enumerate(results, 1):
            tag = "⚠ 效力警示源" if is_warning(r) else layer_label(r)
            print(f"[{i}] {r['score']:.4f}  {tag}  {r['title']} ▸ {r['heading']}")
            if r.get("source_name") or r.get("source_level"):
                print(f"    {r.get('source_level','')} {r.get('source_name','')}".strip())
            print(f"    {r.get('source_url') or r.get('source_ref','')}")
            if is_warning(r):
                print(f"    ⚠ {r.get('authority_note') or '非正式法源，仅作参考'}")
            print()
        return 0

    ctx = build_context(results)
    prompt = (
        "以下是检索到的资料，请仅依据这些资料回答问题。\n\n"
        "【检索资料】\n" + ctx + "\n\n"
        "【问题】\n" + query + "\n\n"
        "【回答要求】先给结论，再分点论述，每条关键表述标注依据的资料编号，如[1][3]。"
        "资料不足以支撑的部分直接说明，不要补写。"
    )

    answer, stats = ask_llm(args.model, prompt, args.temp, args.ctx)

    print("\n")
    print("-" * 78)
    print("出处：")
    seen = set()
    for i, r in enumerate(results, 1):
        key = (r.get("title"), r.get("heading"))
        if key in seen:
            continue
        seen.add(key)
        layer = layer_label(r)
        mark = "⚠ " if is_warning(r) else ""
        print(f"  [{i}] {mark}{r.get('title','')} ▸ {r.get('heading','')}（{layer}｜{r.get('domain','')}）")
        if r.get("source_url"):
            print(f"      {r['source_url']}")
        elif r.get("source_ref"):
            print(f"      {r['source_ref']}")
        if is_warning(r):
            print(f"      ⚠ {r.get('authority_note') or '非正式法源，仅作参考，不得作为结论依据'}")

    if stats:
        ec = stats.get("eval_count", 0)
        ed = stats.get("eval_duration", 1) / 1e9
        print(f"\n模型：{args.model}   生成 {ec} token，{ed:.1f}s，{ec/ed:.1f} tok/s")
    print()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f"错误：{e}")
        sys.exit(1)
