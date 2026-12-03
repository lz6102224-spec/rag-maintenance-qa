#!/usr/bin/env bash
# 统一入口：避免 python / pip 指向不同解释器。
# 换机器时改这一行，或 export PY=/path/to/.venv/bin/python
PY="${PY:-C:/Users/snigger/.workbuddy-ai/binaries/python/envs/default/Scripts/python.exe}"
exec "$PY" "$@"
