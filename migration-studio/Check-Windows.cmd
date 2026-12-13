@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  echo Extract the complete Windows ZIP before running this check.
  exit /b 1
)
"runtime\python.exe" windows_check.py
if errorlevel 1 (
  echo Verification failed. Read the output above.
  pause
  exit /b 1
)
echo Windows package is ready. Start with Start.cmd.
pause
