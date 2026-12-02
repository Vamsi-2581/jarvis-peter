@echo off
REM ===========================================================================
REM JARVIS :: Vision Guardian bootstrap  (run on login / startup)
REM Starts Ollama (if needed) + the self-healing Vision Guardian daemon.
REM Local-first, keyless vision -> cloud key revoke can never kill it.
REM ===========================================================================
SETLOCAL
SET PYTHON=%LOCALAPPDATA%\hermes\hermes-agent\venv\Scripts\python.exe
SET GUARD=%~dp0vision_guardian.py

echo [%time%] JARVIS vision bootstrap: ensuring Ollama...
where ollama >nul 2>nul
if errorlevel 1 (
  echo ollama not on PATH - aborting
  exit /b 1
)

REM Start ollama server if not already up
powershell -command "try { (Invoke-WebRequest http://localhost:11434/api/tags -UseBasicParsing -TimeoutSec 3).StatusCode } catch { exit 1 }" >nul 2>nul
if errorlevel 1 (
  echo starting ollama serve...
  start "" /min ollama serve
  timeout /t 4 >nul
) else (
  echo ollama already up
)

echo [%time%] launching Vision Guardian daemon...
start "" /min "%PYTHON%" "%GUARD%"
echo done.
ENDLOCAL
