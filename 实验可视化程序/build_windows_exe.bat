@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DualAgent Workbench - Windows EXE Build
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
  echo Preparing the Python environment first...
  call "%~dp0setup_windows.bat" --no-pause
  if errorlevel 1 goto :build_failed
)
if not exist "%VENV_PY%" goto :build_failed

"%VENV_PY%" -m pip install --upgrade pyinstaller
if errorlevel 1 goto :build_failed

if exist "%~dp0build" rmdir /s /q "%~dp0build"
if exist "%~dp0dist\DualAgentExperimentWorkbench" rmdir /s /q "%~dp0dist\DualAgentExperimentWorkbench"

"%VENV_PY%" -m PyInstaller --noconfirm --clean --windowed --onedir --name DualAgentExperimentWorkbench --collect-all matplotlib --collect-all numpy --collect-all openpyxl --add-data "data;data" main.py
if errorlevel 1 goto :build_failed

set "EXE=%~dp0dist\DualAgentExperimentWorkbench\DualAgentExperimentWorkbench.exe"
if not exist "%EXE%" goto :build_failed

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_desktop_shortcut.ps1" -ExePath "%EXE%"
if errorlevel 1 goto :shortcut_warning

echo.
echo Windows desktop build completed.
echo EXE: "%EXE%"
echo Desktop shortcut created.
goto :build_done

:shortcut_warning
echo.
echo The EXE build succeeded, but automatic shortcut creation failed.
echo You can run create_desktop_shortcut.bat to create a source launcher shortcut,
echo or use create_desktop_shortcut.ps1 -ExePath with the EXE path shown below.
echo EXE: "%EXE%"

:build_done
pause
exit /b 0

:build_failed
echo.
echo Windows EXE build failed. Review the error messages above.
pause
exit /b 1
