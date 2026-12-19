#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识库索引构建器 —— 纯标准库，通过 Ollama API 调用 bge-m3。

用法:
    python build_index.py                # 增量构建（只处理新增/变更的文件）
    python build_index.py --rebuild      # 全量重建（换 embedding 模型时必须用这个）
    python build_index.py --stats        # 只统计现状

输出（均在 rag/index/）:
    chunks.jsonl      每条 chunk 的原文与元数据（换 embedding 模型时复用，无需重切分）
    vectors.f32       归一化后的向量，float32 连续存储
    index_meta.json   构建信息（模型 digest、维度、chunk 数、构建时间）

设计要点:
    1. chunks 与 vectors 分离存储 —— 换 embedding 模型只需重算向量，不必重切分。
    2. 向量在构建时归一化，查询时余弦相似度退化为点积，纯 Python 也够快。
    3. 按法律文本特性切分：法规按条、文章按标题层级。
"""

import argparse
import array
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORPUS = os.path.join(ROOT, "corpus", "markdown")
INDEX_DIR = os.path.join(ROOT, "rag", "index")
CHUNKS_PATH = os.path.join(INDEX_DIR, "chunks.jsonl")
VECTORS_PATH = os.path.join(INDEX_DIR, "vectors.f32")
META_PATH = os.path.join(INDEX_DIR, "index_meta.json")

from kb_config import ollama_url
EMBED_MODEL = "legal-embed-v1"
BATCH = 16
MAX_CHARS = 1100
MIN_CHARS = 40
OVERLAP = 120

LAYERS = {
    "wiki": "外部镜像层（法律概念 Wiki）",
    "private": "自有材料层",
    "sources": "阶段3扩展源（实务文章 / 学术论文 / 书籍摘录）",
    "warnings": "阶段4效力警示源（地方指导意见 / 审判指南 / 会议纪要）",
}

# 检索与问答中的采信优先级（数字越小越优先）
LAYER_PRIORITY = {"wiki": 0, "private": 1, "sources": 2, "warnings": 3}
WARNING_LAYERS = {"warnings"}


# ---------------------------------------------------------------- frontmatter

def split_frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    raw = text[3:end].strip()
    body = text[end + 4:].lstrip("\n")
    meta = {}
    for line in raw.split("\n"):
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        meta[k.strip()] = v
    return meta, body


# ---------------------------------------------------------------- 切分

HEAD_RE = re.compile(r"^(#{1,4})\s+(.*)$")


def chunk_by_heading(body, meta, filename):
    """
    按 H2 主节聚合切分：H3/H4 作为小节内联保留在所属 H2 内，
    使每个 chunk 保持完整语义单元（法律文本中，脱离主节的碎片无法正确理解）。

    超长主节按窗口切分并保留重叠；过短主节与相邻主节合并。
    """
    lines = body.split("\n")
    sections = []          # [(h2_title, [lines])]
    cur_title = ""
    cur_lines = []

    for ln in lines:
        m = HEAD_RE.match(ln)
        if m and len(m.group(1)) == 2:
            if cur_lines or cur_title:
                sections.append((cur_title, cur_lines))
            cur_title = m.group(2).strip()
            cur_lines = []
        elif m and len(m.group(1)) == 1:
            # 文档标题行跳过，标题已在 frontmatter
            continue
        else:
            cur_lines.append(ln)
    if cur_lines or cur_title:
        sections.append((cur_title, cur_lines))

    merged = [(title, "\n".join(ls).strip()) for title, ls in sections]

    # 累积相邻主节，直到接近上限再切分：保证 chunk 落在 600-1100 字区间，
    # 避免短文章被切成大量碎片（碎片会让检索失去上下文）。
    chunks = []
    buf_text = []
    buf_len = 0
    buf_titles = []

    def flush():
        nonlocal buf_text, buf_len, buf_titles
        if not buf_text:
            return
        prefix = " / ".join([t for t in buf_titles if t]) or meta.get("title", "")
        chunks.extend(split_long("\n\n".join(buf_text), prefix, meta, filename))
        buf_text, buf_len, buf_titles = [], 0, []

    for title, text in merged:
        if not text.strip():
            continue
        piece = (("## " + title + "\n") if title else "") + text
        if buf_text and buf_len + len(piece) > MAX_CHARS:
            flush()
        buf_text.append(piece)
        buf_len += len(piece)
        buf_titles.append(title)
    flush()
    return chunks


def split_long(text, prefix, meta, filename):
    """超长段落按字符窗口 + 重叠切分。"""
    if len(text) <= MAX_CHARS:
        return [make_chunk(text, prefix, meta, filename, 0)]
    out = []
    start = 0
    idx = 0
    while start < len(text):
        end = min(start + MAX_CHARS, len(text))
        if end < len(text):
            # 尽量在句号/换行处断开
            cut = max(text.rfind("。", start + MAX_CHARS // 2, end),
                      text.rfind("\n", start + MAX_CHARS // 2, end))
            if cut > start:
                end = cut + 1
        out.append(make_chunk(text[start:end], prefix, meta, filename, idx))
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
        idx += 1
    return out


def _as_bool(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "on", "是")


def make_chunk(text, heading, meta, filename, seq):
    # 上下文前缀只放文章标题；小节标题已在正文内联，避免重复
    title = meta.get("title", "")
    full = f"【{title}】\n{text}" if title else text
    layer = meta.get("source_layer", "wiki")
    # 阶段4效力警示标记：source_layer 为 warnings 或显式 warning: true
    warning = layer in WARNING_LAYERS or _as_bool(meta.get("warning", ""))
    return {
        "text": full,
        "layer": layer,
        "title": title or filename,
        "domain": meta.get("domain", ""),
        "tier": meta.get("tier", ""),
        "confidence": meta.get("confidence", ""),
        "source_url": meta.get("source_url", ""),
        "source_name": meta.get("source_name", ""),
        # 以下为阶段3/4新增字段，仅新增不改动既有字段
        "source_level": meta.get("source_level", ""),
        "source_ref": meta.get("source_ref", ""),
        "publish_date": meta.get("publish_date", ""),
        "captured_date": meta.get("captured_date", ""),
        "verification": meta.get("verification", ""),
        "authority_note": meta.get("authority_note", ""),
        "warning": warning,
        "heading": heading,
        "file": filename,
        "seq": seq,
        "chars": len(full),
    }


# ---------------------------------------------------------------- embedding

def embed_batch(texts):
    payload = json.dumps({"model": EMBED_MODEL, "input": texts}).encode("utf-8")
    req = urllib.request.Request(
        ollama_url() + "/api/embed", data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.load(r)
    return data["embeddings"]


def normalize(vec):
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return vec
    return [x / norm for x in vec]


# ---------------------------------------------------------------- 主流程

def collect_files():
    files = []
    for layer in LAYERS:
        d = os.path.join(CORPUS, layer)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.lower().endswith(".md"):
                continue
            # 说明文件与草稿不进入索引
            if name.lower().startswith(("readme", "_", "draft")):
                continue
            files.append((layer, os.path.join(d, name), name))
    return files


def load_existing():
    """读取已有 chunks，按文件分组，用于增量判断。"""
    if not os.path.exists(CHUNKS_PATH):
        return {}
    by_file = {}
    try:
        with open(CHUNKS_PATH, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                c = json.loads(line)
                by_file.setdefault(c["file"], []).append(c)
    except Exception:
        return {}
    return by_file


def load_vector_cache():
    """
    加载已有向量，按文件分组，用于增量复用。

    vectors.f32 与 chunks.jsonl 逐条对齐（同一构建循环写入），
    故按 chunks.jsonl 的全局行序切分向量即可精确对应每个 chunk。
    返回 ({文件名: [向量, ...]}, 维度)；任一环节不一致则返回 ({}, 0)，
    调用方退化为对相应文件重新嵌入。
    """
    if not (os.path.exists(CHUNKS_PATH) and os.path.exists(VECTORS_PATH)
            and os.path.exists(META_PATH)):
        return {}, 0
    try:
        meta = json.load(open(META_PATH, encoding="utf-8"))
        # 换了 embedding 模型绝不复用旧向量
        if meta.get("embed_model") != EMBED_MODEL:
            return {}, 0
        dim = int(meta.get("dim") or 0)
        if dim <= 0:
            return {}, 0
        vecs = array.array("f")
        with open(VECTORS_PATH, "rb") as f:
            vecs.frombytes(f.read())
        chunks = [json.loads(l) for l in open(CHUNKS_PATH, encoding="utf-8") if l.strip()]
        if len(vecs) != len(chunks) * dim:
            return {}, 0
        cache = {}
        for i, c in enumerate(chunks):
            cache.setdefault(c["file"], []).append(vecs[i * dim:(i + 1) * dim])
        return cache, dim
    except Exception:
        return {}, 0


def file_digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="全量重建（换 embedding 模型时必须）")
    ap.add_argument("--stats", action="store_true", help="只输出统计")
    args = ap.parse_args()

    os.makedirs(INDEX_DIR, exist_ok=True)

    files = collect_files()
    if not files:
        print("未找到语料。请先把 markdown 文件放入 corpus/markdown/wiki 或 private。")
        return 1

    existing = {} if args.rebuild else load_existing()
    vec_cache, cache_dim = ({}, 0) if args.rebuild else load_vector_cache()

    if args.stats:
        print(f"语料文件: {len(files)}")
        for layer in LAYERS:
            n = len([1 for l, _, _ in files if l == layer])
            print(f"  {layer}: {n} 篇")
        if os.path.exists(CHUNKS_PATH):
            with open(CHUNKS_PATH, encoding="utf-8") as f:
                print(f"已有 chunk: {sum(1 for _ in f)}")
        if os.path.exists(META_PATH):
            print("索引信息:", json.load(open(META_PATH, encoding="utf-8")))
        return 0

    # 1) 切分 + 复用：只处理新增或内容变化的文件
    all_chunks = []
    vectors = []          # 与 all_chunks 对齐，待嵌入者为 None
    need_embed = []       # 需要嵌入的 all_chunks 下标
    reused = 0
    built = 0
    reused_vec = 0

    for layer, path, name in files:
        digest = file_digest(path)
        prev = existing.get(name)
        if prev and prev[0].get("file_hash") == digest:
            base = len(all_chunks)
            all_chunks.extend(prev)
            cached = vec_cache.get(name)
            if cached and cache_dim and len(cached) == len(prev):
                vectors.extend(list(v) for v in cached)
                reused_vec += len(prev)
            else:
                for k in range(len(prev)):
                    vectors.append(None)
                    need_embed.append(base + k)
            reused += 1
            continue

        text = open(path, encoding="utf-8").read()
        meta, body = split_frontmatter(text)
        cs = chunk_by_heading(body, meta, name)
        for c in cs:
            c["file_hash"] = digest
            c["layer"] = meta.get("source_layer", layer)
        base = len(all_chunks)
        all_chunks.extend(cs)
        for k in range(len(cs)):
            vectors.append(None)
            need_embed.append(base + k)
        built += 1

    print(f"文件 {len(files)} 篇：复用 {reused}（复用向量 {reused_vec} 条），重新切分 {built}")
    print(f"chunk 总数: {len(all_chunks)}")

    if not all_chunks:
        print("没有可索引的 chunk")
        return 1

    # 2) 向量化：仅嵌入新增/变更的 chunk，未变部分复用已有向量
    if need_embed:
        print(f"开始向量化（模型 {EMBED_MODEL}，待嵌入 {len(need_embed)}/{len(all_chunks)} chunk）...")
        t0 = time.time()
        done_cnt = 0
        for i in range(0, len(need_embed), BATCH):
            idxs = need_embed[i:i + BATCH]
            batch = [all_chunks[k]["text"] for k in idxs]
            vecs = embed_batch(batch)
            for k, v in zip(idxs, vecs):
                vectors[k] = normalize(v)
            done_cnt += len(idxs)
            if done_cnt % 160 == 0 or done_cnt == len(need_embed):
                el = time.time() - t0
                rate = done_cnt / el if el > 0 else 0
                print(f"  {done_cnt}/{len(need_embed)}  {rate:.0f} chunk/s")
    else:
        print("全部 chunk 均复用已有向量，无需重新嵌入。")

    if any(v is None for v in vectors):
        print("错误：存在未计算向量的 chunk")
        return 1

    dim = len(vectors[0])
    if any(len(v) != dim for v in vectors):
        print("错误：向量维度不一致")
        return 1

    # 3) 落盘
    with open(CHUNKS_PATH, "w", encoding="utf-8", newline="\n") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    flat = array.array("f")
    for v in vectors:
        flat.extend(v)
    with open(VECTORS_PATH, "wb") as f:
        flat.tofile(f)

    meta = {
        "embed_model": EMBED_MODEL,
        "dim": dim,
        "chunks": len(all_chunks),
        "files": len(files),
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "layers": {l: len([1 for c in all_chunks if c.get("layer") == l]) for l in LAYERS},
    }
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)

    print(f"\n完成：{len(all_chunks)} chunk × {dim} 维")
    print(f"  向量文件 {os.path.getsize(VECTORS_PATH)/1e6:.1f} MB")
    print(f"  索引目录 {INDEX_DIR}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f"错误：{e}")
        sys.exit(1)
