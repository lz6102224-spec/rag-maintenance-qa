@echo off
REM Unified entry point. Always call through run.cmd / run.sh so that
REM python and pip resolve to the same interpreter.
REM
REM Interpreter lookup order:
REM   1. PY environment variable (explicit override)
REM   2. .env.local (not committed), e.g.  set "PY=C:\path\to\python.exe"
REM   3. .venv\Scripts\python.exe  (project virtualenv)
REM   4. python on PATH
REM
REM If python and pip point to different environments on your machine,
REM write the correct interpreter into .env.local instead of editing this file.
REM
REM NOTE: keep this file ASCII-only. Chinese comments get mangled under the
REM GBK code page, and cmd can end up executing fragments of a REM line.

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
