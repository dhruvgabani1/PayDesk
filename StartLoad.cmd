@echo off
cd /d "%~dp0"
set "FULL_SUITE=0"
py -3.12 Window.py loadtest
pause
