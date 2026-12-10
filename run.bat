@echo off
rem Start PWT Scan Processing from source. The window stays open when something fails.
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
  echo [setup] creating .venv ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] Cannot create .venv. Install Python 3.10+ 64-bit with "Add to PATH" ticked.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo [ERROR] Installing PySide6/comtypes failed - see the messages above.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pwt_scan %*
if errorlevel 1 (
  echo.
  echo [ERROR] The program stopped with an error - see above, or crash.log in %%APPDATA%%\PWTScanProcessing
  pause
  exit /b 1
)
