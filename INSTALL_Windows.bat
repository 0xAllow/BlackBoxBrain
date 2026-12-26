@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
call START_BlackBoxBrain.bat --prepare %*
set "RC=%errorlevel%"
if not "%RC%"=="2" goto done
if not "%~1"=="" goto done
if defined BBB_NO_PAUSE goto done
where winget >nul 2>nul
if errorlevel 1 goto done
choice /C YN /M "Install Python 3.13 x64 for this user with WinGet"
if errorlevel 2 goto done
if not errorlevel 1 goto done
winget install --id Python.Python.3.13 --exact --architecture x64 --scope user --source winget
if errorlevel 1 goto done
if not exist "%LocalAppData%\Programs\Python\Python313\python.exe" (
  echo Reopen INSTALL_Windows.bat to finish application setup.
  goto done
)
"%LocalAppData%\Programs\Python\Python313\python.exe" -I -B startup.py --prepare %*
set "RC=%errorlevel%"
:done
if not defined BBB_NO_PAUSE pause
exit /b %RC%
