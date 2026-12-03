@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Create DualAgent Workbench Desktop Shortcut
where powershell >nul 2>nul
if errorlevel 1 (
  echo Windows PowerShell was not found. A desktop shortcut cannot be created automatically.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_desktop_shortcut.ps1" -TargetPath "%~dp0run_windows.bat"
if errorlevel 1 goto :failed
echo.
echo Source launcher shortcut created on your desktop.
echo It will prepare the Python environment automatically on first launch.
pause
exit /b 0
:failed
echo.
echo Shortcut creation failed. Check PowerShell permissions and the Desktop folder.
pause
exit /b 1
