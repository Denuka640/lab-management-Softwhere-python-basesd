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

echo.
echo [START] Launching FastAPI server at http://127.0.0.1:8000 ...
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload

pause
