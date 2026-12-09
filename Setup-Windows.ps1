$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Write-Host ''
Write-Host 'MindCut Studio - local setup' -ForegroundColor Green
Write-Host 'Creates a virtual environment and installs Python dependencies.'
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { & py -3.11 -m venv .venv }
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv .venv
    } else {
        throw 'Install Python 3.12 from python.org, enable Add Python to PATH, then run setup again.'
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create a Python environment. Install Python 3.11 or 3.12.' }
}
& '.venv\Scripts\python.exe' -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'pip setup failed. Check your internet connection.' }
& '.venv\Scripts\python.exe' -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Read the error above, then rerun this script.' }
if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host 'Install FFmpeg and put ffmpeg.exe and ffprobe.exe on PATH, then reopen the terminal.' -ForegroundColor Yellow
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host 'Install Ollama from https://ollama.com/download/windows for local AI analysis.' -ForegroundColor Yellow
} else {
    Write-Host 'To download the default local model, run: ollama pull llama3.2:3b'
}
Write-Host ''
Write-Host 'Setup complete. Double-click Start-MindCut.bat to open the studio.' -ForegroundColor Green
