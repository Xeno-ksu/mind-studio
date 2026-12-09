@echo off
setlocal EnableExtensions
pushd "%~dp0"
if errorlevel 1 goto folder_error
docker compose stop
if errorlevel 1 goto stop_error
echo.
echo MindCut is stopped. Projects, credentials and downloaded models are retained.
echo Run Start-Docker.bat to start it again.
popd
pause
exit /b 0

:stop_error
echo Could not stop MindCut. Make sure Docker Desktop is running and review the error above.
popd
pause
exit /b 1

:folder_error
echo Could not open the application folder.
pause
exit /b 1
