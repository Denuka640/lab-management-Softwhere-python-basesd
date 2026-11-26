@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   LabSync - Automated Environment Helper (Windows)
echo ============================================================

set "PY_CMD="
where python >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    for %%P in (
        "%LocalAppData%\Programs\Python\Python314\python.exe"
        "%LocalAppData%\Programs\Python\Python313\python.exe"
        "%LocalAppData%\Programs\Python\Python312\python.exe"
        "%LocalAppData%\Programs\Python\Python311\python.exe"
        "%LocalAppData%\Programs\Python\Python310\python.exe"
        "C:\Python314\python.exe"
        "C:\Python313\python.exe"
        "C:\Python312\python.exe"
        "C:\Python311\python.exe"
        "C:\Python310\python.exe"
    ) do (
        if exist %%P (
            set "PY_CMD=%%~P"
            goto :found_python
        )
    )
)

:found_python
if "%PY_CMD%"=="" (
    echo [WARN] Python 3.10+ was not found on this machine.
    where winget >nul 2>nul
    if %errorlevel% equ 0 (
        echo [INFO] Attempting to install Python 3.12 via winget...
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        if %errorlevel% neq 0 (
            echo [ERROR] Automatic Python installation failed. Please install Python 3.10+ from https://www.python.org/
            pause
            exit /b 1
        )
        set "PY_CMD=%LocalAppData%\Programs\Python\Python312\python.exe"
    ) else (
        echo [ERROR] Python 3.10+ is required. Please install it from https://www.python.org/ and check "Add Python to PATH".
        pause
        exit /b 1
    )
)

echo [INFO] Using Python: %PY_CMD%
"%PY_CMD%" setup_env.py
if %errorlevel% neq 0 (
    echo [ERROR] Environment setup encountered an error.
    pause
    exit /b 1
)

pause
