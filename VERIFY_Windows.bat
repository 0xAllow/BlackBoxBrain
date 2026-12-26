@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
call START_BlackBoxBrain.bat --verify-windows %*
set "RC=%errorlevel%"
if not defined BBB_NO_PAUSE pause
exit /b %RC%
