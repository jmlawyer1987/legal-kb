#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
扩展语料录入工具 —— 纯标准库。

把外部 md/txt 原文加 frontmatter，按命名规则落到阶段3/4语料层。

用法:
    # 阶段3 扩展源（A/B 级）
    python add_source.py --layer sources --level A ^
        --title "合同解除的实务难点" --source "新则" ^
        --url "https://mp.weixin.qq.com/s/xxxx" ^
        --file "D:\\下载\\文章.md"

    # 阶段4 效力警示源
    python add_source.py --layer warnings ^
        --title "劳动争议裁审口径摘录" --source "某高院民一庭" ^
        --ref "某高院民一庭法官会议纪要（2024年第3期）" ^
        --authority-note "系法官会议纪要，非司法解释，不得直接援引。" ^
        --verification "部分核" ^
        --file "D:\\下载\\纪要.md"

落盘位置: corpus/markdown/<layer>/<领域>-<主题>-<来源简称>.md
文件名中的空格与括号会被清除，统一用连字符连接。

之后执行: python rag/scripts/build_index.py        # 增量重建（只嵌入新增 chunk）
"""

import argparse
import datetime
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORPUS = os.path.join(ROOT, "corpus", "markdown")
VALID_LAYERS = ("sources", "warnings")


# ---------------------------------------------------------------- 读写

def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"无法解码文件（非 UTF-8/GB18030）：{path}")


def strip_frontmatter(text):
    """去掉源文件自带的 frontmatter，避免重复。"""
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    if end == -1:
        return text
    return text[end + 4:].lstrip("\n")


def q(s):
    """YAML 双引号字符串。"""
    s = str(s).replace("\\", "\\\\").replace('"', '\\"')
    s = re.sub(r"\s*\n\s*", " ", s).strip()
    return f'"{s}"'


# ---------------------------------------------------------------- 命名

def slug(s, limit=24):
    """只保留中文/字母/数字/连字符，去空格与括号。"""
    s = str(s).strip()
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff-]", "", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:limit] or "未命名"


def build_filename(domain, title, source):
    parts = [slug(domain, 10), slug(title, 24), slug(source, 12)]
    return "-".join(p for p in parts if p) + ".md"


def unique_path(dirpath, filename):
    path = os.path.join(dirpath, filename)
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(filename)
    i = 2
    while os.path.exists(os.path.join(dirpath, f"{stem}-{i}{ext}")):
        i += 1
    return os.path.join(dirpath, f"{stem}-{i}{ext}")


# ---------------------------------------------------------------- 主流程

def main():
    ap = argparse.ArgumentParser(description="录入阶段3扩展源 / 阶段4效力警示源")
    ap.add_argument("--layer", required=True, choices=VALID_LAYERS)
    ap.add_argument("--level", default="B", help="阶段3内部等级 A/B；阶段4固定 warning，忽略此项")
    ap.add_argument("--title", required=True, help="文章标题")
    ap.add_argument("--source", required=True, help="具体出处（公众号/期刊/庭室）")
    ap.add_argument("--url", default="", help="公开链接（与 --ref 至少填一个）")
    ap.add_argument("--ref", default="", help="无链接时的文献信息（卷期/书名页码/文号）")
    ap.add_argument("--domain", default="综合", help="法律领域，如 合同法、劳动法")
    ap.add_argument("--date", default="", help="原文发表/出版日期 YYYY-MM-DD")
    ap.add_argument("--authority-note", default="", help="阶段4必填：效力说明与限制")
    ap.add_argument("--verification", default="未核",
                    choices=["已核", "部分核", "未核"], help="是否与正式法源交叉核对")
    ap.add_argument("--file", required=True, help="原始 md/txt 文件路径")
    args = ap.parse_args()

    if not os.path.exists(args.file):
        raise SystemExit(f"源文件不存在：{args.file}")
    if args.layer == "warnings" and not args.authority_note.strip():
        raise SystemExit("阶段4（warnings）必须提供 --authority-note 说明效力与限制。")
    if not args.url and not args.ref:
        raise SystemExit("必须提供 --url 或 --ref 之一，保证可溯源。")

    if args.layer == "warnings":
        level = "warning"
        warning_line = "warning: true"
    else:
        level = args.level.upper()
        if level not in ("A", "B"):
            raise SystemExit("阶段3 的 --level 只能是 A 或 B。")
        warning_line = ""

    body = strip_frontmatter(read_text(args.file)).strip()
    if not body:
        raise SystemExit("源文件正文为空。")
    if not body.lstrip().startswith("# "):
        body = f"# {args.title}\n\n{body}"

    today = datetime.date.today().isoformat()
    lines = [
        "---",
        f"title: {q(args.title)}",
        f"domain: {q(args.domain)}",
        f"source_layer: {args.layer}",
        f"source_level: {level}",
        f"source_name: {q(args.source)}",
        f"source_url: {q(args.url)}",
        f"source_ref: {q(args.ref)}",
        f"publish_date: {q(args.date)}",
        f"captured_date: {q(today)}",
        f"verification: {q(args.verification)}",
        f"authority_note: {q(args.authority_note)}",
    ]
    if warning_line:
        lines.append(warning_line)
    lines.append("---")
    content = "\n".join(lines) + "\n\n" + body + "\n"

    outdir = os.path.join(CORPUS, args.layer)
    os.makedirs(outdir, exist_ok=True)
    filename = build_filename(args.domain, args.title, args.source)
    outpath = unique_path(outdir, filename)
    with open(outpath, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)

    rel = os.path.relpath(outpath, ROOT)
    print("已写入：" + rel)
    print(f"  层级：{args.layer}｜等级：{level}｜来源：{args.source}")
    print(f"  核验：{args.verification}｜摘录日期：{today}")
    if args.layer == "warnings":
        print("  ⚠ 已标记为效力警示源，检索时将以 ⚠ 显示。")
    print("\n下一步：python rag\\scripts\\build_index.py    # 增量重建，仅嵌入新增 chunk")
    return 0


if __name__ == "__main__":
    sys.exit(main())
