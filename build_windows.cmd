@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 먼저 터미널에서 실행.cmd --help로 Python 실행 환경을 준비하세요.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check pyinstaller==6.22.3
if errorlevel 1 exit /b 1
set MPLBACKEND=TkAgg
for /f "delims=" %%P in ('.venv\Scripts\python.exe -c "import sys; print(sys.base_prefix)"') do set "PID_PYTHON_BASE=%%P"
if exist "%PID_PYTHON_BASE%\Library\bin" set "PATH=%PID_PYTHON_BASE%\Library\bin;%PATH%"
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm --onefile --windowed --name PID_Lab --distpath . --workpath build --specpath build --hidden-import matplotlib.backends.backend_tkagg src\pid_gui.py
if errorlevel 1 exit /b 1
echo PID_Lab.exe를 생성했습니다.
pause
