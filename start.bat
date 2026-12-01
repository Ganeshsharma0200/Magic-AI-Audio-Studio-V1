@echo off
setlocal
cd /d "%~dp0"

set "STUDIO_ROOT=%~dp0"
if "%STUDIO_ROOT:~-1%"=="\" set "STUDIO_ROOT=%STUDIO_ROOT:~0,-1%"

set "HF_HOME=%STUDIO_ROOT%\model_cache\huggingface"
set "HUGGINGFACE_HUB_CACHE=%STUDIO_ROOT%\model_cache\huggingface\hub"
set "TORCH_HOME=%STUDIO_ROOT%\model_cache\torch"
set "UV_CACHE_DIR=%STUDIO_ROOT%\model_cache\uv_cache"
set "OLLAMA_VULKAN=0"

set "BACKEND_PY=%STUDIO_ROOT%\environments\backend\Scripts\python.exe"
if not exist "%BACKEND_PY%" (
    echo [ERROR] Backend environment not found. Please run install.bat first.
    pause
    exit /b 1
)

echo =====================================================
echo   Starting Magic AI Audio Studio V1.0
echo =====================================================

:: Start Ollama in background if installed and not already listening
where ollama >nul 2>nul
if %errorlevel%==0 (
    netstat -ano | findstr ":11434" >nul 2>nul
    if errorlevel 1 (
        echo [INFO] Starting Ollama local LLM service...
        start "Ollama Service" /min ollama serve
    )
) else if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
    netstat -ano | findstr ":11434" >nul 2>nul
    if errorlevel 1 (
        echo [INFO] Starting Ollama local LLM service...
        start "Ollama Service" /min "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve
    )
)

echo [INFO] Launching FastAPI Backend on http://127.0.0.1:8765 ...
start "Magic AI Audio Studio Backend" cmd /k "cd /d "%STUDIO_ROOT%" && "%BACKEND_PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8765"

timeout /t 3 /nobreak >nul

if exist "%STUDIO_ROOT%\frontend\dist\index.html" (
    echo [INFO] Opening Studio UI at http://127.0.0.1:8765 ...
    start "" "http://127.0.0.1:8765"
) else if exist "%STUDIO_ROOT%\frontend\package.json" (
    echo [INFO] Starting Vite Frontend Dev Server on http://127.0.0.1:5173 ...
    start "Magic AI Audio Studio Frontend" cmd /k "cd /d "%STUDIO_ROOT%\frontend" && npm run dev -- --host 127.0.0.1 --port 5173"
    timeout /t 3 /nobreak >nul
    start "" "http://127.0.0.1:5173"
)

echo [OK] Magic AI Audio Studio launched.
