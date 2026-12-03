@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DualAgent Workbench - Launcher
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto :repair_environment
"%VENV_PY%" -c "import tkinter, matplotlib, numpy" >nul 2>&1
if errorlevel 1 goto :repair_environment
goto :launch

:repair_environment
echo Python environment is missing or incomplete. Preparing it now...
call "%~dp0setup_windows.bat" --no-pause
if errorlevel 1 goto :launch_failed
if not exist "%VENV_PY%" goto :launch_failed

:launch
echo.
echo Starting DualAgent Experiment Workbench...
echo Keep this console window open while the workbench is running.
echo.
"%VENV_PY%" "%~dp0main.py"
set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" goto :app_failed
exit /b 0

:app_failed
echo.
echo The application exited with error code %APP_EXIT%.
echo The traceback or error message should be visible above.
pause
exit /b %APP_EXIT%

:launch_failed
echo.
echo The workbench could not be started. Run setup_windows.bat and review the messages above.
pause
exit /b 1
