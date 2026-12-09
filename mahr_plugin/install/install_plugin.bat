@echo off
REM ==========================================================================
REM  Install the "Mahr MarCom Gauge" plug-in into PolyWorks MS 2026.
REM  Run as Administrator (right-click > Run as administrator), with PolyWorks closed.
REM
REM  What it does:
REM   1. copies MahrGauge.Plugin.dll + MahrGauge.Core.dll to the PolyWorks plugins folder
REM   2. registers the COM class with the 64-bit .NET Framework RegAsm (/codebase /tlb)
REM
REM  If the CSharpBasic sample in your PolyWorks goodies uses another registration
REM  method (2026 IR5+ supports registration-free COM for .NET plug-ins), follow the
REM  sample instead; see README_TH.md.
REM ==========================================================================
setlocal
set "PW_PLUGINS=C:\Program Files\InnovMetric\PolyWorks MS 2026\plugins"
if not "%~1"=="" set "PW_PLUGINS=%~1"
set "REGASM=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe"
set "SRC=%~dp0"

net session >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Please run this file as Administrator.
  pause & exit /b 1
)
if not exist "%PW_PLUGINS%" (
  echo [ERROR] PolyWorks plugins folder not found: "%PW_PLUGINS%"
  echo         Usage: install_plugin.bat "C:\...\PolyWorks MS 2026\plugins"
  pause & exit /b 1
)
if not exist "%REGASM%" (
  echo [ERROR] 64-bit RegAsm not found: "%REGASM%"  ^(.NET Framework 4.8 is required^)
  pause & exit /b 1
)
if not exist "%SRC%MahrGauge.Plugin.dll" (
  echo [ERROR] MahrGauge.Plugin.dll must be in the same folder as this script.
  pause & exit /b 1
)

copy /Y "%SRC%MahrGauge.Plugin.dll" "%PW_PLUGINS%\" >nul || goto :copyfail
copy /Y "%SRC%MahrGauge.Core.dll"   "%PW_PLUGINS%\" >nul || goto :copyfail

"%REGASM%" "%PW_PLUGINS%\MahrGauge.Plugin.dll" /codebase /tlb:"%PW_PLUGINS%\MahrGauge.Plugin.tlb"
if errorlevel 1 (
  echo [ERROR] RegAsm failed.
  pause & exit /b 1
)

echo.
echo Installed. Start PolyWorks, open Workspace Manager ^> Tools ^> Options ^> Plug-ins,
echo tick "Load at startup" for "Mahr MarCom Gauge", then restart PolyWorks.
echo Log file: %%APPDATA%%\MahrGaugePlugin\plugin.log
pause
exit /b 0

:copyfail
echo [ERROR] Copy failed. Is PolyWorks still running?
pause & exit /b 1
