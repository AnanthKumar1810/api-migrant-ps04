@echo off
setlocal
cd /d "%~dp0"
echo Migration Studio - keep this window open while using the app.
echo Close the server with Ctrl+C. Your local history is saved in .state.
if exist "runtime\python.exe" (
  "runtime\python.exe" server.py --open
) else (
  py -3 server.py --open
)
if errorlevel 1 (
  echo.
  echo Startup failed. If port 8765 is already in use, the app may already be running.
  echo Otherwise install Python 3.12 or newer and run: python server.py --open
  pause
)
