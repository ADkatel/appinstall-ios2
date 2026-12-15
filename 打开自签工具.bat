@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PY="
if exist "%~dp0tools\python\pythonw.exe" set "PY=%~dp0tools\python\pythonw.exe"
if defined PY goto run
if exist "%~dp0tools\pythonw.exe" set "PY=%~dp0tools\pythonw.exe"
if defined PY goto run
where pythonw >nul 2>nul
if not errorlevel 1 set "PY=pythonw"
if defined PY goto run
where python >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto run
echo Python not found. Put pythonw.exe under tools\python\ (portable) or install Python 3 with PATH enabled.
pause
exit /b 1
:run
start "" "%PY%" "%~dp0tools\appsync_gui.py"
exit /b 0
