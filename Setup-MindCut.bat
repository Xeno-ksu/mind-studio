@echo off
setlocal
cd /d "%~dp0"
echo.
echo MindCut Studio - first-time setup
echo.
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3.12 -m venv .venv
if not errorlevel 1 goto install
py -3.11 -m venv .venv
if not errorlevel 1 goto install
:use_python
python -m venv .venv
if errorlevel 1 goto no_python
:install
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto install_failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto install_failed
if not exist ".env" copy ".env.example" ".env" >nul
echo.
where ffmpeg >nul 2>&1
if errorlevel 1 echo Install FFmpeg and ffprobe, add their bin folder to PATH, then reopen MindCut.
where ollama >nul 2>&1
if errorlevel 1 echo Install Ollama from https://ollama.com/download/windows for automatic AI selection.
echo The default editorial model can be installed with: ollama pull llama3.2:3b
echo.
echo Setup complete. Open Start-MindCut.bat to launch the studio.
echo Drop a YouTube video link onto the studio to start automatic downloading.
pause
exit /b 0
:no_python
echo Install Python 3.12 from https://www.python.org/downloads/windows/
echo Enable Add Python to PATH, then run this setup again.
pause
exit /b 1
:install_failed
echo Setup could not finish. Check the error above and your internet connection, then retry.
pause
exit /b 1
