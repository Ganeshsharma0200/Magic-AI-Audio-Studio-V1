@echo off
setlocal
cd /d "%~dp0"
echo =====================================================
echo   Magic AI Audio Studio V1.0 - Repair & Verify
echo =====================================================
python "%~dp0hardware_check.py"
python "%~dp0environment_check.py"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Mode Recommended -NonInteractive
echo [OK] Repair check finished.
pause
