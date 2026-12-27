@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ejecute primero setup_tracking_lab.ps1.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m src %*
if errorlevel 1 pause
