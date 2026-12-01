@echo off
setlocal
cd /d "%~dp0"
echo =====================================================
echo   Magic AI Audio Studio V1.0 - Update
echo =====================================================
echo Updating dependencies and frontend build while preserving voice library, projects, and models...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Mode Recommended -SkipModels -NonInteractive
if errorlevel 1 (
    echo [ERROR] Update failed.
    pause
    exit /b 1
)
echo [OK] Update complete.
pause
