@echo off
setlocal
title NEURON Desktop JARVIS
cd /d "%~dp0"

set "PY=%~dp0..\.venv\Scripts\python.exe"
set "PYW=%~dp0..\.venv\Scripts\pythonw.exe"
if not exist "%PY%" (
  echo [NEURON] Python venv not found. Creating .venv-jarvis...
  py -3 -m venv "%~dp0.venv-jarvis"
  if errorlevel 1 (
    echo [NEURON] Failed to create Python venv.
    pause
    exit /b 1
  )
  set "PY=%~dp0.venv-jarvis\Scripts\python.exe"
  set "PYW=%~dp0.venv-jarvis\Scripts\pythonw.exe"
)

"%PY%" -c "import sounddevice, numpy, speech_recognition, edge_tts, httpx" >nul 2>&1
if errorlevel 1 (
  echo [NEURON] Installing free voice dependencies - one time setup...
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo [NEURON] Dependency install failed. See error above.
    pause
    exit /b 1
  )
)

if not exist "%APPDATA%\NEURON-Jarvis\session.json" (
  echo.
  echo [NEURON] First-time login required - Email OTP or Username/Password...
  "%PY%" neuron_jarvis.py --login
  if errorlevel 1 (
    echo.
    echo [NEURON] Login did not complete.
    pause
    exit /b 1
  )
)

echo.
echo [NEURON] Restarting hands-free Hey NEURON overlay on your active mic...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*neuron_jarvis.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
timeout /t 1 /nobreak >nul
start "" "%PYW%" "%~dp0neuron_jarvis.py"
echo Done! Say "Hey NEURON" or "Hey JARVIS" anytime!
timeout /t 3 >nul
