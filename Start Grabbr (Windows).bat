@echo off
title Grabbr
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo.
  echo  Python is not installed. Get it free from https://www.python.org/downloads/
  echo  During install, TICK "Add python.exe to PATH". Then double-click this file again.
  echo.
  pause & exit /b
)
if not exist ".venv\Scripts\python.exe" (
  echo  First-time setup, this takes a minute...
  %PY% -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
)
".venv\Scripts\python.exe" app.py %*
pause
