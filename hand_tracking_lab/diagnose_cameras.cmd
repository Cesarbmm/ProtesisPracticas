@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ejecute primero setup_tracking_lab.ps1.
    exit /b 1
)
".venv\Scripts\python.exe" -B tools\camera_diagnostics.py %*
exit /b %errorlevel%
