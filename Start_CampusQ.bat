@echo off
setlocal
cd /d "%~dp0"
title CampusQ - local demo
if exist ".venv\Scripts\python.exe" goto deps
echo Creating the CampusQ environment...
py -3.12 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto deps
py -3.11 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto deps
python -m venv .venv
if errorlevel 1 goto fail
:deps
if exist ".venv\campusq-ready" goto run
echo Installing dependencies for the first run. This needs internet.
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo ready>".venv\campusq-ready"
:run
echo Open the local URL printed below in your browser. Keep this window open.
echo On first launch, save both passwords. See README.md for password resets.
".venv\Scripts\python.exe" run.py demo
if errorlevel 1 goto fail
exit /b 0
:fail
echo.
echo Setup stopped. Check the messages above. Use 64-bit Python 3.12 or 3.11.
echo See README.md for manual setup and troubleshooting.
pause
exit /b 1
