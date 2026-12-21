@echo off
setlocal
pushd "%~dp0"
py -3 device_maintenance_app.py
set "APP_EXIT=%ERRORLEVEL%"
echo.
pause
popd
exit /b %APP_EXIT%
