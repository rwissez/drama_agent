@echo off
setlocal EnableExtensions
title Storyboard Agent
cd /d "%~dp0"

set "PYTHON_EXE=..\python\python.exe"
if not exist "%PYTHON_EXE%" (
  echo [ERROR] Bundled Python was not found: %PYTHON_EXE%
  echo Keep this project folder inside the complete delivery package.
  if /I not "%~1"=="--no-pause" pause
  exit /b 1
)

echo Checking the runtime and port 5000...
"%PYTHON_EXE%" preflight.py --quick
set "CHECK_CODE=%ERRORLEVEL%"

if "%CHECK_CODE%"=="10" (
  echo The app is already running. Opening the workbench...
  start "" "http://127.0.0.1:5000"
  exit /b 0
)

if not "%CHECK_CODE%"=="0" (
  echo.
  echo Startup checks failed. See the environment report in the package root.
  if /I not "%~1"=="--no-pause" pause
  exit /b %CHECK_CODE%
)

if /I "%~1"=="--check-only" (
  echo One-click launcher check passed.
  exit /b 0
)

echo.
echo Workbench: http://127.0.0.1:5000
echo Close this window to stop the local service.
echo Starting the app and opening the browser...
"%PYTHON_EXE%" app.py

if /I not "%~1"=="--no-pause" pause
exit /b %ERRORLEVEL%
