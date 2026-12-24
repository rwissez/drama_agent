@echo off
cd /d "%~dp0"
echo Command-line mode (bundled Python, no installation needed)
echo Tip 1: double-click to enter interactive mode (paste script when asked)
echo Tip 2: drag a .txt script file onto this bat to analyze it directly
python\python.exe project\main.py %*
pause
