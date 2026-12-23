@echo off
rem Starts the knight. The first run prepares a private Python environment next to this file.
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto run
echo Preparing the knight. This happens once and needs the internet...
py -3 -m venv .venv || python -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
:run
start "" ".venv\Scripts\pythonw.exe" "run_knight.pyw"
exit /b 0
:failed
echo.
echo Setup failed. Install Python 3.12 or newer from python.org, delete the .venv folder and try again.
pause
exit /b 1
