@echo off
setlocal
cd /d "%~dp0"
set "PATH=%SystemRoot%\System32;%SystemRoot%"
for %%V in (PYTHONHOME PYTHONPATH VIRTUAL_ENV PROJ_LIB PROJ_DATA GDAL_DATA QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORM) do set "%%V="
set "PROJ_NETWORK=OFF"
set "REPORT=%TEMP%\EchoDZPRO-3D-diagnostic-%RANDOM%.txt"
echo EchoDZPRO synthetic 3D framebuffer diagnostic > "%REPORT%"
"..\_internal\EchoDZPRO-CLI.exe" --check-3d >> "%REPORT%" 2>&1
set "RESULT=%ERRORLEVEL%"
type "%REPORT%"
echo Report saved to "%REPORT%"
if not defined CI pause
exit /b %RESULT%
