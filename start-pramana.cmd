@echo off
rem Double-click to start Pramana and open it in the browser.
setlocal
title Pramana
cd /d "%~dp0"

set "PYTHON=%USERPROFILE%\.venvs\ps2-backend\Scripts\python.exe"
rem Find the code next to this file, even if the folder has been moved
set "PYTHONPATH=%~dp0service\src"
rem Switch to Gemini by itself when NVIDIA's free service stalls
set "POWERMIND_GENERATION_PROVIDER=nvidia_gemini"
set "POWERMIND_IMAGE_PROVIDER=gemini_nvidia"

if not exist "%PYTHON%" (
  echo Python for Pramana was not found at "%PYTHON%".
  goto failed
)
if not exist "service\.env" (
  echo The file service\.env is missing. It holds your API keys.
  goto failed
)
where npm >nul 2>nul
if errorlevel 1 (
  echo Node.js was not found. Install it from https://nodejs.org
  goto failed
)

if not exist "frontend\node_modules" (
  echo Installing the website's packages. This happens once and takes a few minutes...
  pushd frontend
  call npm ci
  popd
)
if not exist "frontend\.next\BUILD_ID" (
  echo Preparing the website. This happens once...
  pushd frontend
  call npm run build
  popd
)
if not exist "frontend\.next\BUILD_ID" (
  echo The website could not be prepared. See the messages above.
  goto failed
)

echo Starting Pramana...
curl.exe -s -o nul -m 2 http://127.0.0.1:8001/health
if errorlevel 1 start "Pramana backend" /min /d "%~dp0backend" cmd /k ""%PYTHON%" -m uvicorn app.main:app --host 127.0.0.1 --port 8001"
curl.exe -s -o nul -m 2 http://127.0.0.1:3000
if errorlevel 1 start "Pramana website" /min /d "%~dp0frontend" cmd /k "npx --no-install next start -H 127.0.0.1 -p 3000"

call :wait http://127.0.0.1:8001/health
if errorlevel 1 (
  echo The backend did not start. Look in the "Pramana backend" window for the reason.
  goto failed
)
call :wait http://127.0.0.1:3000
if errorlevel 1 (
  echo The website did not start. Look in the "Pramana website" window for the reason.
  goto failed
)

start "" http://localhost:3000
echo.
echo Pramana is ready at http://localhost:3000
echo To stop it, close the two small windows in the taskbar: "Pramana backend" and "next-server".
echo This window closes by itself.
ping -n 9 127.0.0.1 >nul
exit /b 0

:wait
for /l %%i in (1,1,60) do (
  curl.exe -s -o nul -m 2 %1
  if not errorlevel 1 exit /b 0
  ping -n 2 127.0.0.1 >nul
)
exit /b 1

:failed
echo.
pause
exit /b 1
