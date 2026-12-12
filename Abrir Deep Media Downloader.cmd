@echo off
rem Abre Deep Media Downloader desde el codigo fuente con el Python firmado del entorno .venv.
rem Util cuando Windows (Control inteligente de aplicaciones) bloquea el .exe sin firma digital.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo No se encontro el entorno .venv. Ejecuta setup.ps1 primero.
  pause
  exit /b 1
)
set "PYTHONPATH=%~dp0src"
start "" ".venv\Scripts\pythonw.exe" -m deep_media_downloader.main %*
