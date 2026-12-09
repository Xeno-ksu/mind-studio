@echo off
setlocal EnableExtensions
pushd "%~dp0"
if errorlevel 1 goto folder_error

where docker >nul 2>nul
if errorlevel 1 goto missing_docker
docker compose version >nul 2>nul
if errorlevel 1 goto missing_compose
docker info >nul 2>nul
if errorlevel 1 goto engine_error

if not exist ".env" (
    copy "docker.env.example" ".env" >nul
    if errorlevel 1 goto config_error
)

echo Starting MindCut Studio in Docker Desktop.
echo The first build downloads Python, FFmpeg and application dependencies.
echo Your projects and speech-model cache are kept in persistent Docker volumes.
docker compose up -d --build --wait --wait-timeout 180
if errorlevel 1 goto start_error

set "MINDCUT_ADDRESS="
for /f "delims=" %%A in ('docker compose port mindcut 8000') do set "MINDCUT_ADDRESS=%%A"
if not defined MINDCUT_ADDRESS set "MINDCUT_ADDRESS=127.0.0.1:8000"
echo.
echo MindCut is ready at http://%MINDCUT_ADDRESS%
echo Open Settings to enter your FreeLLMAPI key and test the connection.
echo Closing this window leaves MindCut running in Docker Desktop.
echo Use Stop-Docker.bat when you want to stop it.
start "" "http://%MINDCUT_ADDRESS%"
popd
pause
exit /b 0

:missing_docker
echo Docker was not found. Open Docker Desktop, then reopen this file.
echo If needed, install Docker Desktop for Windows from Docker's official website.
goto failed

:missing_compose
echo Docker Compose is unavailable. Update or repair your Docker Desktop installation.
goto failed

:engine_error
echo Docker Engine is not ready. Open Docker Desktop and wait for Engine running.
echo Use Linux containers for MindCut, then run this file again.
goto failed

:config_error
echo Could not create .env. Extract the complete ZIP to a writable folder and try again.
goto failed

:start_error
echo.
echo MindCut did not become ready. Review the error above.
echo From this folder, run: docker compose logs --tail 80 mindcut
echo If port 8000 is occupied, change MINDCUT_PORT in .env and start again.
echo Existing projects remain in the Docker data volume.
goto failed

:folder_error
echo Could not open the application folder. Extract the ZIP before running this file.
pause
exit /b 1

:failed
popd
pause
exit /b 1
