@echo off
setlocal
cd /d "%~dp0"
set "PATH=%SystemRoot%\System32;%SystemRoot%"
for %%V in (PYTHONHOME PYTHONPATH VIRTUAL_ENV PROJ_LIB PROJ_DATA GDAL_DATA QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORM) do set "%%V="
set "PROJ_NETWORK=OFF"
set "REPORT=%TEMP%\EchoDZPRO-3D-diagnostic-%RANDOM%.txt"
echo EchoDZPRO synthetic 3D framebuffer diagnostic > "%REPORT%"
"..\_internal\EchoDZPRO-CLI.exe" --check-3d >> "%REPORT%" 2>&1
set "RENDER_RESULT=%ERRORLEVEL%"
echo. >> "%REPORT%"
echo EchoDZPRO synthetic surface GeoTIFF diagnostic >> "%REPORT%"
"..\_internal\EchoDZPRO-CLI.exe" --check-3d-export >> "%REPORT%" 2>&1
set "EXPORT_RESULT=%ERRORLEVEL%"
type "%REPORT%"
echo Report saved to "%REPORT%"
if not defined CI pause
if not "%RENDER_RESULT%"=="0" exit /b 1
if not "%EXPORT_RESULT%"=="0" exit /b 1
exit /b 0
