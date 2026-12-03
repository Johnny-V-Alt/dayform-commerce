@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0outputs\local-oscar-shop\stop.ps1"
if errorlevel 1 echo The command failed. Read the message above.
pause
