@echo off
setlocal
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
echo �������б�����ɱ��Լ죨�������ģ�� API������
chcp 65001 >nul
python\python.exe project\preflight.py --full
set "CHECK_CODE=%ERRORLEVEL%"
chcp 936 >nul
if not "%~1"=="--no-pause" pause
exit /b %CHECK_CODE%
