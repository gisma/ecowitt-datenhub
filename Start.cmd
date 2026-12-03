@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
  echo Python ab Version 3.11 wird benoetigt. Anleitung: docs\windows.md
  pause
  exit /b 1
)
py -3 -m ecowitt_hub menue
pause
