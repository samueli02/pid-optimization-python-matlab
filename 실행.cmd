@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not "%~1"=="" goto setup
if exist "PID_Lab.exe" (
  start "" "%~dp0PID_Lab.exe"
  exit /b 0
)

:setup
if exist ".venv\Scripts\python.exe" goto install

py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 goto create_py
python -c "import sys; sys.exit(0 if (3,12) <= sys.version_info[:2] < (3,14) else 1)" >nul 2>&1
if not errorlevel 1 goto create_python
echo Python 3.12를 설치한 후 다시 실행하세요.
echo 설치 화면에서 Add Python to PATH를 선택하세요.
echo https://www.python.org/downloads/
goto fail

:create_py
py -3.12 -m venv ".venv"
if errorlevel 1 goto fail
goto install

:create_python
python -m venv ".venv"
if errorlevel 1 goto fail

:install
echo 필요한 Python 패키지를 확인합니다. 첫 설치에는 인터넷 연결이 필요합니다.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "requirements.txt"
if errorlevel 1 goto fail
if not "%~1"=="" goto cli
echo PID Lab 프로그램 창을 엽니다.
".venv\Scripts\python.exe" "src\pid_gui.py"
if errorlevel 1 goto fail
exit /b 0

:cli
echo PID 계산을 시작합니다.
".venv\Scripts\python.exe" "src\run_pid.py" %*
if errorlevel 1 goto fail
echo results 폴더에서 PNG 그래프와 CSV 결과를 확인하세요.
pause
exit /b 0

:fail
echo 실행을 완료하지 못했습니다. 위 오류 내용과 README.md를 확인하세요.
pause
exit /b 1
