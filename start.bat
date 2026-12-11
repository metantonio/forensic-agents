@echo off
setlocal EnableExtensions

cd /d "%~dp0"

set "VENV_DIR=.venv"
if not defined HOST set "HOST=127.0.0.1"
if not defined PORT set "PORT=8000"

if exist "%VENV_DIR%\Scripts\python.exe" goto :check_deps

echo [Forensis] Creating virtual environment in "%VENV_DIR%"...
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -m venv "%VENV_DIR%"
) else (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [Error] Python not found in PATH. Please install Python 3 and try again.
        pause
        exit /b 1
    )
    python -m venv "%VENV_DIR%"
)

if errorlevel 1 (
    echo [Error] Could not create the virtual environment.
    pause
    exit /b 1
)

:check_deps
call "%VENV_DIR%\Scripts\activate.bat"
if errorlevel 1 (
    echo [Error] Could not activate the virtual environment.
    pause
    exit /b 1
)

python -c "import uvicorn, fastapi, multipart" >nul 2>&1
if errorlevel 1 (
    echo [Forensis] Installing libraries from requirements.txt...
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [Error] Libraries installation failed.
        pause
        exit /b 1
    )
)

set "PYTHONPATH=%~dp0src"

echo [Forensis] Starting server at http://%HOST%:%PORT% ...
echo [Forensis] Press Ctrl+C to stop it.
python -m uvicorn --app-dir src forensis.web.app:app --host %HOST% --port %PORT% %*

if errorlevel 1 (
    echo.
    echo [Error] The server ended with error code %errorlevel%.
    pause
    exit /b %errorlevel%
)

endlocal
