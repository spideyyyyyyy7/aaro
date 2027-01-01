@echo off
setlocal
cd /d "%~dp0"

echo [Aaro] Starting Aaro v3.0...

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not in PATH.
    pause
    exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    pause
    exit /b 1
)

if exist "node_modules\electron" goto :launch

echo [Aaro] First-time setup: installing Electron, about 100 MB...
call npm.cmd install
if errorlevel 1 (
    echo [ERROR] npm install failed. Check your internet connection and retry.
    pause
    exit /b 1
)

:launch
echo [Aaro] Launching desktop bar... Press Ctrl+Shift+Space to focus.
call npm.cmd start
if errorlevel 1 (
    echo [ERROR] Aaro exited with an error.
    pause
    exit /b 1
)
pause
