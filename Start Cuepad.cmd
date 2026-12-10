@echo off
setlocal
cd /d "%~dp0"
where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe -3 "%~dp0Cuepad.pyw"
    exit /b
)
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe "%~dp0Cuepad.pyw"
    exit /b
)
echo Cuepad requires Python 3.10 or newer with tkinter.
echo Install Python for Windows from https://www.python.org/downloads/windows/
pause
