@echo off
chcp 65001 >nul
rem Build the Inno Setup installer.
rem Needs Inno Setup 6. If ISCC.exe is elsewhere, set the ISCC env var to its full path.
cd /d "%~dp0"
if not defined ISCC where ISCC.exe >nul 2>&1 && set "ISCC=ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not exist "米家桌面版.exe" (
    echo [build_installer] No 米家桌面版.exe in project root. Run build_exe.bat first.
    if not defined NOPAUSE pause
    exit /b 1
)
if not defined ISCC (
    echo [build_installer] ISCC.exe not found. Install Inno Setup 6 or set the ISCC environment variable.
    if not defined NOPAUSE pause
    exit /b 1
)

"%ISCC%" installer.iss
if errorlevel 1 goto :fail

echo.
echo Done. Setup file is in project root (see OutputBaseFilename in installer.iss)
goto :eof

:fail
echo Build failed. See output above.
if not defined NOPAUSE pause
exit /b 1
