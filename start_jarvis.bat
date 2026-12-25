@echo off
title J.A.R.V.I.S. Server
cd /d "%~dp0"

echo Starting J.A.R.V.I.S. local server...
start "" /min cmd /c "py -3 server.py 8765"

timeout /t 2 /nobreak >nul

set "URL=http://127.0.0.1:8765"

if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (
  start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" --app=%URL% --window-size=1280,820
) else if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
  start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --app=%URL% --window-size=1280,820
) else (
  start "" %URL%
)

exit /b 0
