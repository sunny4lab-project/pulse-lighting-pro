@echo off
rem Builds and tests Pulse Lighting Pro on this Windows PC. Nothing is uploaded; no light data is sent.
cd /d "%~dp0.."
echo.
echo  UNPLUG any USB DMX interface before you continue.
pause
where py >nul 2>nul || (echo Install Python 3.12 from python.org first, then run this again. & pause & exit /b 1)
powershell -ExecutionPolicy Bypass -File packaging\build_local_windows.ps1
if errorlevel 1 (echo BUILD FAILED. Send a photo of this window to Claude. & pause & exit /b 1)
powershell -ExecutionPolicy Bypass -File packaging\test_local_windows.ps1
echo.
echo  Finished. Send the whole "installers" folder to Claude.
pause
