@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deployment\ir_bridge\ir_bridge.ps1" %*
pause
