@echo off
cd /d "%~dp0"
set "FULL_SUITE=1"
py -3.12 Window.py run120
pause
