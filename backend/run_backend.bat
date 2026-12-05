@echo off
REM Chotuu's server (app + backend on http://localhost:3000). If it ever crashes it restarts by itself.
REM Close this window to stop Chotuu.
title Chotuu
set TMP=F:\local_ai_system\.tmp
set TEMP=F:\local_ai_system\.tmp
set PYTHONUTF8=1
cd /d F:\local_ai_system\backend
:loop
F:\local_ai_system\backend_env\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 3000 --timeout-graceful-shutdown 10
echo.
echo Chotuu stopped (exit code %ERRORLEVEL%). Restarting in 3 seconds... close this window to stop for good.
timeout /t 3 /nobreak >nul
goto loop
