@echo off
cd /d "%~dp0"
echo Regenerating the offline demo sample (requires a valid API key in project\.env)
echo This calls the API 3 times (about 0.02 CNY).
python\python.exe project\make_demo_sample.py
pause
