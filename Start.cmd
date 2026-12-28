@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
  python "%~dp0desktop.py" "%~1"
) else (
  py -3 "%~dp0desktop.py" "%~1"
)
if errorlevel 1 pause
