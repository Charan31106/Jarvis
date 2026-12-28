@echo off
title Build J.A.R.V.I.S. Standalone Executable
cd /d "%~dp0"

echo Checking PyInstaller...
py -3 -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo Installing PyInstaller...
  py -3 -m pip install --upgrade pyinstaller
)

echo Building dist\Jarvis.exe (excludes personal data\ folder)...
py -3 -m PyInstaller ^
  --onefile ^
  --name Jarvis ^
  --add-data "web;web" ^
  --clean ^
  --noconfirm ^
  server.py

if errorlevel 1 (
  echo Build failed!
  pause
  exit /b 1
)

echo.
echo SUCCESS! Standalone executable created at:
echo   %cd%\dist\Jarvis.exe
echo.
echo Share dist\Jarvis.exe with anyone on Windows — no Python required!
echo Each user adds their own Gemini API key inside Settings.
pause
