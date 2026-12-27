@echo off
setlocal
set "HAND_BLENDER=%ProgramFiles%\Blender Foundation\Blender 5.3\blender-launcher.exe"
if not exist "%HAND_BLENDER%" set "HAND_BLENDER=blender.exe"
if not exist "%~dp0models\hand_master.blend" (
    echo Falta models\hand_master.blend.
    exit /b 1
)
if /i "%~1"=="--verify" (
    start "" "%HAND_BLENDER%" --disable-autoexec "%~dp0models\hand_master.blend" --python "%~dp0scripts\blender_panel.py" --python "%~dp0scripts\validate_panel.py"
) else (
    start "" "%HAND_BLENDER%" --disable-autoexec "%~dp0models\hand_master.blend" --python "%~dp0scripts\blender_panel.py"
)
