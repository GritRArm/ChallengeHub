@echo off
rem Challenge Hub installer for Windows 10/11 (uses WSL2). Double-click it. It asks for administrator rights.
rem Options (advanced): install.bat -Port 8091   -Yes (no questions)   -Uninstall
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Asking for administrator rights ...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%*' -Verb RunAs -WorkingDirectory '%~dp0'"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set RC=%errorlevel%
echo.
if %RC% neq 0 echo The installer stopped. Read the lines above. The log is C:\ChallengeHub\install.log
pause
exit /b %RC%
