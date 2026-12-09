@echo off
REM Remove the "Mahr MarCom Gauge" plug-in. Run as Administrator with PolyWorks closed.
setlocal
set "PW_PLUGINS=C:\Program Files\InnovMetric\PolyWorks MS 2026\plugins"
if not "%~1"=="" set "PW_PLUGINS=%~1"
set "REGASM=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe"

net session >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Please run this file as Administrator.
  pause & exit /b 1
)
if exist "%PW_PLUGINS%\MahrGauge.Plugin.tlb" if exist "%REGASM%" "%REGASM%" "%PW_PLUGINS%\MahrGauge.Plugin.dll" /unregister /tlb:"%PW_PLUGINS%\MahrGauge.Plugin.tlb" >nul 2>&1
del /Q "%PW_PLUGINS%\MahrGaugePlugin.dll" "%PW_PLUGINS%\MahrGauge.Plugin.dll" "%PW_PLUGINS%\MahrGauge.Core.dll" "%PW_PLUGINS%\MahrGauge.Plugin.tlb" 2>nul
echo Removed. Settings and log stay in %%APPDATA%%\MahrGaugePlugin
pause
