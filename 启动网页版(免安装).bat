@echo off
setlocal
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo [ʧ��] ���� Python ȱʧ�������½�ѹ������������
  if not "%~1"=="--no-pause" pause
  exit /b 1
)
echo ����ִ�п���������顭��
chcp 65001 >nul
python\python.exe project\preflight.py --quick
set "CHECK_CODE=%ERRORLEVEL%"
chcp 936 >nul
if "%CHECK_CODE%"=="10" (
  echo ��Ŀ�Ѿ����У����ڴ򿪹���̨����
  start "" "http://127.0.0.1:5000"
  exit /b 0
)
if not "%CHECK_CODE%"=="0" (
  echo.
  echo ������ֹͣ����˫������װ�뻷�����^(�ⰲװ^).bat���鿴�������⡣
  if not "%~1"=="--no-pause" pause
  exit /b %CHECK_CODE%
)
echo.
echo ����̨��ַ��http://127.0.0.1:5000
echo ��Ŀ����Ŀ¼��%CD%\project\projects
echo ģ�ͺ� API ������ҳ��ģ�����á���������á�
echo �رմ˴��ڼ���ֹͣ���ط���
chcp 65001 >nul
python\python.exe project\app.py
if not "%~1"=="--no-pause" pause
