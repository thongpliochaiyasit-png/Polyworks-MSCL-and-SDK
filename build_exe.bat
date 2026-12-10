@echo off
rem Build a single-folder Windows program in dist\PWTScanProcessing
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\pyinstaller --noconfirm --windowed --name PWTScanProcessing ^
  --add-data "msl;msl" --add-data "pwt_scan\ui\assets;pwt_scan\ui\assets" launch.py
echo.
echo Done: dist\PWTScanProcessing\PWTScanProcessing.exe
echo Copy the msl folder next to the exe or set "โฟลเดอร์ไฟล์ MSL" in Settings.
