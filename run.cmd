@echo off
REM 统一入口：所有命令用 run.cmd 调用，避免 python / pip 指向不同解释器。
REM
REM 解释器查找顺序：
REM   1. 已设置的 PY 环境变量
REM   2. .env.local（不入库），内容形如  set "PY=C:\path\to\python.exe"
REM   3. .venv\Scripts\python.exe
REM   4. PATH 里的 python
REM
REM 本机若 python 与 pip 指向不同环境，把正确的解释器写进 .env.local 即可，
REM 不必修改本文件。

setlocal

if not defined PY (
  if exist "%~dp0.env.local" call "%~dp0.env.local"
)

if not defined PY (
  if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY=%~dp0.venv\Scripts\python.exe"
  ) else (
    set "PY=python"
  )
)

"%PY%" %*
exit /b %ERRORLEVEL%
