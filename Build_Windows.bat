@echo off
setlocal
cd /d "%~dp0"
if not defined ECHO_BUILD_ENV set "ECHO_BUILD_ENV=%~dp0.build-env"
if not exist "%ECHO_BUILD_ENV%\Scripts\python.exe" py -3.13 -m venv "%ECHO_BUILD_ENV%"
if not exist "%ECHO_BUILD_ENV%\Scripts\python.exe" goto fail
"%ECHO_BUILD_ENV%\Scripts\python.exe" -c "import sys,struct; assert sys.version_info[:3]==(3,13,5) and struct.calcsize('P')==8"
if errorlevel 1 goto fail
"%ECHO_BUILD_ENV%\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements-build.txt
if errorlevel 1 goto fail
"%ECHO_BUILD_ENV%\Scripts\python.exe" -m pip check
if errorlevel 1 goto fail
"%ECHO_BUILD_ENV%\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --console --name EchoDZPRO --add-data "echodzpro\ui\probe.ui;echodzpro\ui" --add-data "echodzpro\ui\main.ui;echodzpro\ui" --add-data "echodzpro\ui\sonar_symbol.png;echodzpro\ui" --add-data "docs;docs" --add-data "THIRD_PARTY_NOTICES.txt;." --collect-submodules numpy._core --collect-submodules scipy --collect-all rasterio --collect-data pyproj EchoDZPRO.py
if errorlevel 1 goto fail
copy /y Verify_Windows.bat dist\EchoDZPRO\Verify_Windows.bat
if errorlevel 1 goto fail
copy /y THIRD_PARTY_NOTICES.txt dist\EchoDZPRO\THIRD_PARTY_NOTICES.txt
if errorlevel 1 goto fail
if not exist dist\EchoDZPRO\licenses mkdir dist\EchoDZPRO\licenses
copy /y licenses\*.txt dist\EchoDZPRO\licenses\
if errorlevel 1 goto fail
copy /y Windows_Beta.txt dist\EchoDZPRO\Windows_Beta.txt
if errorlevel 1 goto fail
call dist\EchoDZPRO\Verify_Windows.bat
if errorlevel 1 goto fail
echo Minimal package smoke checks passed. Not a production release.
if not defined CI pause
exit /b 0
:fail
echo Build or smoke test failed.
if not defined CI pause
exit /b 1
