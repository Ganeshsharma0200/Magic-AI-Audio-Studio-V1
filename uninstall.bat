@echo off
setlocal
cd /d "%~dp0"
echo =====================================================
echo   Magic AI Audio Studio V1.0 - Safe Uninstall
echo =====================================================
echo This removes isolated environments and download caches.
echo Your voice_library, projects, datasets, and outputs will be PRESERVED unless you delete them manually.
echo.
set /p CONFIRM="Proceed with removing environments, repositories, and model_cache? [y/N]: "
if /i not "%CONFIRM%"=="y" (
    echo Cancelled.
    exit /b 0
)

if exist "environments" rmdir /s /q "environments"
if exist "model_cache" rmdir /s /q "model_cache"
if exist "repositories" rmdir /s /q "repositories"
if exist "frontend\node_modules" rmdir /s /q "frontend\node_modules"

set /p DEL_MODELS="Also delete downloaded AI model weights in models\? [y/N]: "
if /i "%DEL_MODELS%"=="y" (
    if exist "models" rmdir /s /q "models"
)

echo [OK] Cleanup complete. User data (voice_library, projects, outputs) was preserved.
pause
