#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识库检索器 —— 纯标准库。向量相似度 + 中文关键词加权（混合检索）。

用法:
    python search.py "约定的解除条件成就是否必然产生解除权"
    python search.py "违约金过高" --top 8
    python search.py "股东出资责任" --layer private     # 只搜自有材料
    python search.py "合同解除" --json                  # 输出 JSON（供其他程序调用）

设计要点:
    1. 纯向量检索对法条序号、当事人姓名这类精确匹配不敏感，故加 n-gram 关键词加权。
    2. 每条结果都带出处（文章、领域、链接），满足法律场景的可追溯要求。
"""

import argparse
import array
import json
import math
import os
import re
import sys
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INDEX_DIR = os.path.join(ROOT, "rag", "index")
CHUNKS_PATH = os.path.join(INDEX_DIR, "chunks.jsonl")
VECTORS_PATH = os.path.join(INDEX_DIR, "vectors.f32")
META_PATH = os.path.join(INDEX_DIR, "index_meta.json")

from kb_config import ollama_url
EMBED_MODEL = "legal-embed-v1"
KEYWORD_WEIGHT = 0.18

# 语料层级标签与采信优先级（数字越小越优先）
LAYER_LABEL = {
    "wiki": "法条/概念镜像",
    "private": "自有材料",
    "sources": "扩展源",
    "warnings": "效力警示源",
}
LAYER_PRIORITY = {"wiki": 0, "private": 1, "sources": 2, "warnings": 3}


def is_warning(c):
    """阶段4效力警示源：带 warning 标志或属于 warnings 层。"""
    return bool(c.get("warning")) or c.get("layer") == "warnings"


def layer_priority(c):
    return LAYER_PRIORITY.get(c.get("layer"), 2)


def layer_label(c):
    return LAYER_LABEL.get(c.get("layer"), c.get("layer") or "未知层")


def load_index():
    if not os.path.exists(CHUNKS_PATH) or not os.path.exists(VECTORS_PATH):
        raise SystemExit("索引不存在，请先运行 build_index.py")
    meta = json.load(open(META_PATH, encoding="utf-8"))
    chunks = [json.loads(l) for l in open(CHUNKS_PATH, encoding="utf-8") if l.strip()]
    vecs = array.array("f")
    with open(VECTORS_PATH, "rb") as f:
        vecs.frombytes(f.read())
    dim = meta["dim"]
    if len(vecs) != len(chunks) * dim:
        raise SystemExit(f"索引损坏：向量数 {len(vecs)//dim} 与 chunk 数 {len(chunks)} 不符")
    return meta, chunks, vecs


def embed_one(text):
    payload = json.dumps({"model": EMBED_MODEL, "input": [text]}).encode("utf-8")
    req = urllib.request.Request(
        ollama_url() + "/api/embed", data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        vec = json.load(r)["embeddings"][0]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


_PUNCT_CHARS = (
    " \t\n\r，。、；：！？" "\u201c\u201d\u2018\u2019"
    "（）《》〈〉【】〔〕" "[]{}<>" ",.;:!?()\"'"
)
_PUNCT_RE = re.compile("[" + re.escape(_PUNCT_CHARS) + "]+")


def grams(text, n=2):
    """中文按 n-gram，英文/数字按整词。"""
    text = _PUNCT_RE.sub(" ", text)
    out = set()
    for token in text.split():
        if re.fullmatch(r"[A-Za-z0-9\-]+", token):
            out.add(token.lower())
        else:
            for i in range(len(token) - n + 1):
                out.add(token[i:i + n])
    return out


def keyword_score(qgrams, text):
    if not qgrams:
        return 0.0
    tg = grams(text)
    if not tg:
        return 0.0
    hit = len(qgrams & tg)
    return hit / len(qgrams)


def search(query, top=6, layer=None):
    meta, chunks, vecs = load_index()
    dim = meta["dim"]
    q = embed_one(query)
    qg = grams(query)

    scored = []
    for i, c in enumerate(chunks):
        if layer and c.get("layer") != layer:
            continue
        v = vecs[i * dim:(i + 1) * dim]
        s = sum(a * b for a, b in zip(q, v))
        if qg:
            s += KEYWORD_WEIGHT * keyword_score(qg, c["text"])
        scored.append((s, i))

    scored.sort(reverse=True)
    results = []
    for s, i in scored[:top]:
        c = dict(chunks[i])
        c["score"] = round(float(s), 4)
        results.append(c)
    return results, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--layer", default=None,
                    help="按层过滤：wiki / private / sources / warnings")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-chars", type=int, default=420, help="每条结果截断长度")
    args = ap.parse_args()

    query = " ".join(args.query)
    results, meta = search(query, args.top, args.layer)

    if args.json:
        print(json.dumps({"query": query, "results": results}, ensure_ascii=False, indent=1))
        return 0

    print()
    print(f"查询：{query}")
    print(f"索引：{meta['chunks']} chunk × {meta['dim']} 维   模型：{meta['embed_model']}")
    print("=" * 78)
    for n, r in enumerate(results, 1):
        warn = is_warning(r)
        tag = "⚠ 效力警示源" if warn else layer_label(r)
        print(f"\n[{n}] 相似度 {r['score']:.4f}  |  {tag}  |  {r.get('domain','')}")
        print(f"    {r.get('title','')}  ▸  {r.get('heading','')}")

        bits = []
        if r.get("source_level"):
            bits.append(f"等级 {r['source_level']}")
        if r.get("source_name"):
            bits.append(f"来源 {r['source_name']}")
        if r.get("tier") or r.get("confidence"):
            bits.append(f"{r.get('tier','')} {r.get('confidence','')}".strip())
        if r.get("verification"):
            bits.append(f"核验 {r['verification']}")
        if bits:
            print("    " + " ｜ ".join(bits))

        if r.get("source_url"):
            print(f"    链接：{r['source_url']}")
        elif r.get("source_ref"):
            print(f"    文献：{r['source_ref']}")
        if r.get("publish_date"):
            print(f"    日期：{r['publish_date']}")

        if warn:
            note = r.get("authority_note") or "非正式法源，仅作参考，不得作为结论依据"
            print(f"    ⚠ 效力提示：{note}")

        body = r["text"].replace("\n", " ")
        body = re.sub(r"\s{2,}", " ", body)
        print(f"    {body[:args.max_chars]}")
    print("\n" + "=" * 78)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f"错误：{e}")
        sys.exit(1)
