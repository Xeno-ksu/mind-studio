@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run Setup-MindCut.bat. See README.md for instructions.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" serve.py --open
if errorlevel 1 pause
