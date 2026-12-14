@echo off
REM Chotuu - Local AI System Launcher
REM Launches all components: Ollama, FastAPI Backend, React Frontend

echo.
echo ╔═══════════════════════════════════════════╗
echo ║   🤖  CHOTUU - Local AI System Launcher 🤖 ║
echo ║   Your private local AI assistant       ║
echo ╚═══════════════════════════════════════════╝
echo.

REM Set working directory
cd /d "F:\local_ai_system"

REM Create data directory for user memory if it doesn't exist
if not exist "F:\local_ai_system\data" mkdir "F:\local_ai_system\data"

REM Store PIDs for cleanup
setlocal enabledelayedexpansion

echo.
echo 📋 Starting Components...
echo.

REM Check if Ollama is running
echo Checking Ollama status...
tasklist /FI "IMAGENAME eq ollama.exe" 2>NUL | find /I /N "ollama.exe">NUL
if "%ERRORLEVEL%"=="0" (
    echo ✅ Ollama is already running
) else (
    echo 🚀 Launching Ollama...
    start "Chotuu - Ollama" /MIN cmd /c "ollama serve"
    echo ⏳ Waiting for Ollama to start... (10 seconds)
    timeout /t 10 /nobreak
)

echo.
echo 🔨 Checking the app build...
if not exist "F:\local_ai_system\.tmp" mkdir "F:\local_ai_system\.tmp"
REM Rebuild the optimised app only when something in frontend\src or public changed since the last build
powershell -NoProfile -Command "$b='F:\local_ai_system\frontend\build\index.html'; if (-not (Test-Path $b)) { exit 1 }; $t=(Get-Item $b).LastWriteTime; $n=Get-ChildItem F:\local_ai_system\frontend\src,F:\local_ai_system\frontend\public -Recurse -File | Where-Object { $_.LastWriteTime -gt $t } | Select-Object -First 1; if ($n) { exit 1 } else { exit 0 }"
if errorlevel 1 (
    echo 🔨 Building the app (about a minute, only after changes^)...
    pushd F:\local_ai_system\frontend
    call npm run build
    popd
) else (
    echo ✅ App build is up to date
)

echo.
echo 🚀 Launching Chotuu (app + backend in one window, restarts itself if it crashes)...
start "Chotuu" /MIN cmd /c "F:\local_ai_system\backend\run_backend.bat"

echo.
echo ╔═══════════════════════════════════════════╗
echo ║          🎉 Chotuu is Ready! 🎉          ║
echo ╚═══════════════════════════════════════════╝
echo.
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias 'Wi-Fi' -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress"`) do set PHONE_IP=%%i
echo 💻 This PC:   http://localhost:3000
echo 📱 Phone:     https://chotuu.local   (phone must be on the same Wi-Fi)
if defined PHONE_IP echo    fallback:  https://%PHONE_IP%   (if .local doesn't open on your phone)
echo 📚 API Docs:  http://localhost:3000/docs
echo.
echo 💡 Tips:
echo    - Chotuu runs in one minimised window called "Chotuu"
echo    - It restarts itself if it ever crashes
echo    - Close that window to stop Chotuu
echo.
echo ✨ You're chatting with your personal AI now! ✨
echo.
echo Press Enter to continue watching logs...
pause
