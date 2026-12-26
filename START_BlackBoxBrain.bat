@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "CPROBE=import sys; sys.exit(not (sys.implementation.name == 'cpython' and 11 <= sys.version_info.minor <= 13 and sys.version_info.major == 3 and sys.maxsize.bit_length() == 63))"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -I -B -c "%CPROBE%" >nul 2>nul
  if not errorlevel 1 goto from_venv
)
if defined BBB_NO_PAUSE (
  python -I -B -c "%CPROBE%" >nul 2>nul
  if not errorlevel 1 goto from_python
)
for %%V in (3.13 3.12 3.11) do (
  py -%%V -I -B -c "%CPROBE%" >nul 2>nul
  if not errorlevel 1 (
    set "BBB_BOOT_VERSION=%%V"
    goto from_launcher
  )
)
python -I -B -c "%CPROBE%" >nul 2>nul
if not errorlevel 1 goto from_python
echo Install 64-bit CPython 3.11, 3.12 or 3.13 from python.org and rerun this file. 1>&2
set "RESULT=2"
goto finish
:from_venv
".venv\Scripts\python.exe" -I -B startup.py %*
goto result
:from_launcher
py -%BBB_BOOT_VERSION% -I -B startup.py %*
goto result
:from_python
python -I -B startup.py %*
:result
set "RESULT=%errorlevel%"
:finish
if not "%RESULT%"=="0" if "%~1"=="" if not defined BBB_NO_PAUSE pause
exit /b %RESULT%
