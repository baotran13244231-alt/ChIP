@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-windows.ps1"
if errorlevel 1 (
    echo Build failed. See the error above.
    pause
    exit /b 1
)
pause
