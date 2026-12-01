@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo =====================================================
echo   Magic AI Audio Studio V1.0 - Windows Installer
echo =====================================================
echo.
echo Select Installation Mode:
echo   [1] Recommended (ACE-Step 1.5, Chatterbox, RVC, Demucs, Whisper, Ollama) [Default]
echo   [2] Minimal     (ACE-Step 1.5 Turbo, Faster-Whisper, FFmpeg)
echo   [3] Full        (Recommended + Optional Base/LM/Turbo/6-Stem/Large Whisper)
echo   [4] Custom      (Select specific model IDs)
echo.
set "MODE=Recommended"
set "CUSTOM_ARGS="
set /p CHOICE="Enter choice [1-4] (default 1): "
if "%CHOICE%"=="2" set "MODE=Minimal"
if "%CHOICE%"=="3" set "MODE=Full"
if "%CHOICE%"=="4" (
    set "MODE=Custom"
    set /p MODEL_LIST="Enter space-separated model IDs (from model_registry.json): "
    set "CUSTOM_ARGS=-Models !MODEL_LIST!"
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Mode %MODE% %CUSTOM_ARGS%
if errorlevel 1 (
    echo.
    echo [ERROR] Installation failed. Check logs and run repair.bat if needed.
    pause
    exit /b 1
)
echo.
pause
