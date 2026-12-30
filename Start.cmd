@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH="
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" -m multstudio gui
if errorlevel 1 pause
exit /b
:missing
echo Run Install.cmd or use the Portable archive.
pause
exit /b 1
