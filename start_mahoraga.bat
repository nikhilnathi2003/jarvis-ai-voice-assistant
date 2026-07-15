@echo off
title MAHORAGA
cd /d "%~dp0"

REM Start the brain (server) in a minimized window
start "MAHORAGA Server" /min python server.py

REM Wait until the server is actually listening before opening the window
set /a tries=0
:waitloop
timeout /t 1 /nobreak >nul
powershell -NoProfile -Command "try{(New-Object Net.Sockets.TcpClient).Connect('localhost',8000);exit 0}catch{exit 1}"
if not errorlevel 1 goto ready
set /a tries+=1
if %tries% lss 40 goto waitloop
:ready

REM Open MAHORAGA as its own app window (no tabs, no address bar)
set "CHROME="
for %%P in (
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%LocalAppData%\Google\Chrome\Application\chrome.exe"
) do if exist %%P set "CHROME=%%~P"

if defined CHROME (
  start "" "%CHROME%" --app=http://localhost:8000 --window-size=480,700
) else (
  start "" "http://localhost:8000"
)
exit
