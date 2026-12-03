@echo off
setlocal
cd /d "%~dp0"
call "%~dp0create_desktop_shortcut.bat"
exit /b %ERRORLEVEL%
