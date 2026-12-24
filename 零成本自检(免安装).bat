@echo off
cd /d "%~dp0"
echo Running zero-cost self check (NO API calls, NO money)...
echo If every line ends with [OK] and you see the final PASS line, the environment works.
python\python.exe project\test_web_render.py
pause
