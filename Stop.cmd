@echo off
cd /d "%~dp0"
docker compose -p paydesk --profile monitor stop
pause
