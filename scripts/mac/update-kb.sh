#!/bin/bash
# 法律知识库 macOS 定时更新入口（供 launchd 调用）
# 行为：未运行则拉起本机 Ollama -> 调 update_kb.py 增量抓取并建索引
# 日志：logs/launchd-update.log（本脚本）、logs/kb-update.log（管线）
#
# 本地模型服务地址不写入仓库：优先读环境变量 LEGAL_KB_OLLAMA，
# 其次读用户目录配置 ~/.legal-kb/config.json（字段 ollama_url）。

set -u

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONUTF8=1
export LANG=zh_CN.UTF-8
export LC_ALL=zh_CN.UTF-8

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
KB_ROOT="${KB_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
PYTHON="${PYTHON:-python3}"
LOG_DIR="$KB_ROOT/logs"
LOG="$LOG_DIR/launchd-update.log"

mkdir -p "$LOG_DIR"

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG"; }

log "===== 开始定时更新 ====="
cd "$KB_ROOT" || { log "错误：目录不存在 $KB_ROOT"; exit 1; }

# 读取本机模型服务地址（环境变量优先，其次仓库外配置文件）
OLLAMA_URL="${LEGAL_KB_OLLAMA:-}"
if [ -z "$OLLAMA_URL" ] && [ -f "$HOME/.legal-kb/config.json" ]; then
  OLLAMA_URL="$("$PYTHON" -c 'import json,os;print(json.load(open(os.path.expanduser("~/.legal-kb/config.json"),encoding="utf-8")).get("ollama_url",""))' 2>/dev/null)"
fi
if [ -z "$OLLAMA_URL" ]; then
  log "未配置本地模型服务地址：请设置 LEGAL_KB_OLLAMA 或 ~/.legal-kb/config.json；退出码 2"
  exit 2
fi

check_ollama() {
  /usr/bin/curl -fsS --max-time 5 "$OLLAMA_URL/api/version" >/dev/null 2>&1
}

# 1) 仅在 Ollama 未运行时尝试后台拉起（本机已安装 ollama 才可用）
if ! check_ollama; then
  if command -v ollama >/dev/null 2>&1; then
    log "Ollama 未响应，尝试后台启动 ollama serve"
    nohup ollama serve >> "$LOG_DIR/ollama-serve.log" 2>&1 &
    i=0
    while [ "$i" -lt 30 ]; do
      /bin/sleep 1
      i=$((i + 1))
      check_ollama && break
    done
  else
    log "未找到 ollama 命令；若检索/建索引失败请先 brew install ollama"
  fi
fi

if ! check_ollama; then
  log "Ollama 仍不可用，退出码 2"
  exit 2
fi

# 2) 更新（抓取增量 + 建索引）；--full 可透传
"$PYTHON" rag/scripts/update_kb.py "$@" >> "$LOG" 2>&1
rc=$?
log "update_kb.py 退出码: $rc"
exit "$rc"
