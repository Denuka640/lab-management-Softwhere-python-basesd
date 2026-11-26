@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Lab & Batch Timetable Management System - Startup
echo ============================================================

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    pause
    exit /b 1
)

echo [1/3] Checking and installing required Python packages...
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies from requirements.txt.
    pause
    exit /b 1
)

echo [2/3] Ensuring MySQL (XAMPP) is reachable on 127.0.0.1:3306...
echo       (If MySQL is not running, please start it in XAMPP Control Panel)

echo [3/3] Starting FastAPI server at http://127.0.0.1:8000 ...
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload

pause
