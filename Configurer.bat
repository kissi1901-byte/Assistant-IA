@echo off
rem Configuration du client (numéro de client, nom, langue).
rem   Avec fenêtre :   Configurer.bat
rem   Sans fenêtre :   Configurer.bat --numero 12345 --nom "Dupont SPRL" --langue nl
cd /d "%~dp0"
if "%~1"=="" (
  ".venv\Scripts\pythonw.exe" -m app.configurer
) else (
  ".venv\Scripts\python.exe" -m app.configurer %*
)
rem Relance l'assistant s'il tournait, pour qu'il prenne le nouveau numéro.
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object CommandLine -like '*app.main*' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Start-Sleep 1; Start-Process -FilePath '%~dp0.venv\Scripts\pythonw.exe' -ArgumentList '-m','app.main' -WorkingDirectory '%~dp0' }"
