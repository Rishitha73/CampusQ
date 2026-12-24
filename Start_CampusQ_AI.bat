@echo off
setlocal
cd /d "%~dp0"
title CampusQ - local database with Gemini
set "PYTHON_DOTENV_DISABLED="
set "DATABASE_URL=sqlite:///instance/campusq.db"
set "HOST=127.0.0.1"
set "PORT=5000"
set "COOKIE_SECURE=0"
echo Using local demo accounts. With Gemini enabled, questions and matching passages go to Google.
call "%~dp0Start_CampusQ.bat"
exit /b %errorlevel%
