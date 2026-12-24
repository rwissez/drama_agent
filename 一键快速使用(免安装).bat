@echo off
cd /d "%~dp0"
echo �籾���� Agent����⡢�������������
python\python.exe --version >nul 2>nul
if errorlevel 1 (
  echo [ʧ��] ���� Python �����ã������½�ѹ������������
  if not "%~1"=="--no-pause" pause
  exit /b 1
)
call "������ҳ��(�ⰲװ).bat" %1
