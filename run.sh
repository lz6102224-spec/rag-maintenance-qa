#!/usr/bin/env bash
# 统一入口：避免 python / pip 指向不同解释器。
#
# 解释器查找顺序：
#   1. $PY               环境变量显式指定
#   2. .env.local        本地配置（不入库），内容形如 PY=/path/to/python
#   3. .venv             项目虚拟环境（Unix: bin/python，Windows: Scripts/python.exe）
#   4. PATH 里的 python3 / python
#
# 本机若 python 与 pip 指向不同环境，把正确的解释器写进 .env.local 即可，
# 不必修改本文件。
set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -z "$PY" ] && [ -f "$ROOT/.env.local" ]; then
  # shellcheck disable=SC1091
  . "$ROOT/.env.local"
fi

if [ -z "$PY" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PY="$ROOT/.venv/bin/python"
  elif [ -x "$ROOT/.venv/Scripts/python.exe" ]; then
    PY="$ROOT/.venv/Scripts/python.exe"
  elif command -v python3 >/dev/null 2>&1; then
    PY="python3"
  else
    PY="python"
  fi
fi

exec "$PY" "$@"
