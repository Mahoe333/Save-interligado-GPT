@echo off
setlocal
cd /d "%~dp0"
title SaveBridge 0.2 - Scanner de saves
echo ==========================================
echo          SAVEBRIDGE 0.2
echo       Scanner de saves (read-only)
echo ==========================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 savebridge\scanner.py %*
) else (
    python savebridge\scanner.py %*
)

echo.
echo ------------------------------------------
echo Analise terminada. Pressiona uma tecla.
pause >nul
