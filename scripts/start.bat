@echo off
setlocal enabledelayedexpansion

:: Get project root
for %%I in ("%~dp0..") do set PROJECT_ROOT=%%~fI
set BACKEND_DIR=%PROJECT_ROOT%\backend
set FRONTEND_DIR=%PROJECT_ROOT%\frontend
set ENV_FILE=%PROJECT_ROOT%\.env
set LOG_DIR=%PROJECT_ROOT%\logs
set PID_DIR=%PROJECT_ROOT%\run

echo [INFO] Project root: %PROJECT_ROOT%

:: Create dirs
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
if not exist "%PID_DIR%" mkdir "%PID_DIR%"

:: Generate .env if missing
if not exist "%ENV_FILE%" (
    echo [INFO] Generating .env from .env.example
    copy "%PROJECT_ROOT%\.env.example" "%ENV_FILE%"

    :: Update paths (Windows style)
    set ABS_USER_DATA_DIR=%PROJECT_ROOT:\=/%/storage/playwright_user_data_dy
    set ABS_MILVUS_PATH=%PROJECT_ROOT:\=/%/storage/milvus/milvus.db

    powershell -Command "(Get-Content '%ENV_FILE%') -replace '^playwright_user_data_dir\s*=.*', 'playwright_user_data_dir=%ABS_USER_DATA_DIR%' | Set-Content '%ENV_FILE%'"
    powershell -Command "(Get-Content '%ENV_FILE%') -replace '^milvus_path\s*=.*', 'milvus_path=%ABS_MILVUS_PATH%' | Set-Content '%ENV_FILE%'"
    echo [INFO] Updated paths in .env
)

:: Activate conda (if exists)
where conda >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    call conda activate wenbany
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Conda env 'wenbany' not found
        exit /b 1
    )
)

:: Install deps
cd /d "%BACKEND_DIR%"
pip install -r requirements.txt

cd /d "%FRONTEND_DIR%"
if not exist "node_modules" npm ci --no-fund --no-audit

:: Start services (background)
cd /d "%BACKEND_DIR%"
start /B python run.py > "%LOG_DIR%\backend.log" 2>&1
echo %ERRORLEVEL% > "%PID_DIR%\backend.pid"

start /B celery -A app.celery_app worker --loglevel=INFO --pool=solo > "%LOG_DIR%\celery.log" 2>&1
echo %ERRORLEVEL% > "%PID_DIR%\celery.pid"

cd /d "%FRONTEND_DIR%"
start /B npm run dev > "%LOG_DIR%\frontend.log" 2>&1
echo %ERRORLEVEL% > "%PID_DIR%\frontend.pid"

echo [INFO] Services started!
echo        Backend: http://localhost:8000
echo        Frontend: http://localhost:5173
echo        Logs: %LOG_DIR%
pause