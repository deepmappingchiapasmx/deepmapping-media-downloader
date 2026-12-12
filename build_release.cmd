@echo off
rem Compila Deep Media Downloader (pruebas, EXE portable, ZIP e instalador) y guarda el registro en build.log
cd /d "%~dp0"
echo Compilando... el progreso se guarda en build.log (tarda varios minutos)
powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1 > build.log 2>&1
set BUILD_RC=%ERRORLEVEL%
(echo BUILD_EXIT=%BUILD_RC%)>> build.log
type build.log
echo.
echo Codigo de salida: %BUILD_RC%
pause
