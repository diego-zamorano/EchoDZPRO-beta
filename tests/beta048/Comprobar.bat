@echo off
setlocal
cd /d "%~dp0"
if not exist "..\EchoDZPRO.exe" (
    echo Coloca la carpeta Demo048 junto a EchoDZPRO.exe.
    pause
    exit /b 1
)
set "CI=true"
set "PATH=%SystemRoot%\System32;%SystemRoot%"
for %%V in (PYTHONHOME PYTHONPATH VIRTUAL_ENV PROJ_LIB PROJ_DATA GDAL_DATA QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORM) do set "%%V="
set "PROJ_NETWORK=OFF"
set "LOG=informe-%RANDOM%.txt"
call "..\Verify_Windows.bat" > "%TEMP%\beta-%LOG%" 2>&1
set "CHECK_RESULT=%ERRORLEVEL%"
findstr /V /C:"Report saved to" "%TEMP%\beta-%LOG%" > "%LOG%"
if not "%CHECK_RESULT%"=="0" goto fail
"..\EchoDZPRO.exe" --decode-rsd Synthetic.RSD >> "%LOG%" 2>&1
if errorlevel 1 goto fail
"..\EchoDZPRO.exe" --decode-txt Reflector.txt >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo Lectura sintetica correcta. >> "%LOG%"
echo Pruebas automaticas correctas. Sigue los pasos de LEEME.txt.
goto finish
:fail
echo Fallo en la comprobacion. >> "%LOG%"
echo Fallo en la comprobacion.
if defined ECHO_UNATTENDED exit /b 1
:finish
echo Informe guardado en Demo048\%LOG%
if not defined ECHO_UNATTENDED pause
