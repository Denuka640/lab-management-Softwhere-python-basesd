@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Lab ^& Batch Timetable Management System - Startup
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Virtual environment not found. Running automated setup helper...
    call setup_env.bat
    if %errorlevel% neq 0 exit /b 1
) else (
    ".venv\Scripts\python.exe" setup_env.py
    if %errorlevel% neq 0 (
        echo [ERROR] Environment check failed.
        pause
        exit /b 1
    )
)

for /f "delims=" %%P in ('".venv\Scripts\python.exe" setup_env.py --find-port') do set "APP_PORT=%%P"
if "%APP_PORT%"=="" set "APP_PORT=8000"

if not "%APP_PORT%"=="8000" (
    echo.
    echo [WARN] Port 8000 is already in use by another program on this PC.
    echo [INFO] Automatically switching to free port %APP_PORT%.
)

echo.
echo ============================================================
echo   Application URL : http://127.0.0.1:%APP_PORT%
echo   Login URL       : http://127.0.0.1:%APP_PORT%/login
echo   Default Admin   : admin / Admin@123
echo   (Keep this window open while using the software)
echo ============================================================
echo.

start "" "http://127.0.0.1:%APP_PORT%"
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port %APP_PORT% --reload

pause
