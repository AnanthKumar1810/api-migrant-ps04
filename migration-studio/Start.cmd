@echo off
setlocal
cd /d "%~dp0"
echo Migration Studio 1.3 - keep this window open while using the app.
echo Close the server with Ctrl+C. Your local history is saved in .state.
if exist "runtime\python.exe" (
  "runtime\python.exe" server.py --open --port 0
) else (
  py -3 server.py --open --port 0
)
if errorlevel 1 (
  echo.
  echo Startup failed. Review the error above and the README startup instructions.
  echo Otherwise install Python 3.12 or newer and run: python server.py --open --port 0
  pause
)
