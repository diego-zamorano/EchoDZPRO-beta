@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" -c "import sys,struct; assert sys.version_info[:3]==(3,13,5) and struct.calcsize('P')==8"
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --console --name EchoDZPRO --add-data "echodzpro\ui\probe.ui;echodzpro\ui" --add-data "echodzpro\ui\main.ui;echodzpro\ui" --add-data "echodzpro\ui\sonar_symbol.png;echodzpro\ui" --add-data "docs;docs" EchoDZPRO.py
if errorlevel 1 goto fail
"dist\EchoDZPRO\EchoDZPRO.exe" --check
if errorlevel 1 goto fail
"dist\EchoDZPRO\EchoDZPRO.exe" --smoke-gui
if errorlevel 1 goto fail
echo Minimal package smoke checks passed. Not a production release.
pause
exit /b 0
:fail
echo Build or smoke test failed.
pause
exit /b 1
