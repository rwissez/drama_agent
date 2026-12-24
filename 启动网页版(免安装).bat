@echo off
cd /d "%~dp0"
echo Starting Web UI (bundled Python, no installation needed)...
echo Browser will open http://127.0.0.1:5000 automatically.
echo First time? Read the file named "shou-ci-shi-yong-bi-du.txt" (fill in your API key first).
python\python.exe project\app.py
pause
