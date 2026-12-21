@echo off
rem Starts RF Studio without a console window
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0rf_studio.py"
) else (
  python "%~dp0rf_studio.py"
  if errorlevel 1 pause
)
