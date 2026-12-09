@echo off
REM ==========================================================================
REM  Install the "Mahr MarCom Gauge" plug-in into PolyWorks MS 2026 (IR5 or later).
REM  Run as Administrator, with PolyWorks closed.
REM
REM  The DLL is a registration-free COM plug-in (type library + COM manifest
REM  embedded, same as the PolyWorks CSharpCommands sample), so installing is
REM  only a copy to the plugins folder. No RegAsm / RegisterIMCOMServers.
REM ==========================================================================
setlocal
set "PW_PLUGINS=C:\Program Files\InnovMetric\PolyWorks MS 2026\plugins"
if not "%~1"=="" set "PW_PLUGINS=%~1"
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
if not exist "%SRC%MahrGaugePlugin.dll" (
  echo [ERROR] MahrGaugePlugin.dll must be in the same folder as this script.
  pause & exit /b 1
)

REM Clean up files of version 0.1.0 (RegAsm-registered, separate Core DLL)
set "REGASM=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe"
if exist "%PW_PLUGINS%\MahrGauge.Plugin.tlb" if exist "%REGASM%" "%REGASM%" "%PW_PLUGINS%\MahrGauge.Plugin.dll" /unregister /tlb:"%PW_PLUGINS%\MahrGauge.Plugin.tlb" >nul 2>&1
del /Q "%PW_PLUGINS%\MahrGauge.Plugin.tlb" "%PW_PLUGINS%\MahrGauge.Core.dll" "%PW_PLUGINS%\MahrGauge.Plugin.dll" 2>nul

copy /Y "%SRC%MahrGaugePlugin.dll" "%PW_PLUGINS%\" >nul
if errorlevel 1 (
  echo [ERROR] Copy failed. Is PolyWorks still running?
  pause & exit /b 1
)

echo.
echo Installed to "%PW_PLUGINS%".
echo Start the Workspace Manager, Tools ^> Options ^> Plug-ins, select "Mahr MarCom Gauge",
echo tick "Load at startup", click OK, then open PolyWorks^|Inspector.
echo Log file: %%APPDATA%%\MahrGaugePlugin\plugin.log
pause
