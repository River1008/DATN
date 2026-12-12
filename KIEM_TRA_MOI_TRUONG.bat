@echo off
call "%~dp0CAI_DAT_VA_CHAY.bat" -CheckOnly %*
exit /b %ERRORLEVEL%
