@echo off
cd /d "%~dp0"
for /f %%a in ('py -3.12 -c "import secrets; print(secrets.token_urlsafe(20))"') do set "GRAFANA_PASSWORD=%%a"
if not defined GRAFANA_PASSWORD exit /b 1
docker compose -p paydesk --profile monitor up -d --build --force-recreate observer prometheus grafana
if errorlevel 1 goto end
echo Local Grafana at http://127.0.0.1:3030
echo Private admin password %GRAFANA_PASSWORD%
:end
pause
