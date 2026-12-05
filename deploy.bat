@echo off
setlocal

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy.ps1" %*
set "DEPLOY_EXIT_CODE=%ERRORLEVEL%"

if /I not "%~1"=="-Startup" pause
exit /b %DEPLOY_EXIT_CODE%
