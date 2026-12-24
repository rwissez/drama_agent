@echo off
setlocal
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo [ʧ��] ���� Python ȱʧ�������½�ѹ������������
  if not "%~1"=="--no-pause" pause
  exit /b 1
)
echo ���ڼ�����л�������Ŀ�ļ�����ִ����ɱ����ԡ���
chcp 65001 >nul
python\python.exe project\preflight.py --full
set "CHECK_CODE=%ERRORLEVEL%"
chcp 936 >nul
echo.
echo �����д�롰������ⱨ��.txt����
if not "%~1"=="--no-pause" pause
exit /b %CHECK_CODE%
