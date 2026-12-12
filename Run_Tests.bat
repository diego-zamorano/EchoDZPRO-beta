@echo off
setlocal
cd /d "%~dp0"
set "LOG=%~dp0Validation_Log.txt"
set "PYTEST_QT_API=pyside6"
set "PYTHONFAULTHANDLER=1"
if not exist ".venv\Scripts\python.exe" goto missing
echo Running tests. Full output will be saved to Validation_Log.txt.
".venv\Scripts\python.exe" -m pip check > "%LOG%" 2>&1
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -c "import sys,struct,PySide6,pyqtgraph,numpy,scipy,pyproj,pytestqt; print(sys.version); print('Qt',PySide6.__version__,'PyQtGraph',pyqtgraph.__version__); assert sys.version_info[:3]==(3,13,5) and struct.calcsize('P')==8" >> "%LOG%" 2>&1
if errorlevel 1 goto fail
".venv\Scripts\python.exe" Validate_EchoDZPRO.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
type "%LOG%"
echo Tests completed. Review skipped tests.
pause
exit /b 0
:missing
echo Virtual environment missing. Run Start_EchoDZPRO.bat.
pause
exit /b 1
:fail
type "%LOG%"
echo Test gate failed. Share Validation_Log.txt for diagnosis.
pause
exit /b 1
