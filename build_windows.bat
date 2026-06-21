@echo off
setlocal EnableDelayedExpansion

echo.
echo ===================================================
echo   SysBuddy -- Building SysBuddy.exe for Windows
echo ===================================================
echo.

:: ── Find Python ────────────────────────────────────────────────────────────
set PY=

:: Try 'py' launcher first (most reliable on Windows)
where py >nul 2>&1
if %errorlevel%==0 (
    set PY=py
    goto :found_python
)

:: Try python3
where python3 >nul 2>&1
if %errorlevel%==0 (
    set PY=python3
    goto :found_python
)

:: Try python
where python >nul 2>&1
if %errorlevel%==0 (
    :: Make sure it's not the Windows Store stub (returns error code 9009)
    python --version >nul 2>&1
    if %errorlevel%==0 (
        set PY=python
        goto :found_python
    )
)

:: Common manual install locations
for %%P in (
    "C:\Python313\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
    "C:\Python310\python.exe"
    "C:\Python39\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python39\python.exe"
) do (
    if exist %%P (
        set PY=%%P
        goto :found_python
    )
)

echo ERROR: Python not found on this machine.
echo.
echo Please install Python from:  https://www.python.org/downloads/
echo IMPORTANT: During install, check the box that says "Add Python to PATH"
echo.
echo After installing, close this window and run build_windows.bat again.
echo.
pause
exit /b 1

:found_python
echo [OK] Found Python: %PY%
%PY% --version
echo.

:: ── Upgrade pip ────────────────────────────────────────────────────────────
echo Upgrading pip...
%PY% -m pip install --upgrade pip -q
if %errorlevel% neq 0 (
    echo WARNING: pip upgrade failed, continuing anyway...
)

:: ── Install dependencies ────────────────────────────────────────────────────
echo Installing dependencies...
%PY% -m pip install psutil customtkinter thefuzz python-Levenshtein pyinstaller -q
if %errorlevel% neq 0 (
    echo.
    echo ERROR: Could not install dependencies.
    echo Try running this command manually in Command Prompt:
    echo   %PY% -m pip install psutil customtkinter thefuzz python-Levenshtein pyinstaller
    pause
    exit /b 1
)
echo [OK] Dependencies installed.
echo.

:: ── Build .exe ─────────────────────────────────────────────────────────────
echo Building SysBuddy.exe — this takes 1-3 minutes, please wait...
echo.

%PY% -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name "SysBuddy" ^
    --hidden-import psutil ^
    --hidden-import customtkinter ^
    --hidden-import thefuzz ^
    --hidden-import thefuzz.fuzz ^
    --hidden-import Levenshtein ^
    --collect-all customtkinter ^
    sysbuddy_gui.py

if %errorlevel% neq 0 (
    echo.
    echo ERROR: PyInstaller build failed. See errors above.
    pause
    exit /b 1
)

echo.
echo ===================================================
echo   SUCCESS!
echo.
echo   Your file is at:  dist\SysBuddy.exe
echo.
echo   Send that ONE file to anyone on Windows.
echo   They just double-click it -- no Python needed!
echo ===================================================
echo.
pause
