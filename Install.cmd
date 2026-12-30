@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONNOUSERSITE=1"
where python.exe >nul 2>nul || goto launcher
python.exe -I -B -c "import sys;sys.exit(0 if sys.version_info[:2]==(3,14) else 1)" >nul 2>nul || goto launcher
python.exe -I -B tooling\source_setup.py %*
exit /b %errorlevel%
:launcher
where py.exe >nul 2>nul || goto missing
py.exe -3.14 -I -B tooling\source_setup.py %*
exit /b %errorlevel%
:missing
echo Install CPython 3.14 x64, FFmpeg and FFprobe 8+ first. See docs\INSTALL.md.
exit /b 1
