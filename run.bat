@echo off
setlocal
cd /d "%~dp0"
title FOCUS FLOW
set "PY="
for %%P in (py.exe python.exe) do (
  if not defined PY for /f "delims=" %%I in ('where %%P 2^>nul') do set "PY=%%I"
)
if not defined PY (
  echo Python was not found. Install Python 3.9 or newer from https://www.python.org/downloads/ and enable the PATH option.
  pause
  exit /b 1
)
"%PY%" -c "import sys; raise SystemExit(0 if (3,9) <= sys.version_info[:2] < (3,14) else 1)"
if errorlevel 1 (
  echo Unsupported Python version. FOCUS FLOW currently supports Python 3.9 through 3.13.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  echo Creating isolated Python environment...
  "%PY%" -m venv .venv
  if errorlevel 1 goto :error
)
echo Installing or verifying local dependencies...
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto :error
if not exist data mkdir data
if not exist logs mkdir logs
if not exist backups mkdir backups
echo Starting FOCUS FLOW at http://127.0.0.1:8765
start "FOCUS FLOW API" /min .venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --log-level warning
set "URL=http://127.0.0.1:8765"
for /l %%N in (1,1,30) do (
  powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing '%URL%/api/health' -TimeoutSec 1 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
  if not errorlevel 1 goto :ready
  timeout /t 1 /nobreak >nul
)
echo FOCUS FLOW did not become ready. Check whether port 8765 is already in use.
goto :error
:ready
start "" "%URL%"
echo FOCUS FLOW is running. Close its API console process from Task Manager to stop it for now.
exit /b 0
:error
echo Startup failed. Review the message above. No user database was deleted.
pause
exit /b 1
