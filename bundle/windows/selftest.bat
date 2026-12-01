@echo off
rem Challenge Hub selftest for Windows. Double-click. It asks for administrator rights (needed to read Windows features).
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Asking for administrator rights ...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs -WorkingDirectory '%~dp0'"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0selftest.ps1"
set RC=%errorlevel%
echo.
echo The report was also saved as C:\ChallengeHub\selftest-report.txt
pause
exit /b %RC%
