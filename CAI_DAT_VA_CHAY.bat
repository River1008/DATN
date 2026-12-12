@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0deployment\Setup.ps1" %*
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Cai dat/chay chua hoan tat. Xem thong bao phia tren va file HUONG_DAN.txt.
pause
exit /b %RESULT%
