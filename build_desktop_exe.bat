@echo off
setlocal
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not in PATH.
    pause
    exit /b 1
)

if exist "node_modules\electron-builder" goto :build

echo [INFO] Installing Electron and electron-builder...
call npm.cmd install
if errorlevel 1 (
    echo [ERROR] npm install failed.
    pause
    exit /b 1
)

:build
echo [INFO] Building Windows installer into dist-electron folder...
call npm.cmd run dist
if errorlevel 1 (
    echo [ERROR] Build failed.
    pause
    exit /b 1
)

echo.
echo [DONE] Installer ready inside dist-electron\
pause
