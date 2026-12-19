#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本地运行配置（不写入仓库）。

模型服务地址等与运行环境相关的配置不保存在仓库中，按以下顺序读取：
    1. 环境变量 LEGAL_KB_OLLAMA
    2. 用户目录配置文件 ~/.legal-kb/config.json，形如：
       {"ollama_url": "http://<本机服务地址>:<端口>"}
"""

import json
import os
from pathlib import Path

CONFIG_PATH = Path.home() / ".legal-kb" / "config.json"


def ollama_url():
    """返回本地模型服务的基础 URL（去掉末尾斜杠）；未配置时报错。"""
    url = os.environ.get("LEGAL_KB_OLLAMA", "").strip()
    if not url:
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            url = str(data.get("ollama_url", "")).strip()
        except Exception:
            url = ""
    if not url:
        raise RuntimeError(
            "未配置本地模型服务地址：请设置环境变量 LEGAL_KB_OLLAMA，"
            "或在 ~/.legal-kb/config.json 中写入 {\"ollama_url\": \"...\"}（见 README）"
        )
    return url.rstrip("/")
