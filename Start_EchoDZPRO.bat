@echo off
setlocal
cd /d "%~dp0"
py -3.13 Bootstrap_EchoDZPRO.py %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo Startup failed. Check Python 3.13.5 x64 with Tcl/Tk and Startup_Log.txt.
    pause
)
exit /b %RESULT%
