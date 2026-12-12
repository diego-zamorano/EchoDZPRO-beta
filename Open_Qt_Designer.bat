@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pyside6-designer.exe" (
    echo Run Start_EchoDZPRO.bat first.
    pause
    exit /b 1
)
".venv\Scripts\pyside6-designer.exe" "echodzpro\ui\main.ui"
exit /b %ERRORLEVEL%
