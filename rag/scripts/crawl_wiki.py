#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
法律概念 Wiki 抓取器 —— 纯标准库实现，无第三方依赖。

用法:
    python crawl_wiki.py              # 增量更新（只抓 lastmod 变化或缺失的文章）
    python crawl_wiki.py --full       # 全量重抓
    python crawl_wiki.py --limit 5    # 只抓 5 篇（调试用）
    python crawl_wiki.py --dry-run    # 只列出将要抓取的条目，不发请求

输出:
    corpus/markdown/wiki/<slug>.md          文章正文（含 YAML frontmatter）
    rag/data/wiki_manifest.json             清单（lastmod / hash / 元数据）

设计要点:
    1. 无第三方依赖，避免定时任务因库版本腐化而失效。
    2. 增量判断用 sitemap 的 lastmod + 正文 hash 双重校验。
    3. 礼貌抓取：串行 + 固定间隔，失败重试 3 次。
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(ROOT, "corpus", "markdown", "wiki")
DATA_DIR = os.path.join(ROOT, "rag", "data")
MANIFEST = os.path.join(DATA_DIR, "wiki_manifest.json")
SITEMAP_URL = "https://wiki.legalagi.cn/sitemap.xml"
SITEMAP_CACHE = os.path.join(DATA_DIR, "sitemap.xml")
UA = "Mozilla/5.0 (compatible; LegalKbBuilder/1.0; personal research use)"
DELAY = 0.35
RETRIES = 3

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "param", "source", "track", "wbr"}
SKIP_TAGS = {"script", "style", "nav", "aside", "svg", "noscript", "button", "form"}


# ---------------------------------------------------------------- 轻量 DOM

class Node:
    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag, attrs=None):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []

    @property
    def cls(self):
        return self.attrs.get("class", "")


class DomBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        if self.skip_depth or tag in SKIP_TAGS:
            return
        self.stack[-1].children.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.skip_depth:
            return
        if data.strip() or "\u3000" in data:
            self.stack[-1].children.append(data)


def find_all(node, pred, acc=None):
    if acc is None:
        acc = []
    for ch in node.children:
        if isinstance(ch, Node):
            if pred(ch):
                acc.append(ch)
            find_all(ch, pred, acc)
    return acc


def find_first(node, pred):
    for ch in node.children:
        if isinstance(ch, Node):
            if pred(ch):
                return ch
            r = find_first(ch, pred)
            if r is not None:
                return r
    return None


def prune(node, pred):
    """就地删除满足条件的节点及其子树。"""
    kept = []
    for ch in node.children:
        if isinstance(ch, Node):
            if pred(ch):
                continue
            prune(ch, pred)
        kept.append(ch)
    node.children = kept


def text_of(node):
    if isinstance(node, str):
        return node
    if node.tag in SKIP_TAGS:
        return ""
    return "".join(text_of(c) for c in node.children)


def norm(s):
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


# ---------------------------------------------------------------- 转 Markdown

def render(node, depth=0):
    """把 DOM 子树渲染成 Markdown 文本。"""
    if isinstance(node, str):
        return node

    t = node.tag

    if t in ("h1", "h2", "h3", "h4", "h5", "h6"):
        level = int(t[1])
        body = inline(node).strip()
        if not body:
            return ""
        return "\n\n" + "#" * level + " " + body + "\n\n"

    if t == "p":
        body = inline(node).strip()
        return "\n\n" + body + "\n\n" if body else ""

    if t == "br":
        return "\n"

    if t == "hr":
        return "\n\n---\n\n"

    if t == "blockquote":
        body = render_children(node).strip()
        lines = [ln for ln in body.split("\n") if ln.strip()]
        return "\n\n" + "\n".join("> " + ln.strip() for ln in lines) + "\n\n"

    if t == "ul":
        return "\n\n" + render_list(node, ordered=False, depth=depth) + "\n\n"

    if t == "ol":
        return "\n\n" + render_list(node, ordered=True, depth=depth) + "\n\n"

    if t == "table":
        return "\n\n" + render_table(node) + "\n\n"

    if t == "div" and "related-tags" in node.cls:
        names = [norm(text_of(a)) for a in find_all(node, lambda n: n.tag == "a")]
        names = [n for n in names if n]
        return "\n\n" + "、".join(names) + "\n\n" if names else ""

    if t == "pre":
        return "\n\n```\n" + text_of(node).rstrip() + "\n```\n\n"

    return render_children(node)


def render_children(node):
    return "".join(render(c, depth=0) for c in node.children)


def render_list(node, ordered=False, depth=0):
    out = []
    idx = 1
    for li in [c for c in node.children if isinstance(c, Node) and c.tag == "li"]:
        marker = f"{idx}. " if ordered else "- "
        inner = ""
        for c in li.children:
            if isinstance(c, Node) and c.tag in ("ul", "ol"):
                inner += "\n" + render_list(c, c.tag == "ol", depth + 1)
            else:
                inner += inline(c) if isinstance(c, Node) and c.tag in (
                    "strong", "em", "b", "i", "code", "a", "span"
                ) else render(c)
        body = " ".join(inner.split("\n")[0:1]).strip() if "\n" not in inner else inner.strip()
        lines = body.split("\n")
        head = "  " * depth + marker + lines[0].strip()
        tail = ["  " * (depth + 1) + ln.strip() for ln in lines[1:] if ln.strip()]
        out.append("\n".join([head] + tail))
        idx += 1
    return "\n".join(out)


def render_table(node):
    rows = find_all(node, lambda n: n.tag == "tr")
    if not rows:
        return ""
    grid = []
    for tr in rows:
        cells = [c for c in tr.children if isinstance(c, Node) and c.tag in ("td", "th")]
        grid.append([norm(inline(c)) for c in cells])
    if not grid:
        return ""
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    lines = ["| " + " | ".join(grid[0]) + " |",
             "|" + "|".join([" --- "] * width) + "|"]
    for r in grid[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


INLINE_BOLD = {"strong", "b"}
INLINE_EM = {"em", "i"}


def inline(node):
    if isinstance(node, str):
        return node
    t = node.tag
    if t in ("script", "style"):
        return ""
    body = "".join(inline(c) for c in node.children)
    if t in INLINE_BOLD:
        s = body.strip()
        return f"**{s}**" if s else ""
    if t in INLINE_EM:
        s = body.strip()
        return f"*{s}*" if s else ""
    if t == "code":
        return f"`{body.strip()}`" if body.strip() else ""
    if t == "br":
        return "\n"
    return body


def tidy(md):
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = re.sub(r"\*\*\s*\*\*", "", md)
    return md.strip() + "\n"


# ---------------------------------------------------------------- 抓取

def http_get(url, timeout=30):
    req = urllib.request.Request(
        urllib.parse.quote(url, safe=":/?=&%#"),
        headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def load_sitemap():
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        xml = http_get(SITEMAP_URL, timeout=30)
        with open(SITEMAP_CACHE, "w", encoding="utf-8") as f:
            f.write(xml)
    except Exception as e:
        print(f"[warn] sitemap 拉取失败，改用本地缓存: {e}")
        if not os.path.exists(SITEMAP_CACHE):
            raise SystemExit("无 sitemap 且无缓存，无法继续")
        xml = open(SITEMAP_CACHE, encoding="utf-8").read()

    entries = re.findall(r"<url><loc>(.*?)</loc><lastmod>(.*?)</lastmod></url>", xml)
    arts = [(u, d) for u, d in entries if "/article/" in u]
    return arts


def parse_article(html):
    """返回 (title, domain, meta_dict, markdown_body)"""
    dom = DomBuilder()
    dom.feed(html)
    root = dom.root

    title = ""
    h1 = find_first(root, lambda n: n.tag == "h1" and "article-title" in n.cls)
    if h1 is not None:
        title = norm(text_of(h1))

    domain = ""
    for a in find_all(root, lambda n: n.tag == "a" and n.attrs.get("href", "").startswith("../domain/")):
        domain = norm(text_of(a))
        break

    meta = {}
    meta_div = find_first(root, lambda n: n.tag == "div" and "article-meta" in n.cls)
    if meta_div is not None:
        for sp in find_all(meta_div, lambda n: n.tag == "span"):
            txt = norm(text_of(sp))
            if not txt:
                continue
            if "domain-tag" in sp.cls:
                meta["domain"] = txt
            elif "tier-badge" in sp.cls:
                meta["tier"] = txt
            elif "conf-badge" in sp.cls:
                meta["confidence"] = txt
            elif "meta-item" in sp.cls:
                if txt.startswith("复检"):
                    meta["recheck"] = txt.split(":", 1)[-1].strip()
                elif txt.startswith("最后更新"):
                    meta["updated"] = txt.split(":", 1)[-1].strip()
                elif txt.startswith("引用来源"):
                    meta["sources"] = txt.split(":", 1)[-1].strip()

    content = find_first(root, lambda n: n.tag == "div" and "article-content" in n.cls)
    if content is not None:
        prune(content, lambda n: "anchor-card" in n.cls)
    body = tidy(render_children(content)) if content is not None else ""

    return title, (domain or meta.get("domain", "")), meta, body


def slug_from_url(url):
    name = url.rsplit("/", 1)[-1]
    if name.endswith(".html"):
        name = name[:-5]
    return name


def safe_filename(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def build_frontmatter(title, domain, meta, url, lastmod, digest):
    lines = ["---"]
    lines.append(f'title: "{title}"')
    lines.append(f'domain: "{domain}"')
    if meta.get("tier"):
        lines.append(f'tier: "{meta["tier"]}"')
    if meta.get("confidence"):
        lines.append(f'confidence: "{meta["confidence"]}"')
    if meta.get("recheck"):
        lines.append(f'recheck: "{meta["recheck"]}"')
    if meta.get("updated"):
        lines.append(f'wiki_updated: "{meta["updated"]}"')
    if meta.get("sources"):
        lines.append(f'source_count: {meta["sources"]}')
    lines.append(f'lastmod: "{lastmod}"')
    lines.append(f'source_url: "{url}"')
    lines.append("source_layer: wiki")
    lines.append("source_name: 法律概念 Wiki (wiki.legalagi.cn)")
    lines.append("usage: personal research only; do not redistribute")
    lines.append(f'content_hash: "{digest}"')
    lines.append(f'fetched_at: "{time.strftime("%Y-%m-%d %H:%M:%S")}"')
    lines.append("---")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="全量重抓")
    ap.add_argument("--limit", type=int, default=0, help="只抓 N 篇")
    ap.add_argument("--dry-run", action="store_true", help="只列出计划")
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    manifest = {}
    if os.path.exists(MANIFEST):
        try:
            manifest = json.load(open(MANIFEST, encoding="utf-8"))
        except Exception:
            manifest = {}

    arts = load_sitemap()
    print(f"sitemap 文章数: {len(arts)}")

    todo = []
    for url, lastmod in arts:
        slug = slug_from_url(url)
        rec = manifest.get(slug)
        path = os.path.join(OUT_DIR, safe_filename(slug) + ".md")
        if args.full or rec is None or not os.path.exists(path):
            todo.append((url, lastmod, slug))
        elif rec.get("lastmod") != lastmod:
            todo.append((url, lastmod, slug))

    if args.limit:
        todo = todo[: args.limit]

    print(f"待抓取: {len(todo)} 篇（已是最新 {len(arts) - len(todo)} 篇）")
    if args.dry_run:
        for u, d, s in todo[:20]:
            print(f"  {d}  {s}")
        return 0

    ok = skipped = failed = 0
    t0 = time.time()
    for i, (url, lastmod, slug) in enumerate(todo, 1):
        path = os.path.join(OUT_DIR, safe_filename(slug) + ".md")
        html = None
        for attempt in range(1, RETRIES + 1):
            try:
                html = http_get(url)
                break
            except Exception as e:
                if attempt == RETRIES:
                    print(f"  [{i}/{len(todo)}] FAIL {slug}: {e}")
                    failed += 1
                else:
                    time.sleep(1.5 * attempt)
        if html is None:
            continue

        try:
            title, domain, meta, body = parse_article(html)
        except Exception as e:
            print(f"  [{i}/{len(todo)}] PARSE-FAIL {slug}: {e}")
            failed += 1
            continue

        if len(body) < 200:
            print(f"  [{i}/{len(todo)}] EMPTY {slug} (body {len(body)} chars)")
            failed += 1
            continue

        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        rec = manifest.get(slug)
        if rec and rec.get("hash") == digest and os.path.exists(path) and not args.full:
            manifest[slug]["lastmod"] = lastmod
            skipped += 1
            continue

        fm = build_frontmatter(title or slug, domain, meta, url, lastmod, digest)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(fm + "\n\n" + body)

        manifest[slug] = {
            "url": url,
            "lastmod": lastmod,
            "hash": digest,
            "title": title or slug,
            "domain": domain,
            "tier": meta.get("tier", ""),
            "confidence": meta.get("confidence", ""),
            "chars": len(body),
            "file": os.path.basename(path),
            "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        ok += 1
        if i % 25 == 0 or i == len(todo):
            print(f"  [{i}/{len(todo)}] 已保存 {ok} 篇，耗时 {time.time()-t0:.0f}s")
        time.sleep(DELAY)

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print(f"\n完成：新增/更新 {ok}，未变化 {len(arts) - ok - failed}，失败 {failed}，用时 {time.time()-t0:.0f}s")
    print(f"清单：{MANIFEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
