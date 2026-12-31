@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".env" (
  if exist ".env.example" copy /Y ".env.example" ".env" >nul
)
set HOST=%MISO_HOST%
if "%HOST%"=="" set HOST=127.0.0.1
set PORT=%MISO_PORT%
if "%PORT%"=="" set PORT=8788
echo Starting Miso on http://%HOST%:%PORT% ...
start "" "http://%HOST%:%PORT%/"
python server.py --host %HOST% --port %PORT%
pause
