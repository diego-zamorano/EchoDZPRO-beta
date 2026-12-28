@echo off
setlocal
cd /d "%~dp0"
set "PATH=%SystemRoot%\System32;%SystemRoot%"
for %%V in (PYTHONHOME PYTHONPATH VIRTUAL_ENV PROJ_LIB PROJ_DATA GDAL_DATA QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORM) do set "%%V="
set "PROJ_NETWORK=OFF"
set "REPORT=%TEMP%\EchoDZPRO-beta-%RANDOM%.log"
echo EchoDZPRO Windows runtime verification > "%REPORT%"
ver >> "%REPORT%"
for %%A in (--version --check --smoke-gui) do (
    ".\EchoDZPRO-CLI.exe" %%A >> "%REPORT%" 2>&1
    if errorlevel 1 goto fail
)
findstr /C:"Band-pass, UTM 18S and GeoTIFF OK" "%REPORT%" >nul || goto fail
findstr /C:"Filter preset and bathymetry OK" "%REPORT%" >nul || goto fail
findstr /C:"RSD comparison window OK" "%REPORT%" >nul || goto fail
findstr /C:"Interactive filter examples OK" "%REPORT%" >nul || goto fail
findstr /C:"GPR NPZ readback OK" "%REPORT%" >nul || goto fail
findstr /C:"Radar picking in ns OK" "%REPORT%" >nul || goto fail
findstr /C:"GPR MHz passband and Dewow OK" "%REPORT%" >nul || goto fail
findstr /C:"GUI smoke OK" "%REPORT%" >nul || goto fail
echo PASS >> "%REPORT%"
type "%REPORT%"
echo Report saved to "%REPORT%"
if not defined CI pause
exit /b 0
:fail
echo FAIL >> "%REPORT%"
type "%REPORT%"
echo Report saved to "%REPORT%"
if not defined CI pause
exit /b 1
