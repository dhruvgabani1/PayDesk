@echo off
cd /d "%~dp0"
set "FULL_SUITE=1"
set "AUTO_TEST=1"
py -3.12 connect.py
pause
