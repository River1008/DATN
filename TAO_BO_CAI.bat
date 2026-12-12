@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0deployment\Build-Installer.ps1" %*
set "RESULT=%ERRORLEVEL%"
echo.
if "%RESULT%"=="0" (echo Bo cai nam trong thu muc dist.) else (echo Tao bo cai chua thanh cong. Xem loi phia tren.)
pause
exit /b %RESULT%
