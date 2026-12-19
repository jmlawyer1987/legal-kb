#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识库一键更新 —— 抓取增量 + 重建索引，供定时任务调用。

用法:
    python update_kb.py            # 增量更新
    python update_kb.py --full     # 全量重抓
    python update_kb.py --check    # 只做健康检查，不抓取

流程:
    1. crawl_wiki.py   从站点地图做增量抓取
    2. build_index.py  重新切分与向量化
    3. 写入 logs/kb-update.log

退出码:
    0  成功
    1  抓取或建索引失败
    2  环境不健康（Ollama 未启动 / 索引缺失）
"""

import json
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kb_config import ollama_url  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "rag", "scripts")
LOG_DIR = os.path.join(ROOT, "logs")
LOG = os.path.join(LOG_DIR, "kb-update.log")
META = os.path.join(ROOT, "rag", "index", "index_meta.json")


def log(msg):
    os.makedirs(LOG_DIR, exist_ok=True)
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def ollama_ok():
    try:
        base = ollama_url()
        with urllib.request.urlopen(base + "/api/version", timeout=5) as r:
            v = json.load(r).get("version", "?")
        return True, v
    except Exception as e:
        return False, str(e)


def run(script, extra=None):
    cmd = [sys.executable, os.path.join(SCRIPTS, script)] + (extra or [])
    log(f"执行 {script} {' '.join(extra or [])}".strip())
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    tail = (p.stdout or "").strip().split("\n")[-3:]
    for t in tail:
        log("   " + t)
    if p.returncode != 0:
        err = (p.stderr or "").strip().split("\n")[-3:]
        for e in err:
            log("   ERR " + e)
    return p.returncode


def main():
    args = sys.argv[1:]
    full = "--full" in args
    check_only = "--check" in args

    log("=" * 60)
    log("知识库更新开始" + ("（全量）" if full else "（增量）"))

    ok, ver = ollama_ok()
    if not ok:
        log(f"环境异常：Ollama 未响应 - {ver}")
        return 2
    log(f"Ollama 就绪，版本 {ver}")

    if check_only:
        if os.path.exists(META):
            m = json.load(open(META, encoding="utf-8"))
            log(f"索引现状：{m['chunks']} chunk × {m['dim']} 维，构建于 {m['built_at']}")
            log(f"分层：{m.get('layers')}")
        else:
            log("索引尚未构建")
        return 0

    rc1 = run("crawl_wiki.py", ["--full"] if full else [])
    if rc1 != 0:
        log("抓取失败，终止")
        return 1

    rc2 = run("build_index.py")
    if rc2 != 0:
        log("建索引失败")
        return 1

    if os.path.exists(META):
        m = json.load(open(META, encoding="utf-8"))
        log(f"完成：{m['chunks']} chunk × {m['dim']} 维，{m['files']} 篇语料，分层 {m.get('layers')}")

    log("知识库更新结束")
    return 0


if __name__ == "__main__":
    sys.exit(main())
