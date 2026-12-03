@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title DualAgent Workbench - Setup
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

rem Reuse a working virtual environment. Activation is intentionally not used.
if exist "%VENV_PY%" (
  "%VENV_PY%" --version >nul 2>&1
  if not errorlevel 1 goto :install_deps
  echo An incomplete Python environment was found. Recreating it...
)
if exist "%~dp0.venv" rmdir /s /q "%~dp0.venv"

rem Prefer the Python Launcher, then fall back to python on PATH.
where py >nul 2>nul
if not errorlevel 1 goto :try_py

goto :try_python

:try_py
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 goto :try_python
py -3 -m venv "%~dp0.venv"
if errorlevel 1 goto :setup_failed
goto :install_deps

:try_python
where python >nul 2>nul
if errorlevel 1 goto :python_missing
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 goto :python_too_old
python -m venv "%~dp0.venv"
if errorlevel 1 goto :setup_failed

:install_deps
if not exist "%VENV_PY%" goto :setup_failed
"%VENV_PY%" -m ensurepip --upgrade
if errorlevel 1 goto :setup_failed
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 goto :setup_failed
"%VENV_PY%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 goto :setup_failed

echo.
echo Setup completed successfully.
echo You can now run run_windows.bat.
if /i "%~1"=="--no-pause" exit /b 0
pause
exit /b 0

:python_missing
echo Python 3.10 or newer was not found.
echo Install Python 3.10+ and enable the Python Launcher or Add Python to PATH.
goto :setup_failed

:python_too_old
echo The selected Python version is older than 3.10. Please install Python 3.10+.
goto :setup_failed

:setup_failed
echo.
echo Setup failed. The error above should indicate whether Python or package installation failed.
if /i "%~1"=="--no-pause" exit /b 1
pause
exit /b 1
