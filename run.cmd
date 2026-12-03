@echo off
REM 统一入口：所有命令用 run.cmd 调用，避免 python / pip 指向不同解释器。
REM 换机器时改下面这一行，或指向项目自己的 .venv\Scripts\python.exe
set "PY=C:\Users\snigger\.workbuddy-ai\binaries\python\envs\default\Scripts\python.exe"
"%PY%" %*
