@echo off
rem Starts the server. In the VS Code terminal type:  .\run
rem Stop it with Ctrl+C.
cd /d "%~dp0"
if not exist .env (
    echo Not set up yet. Run .\setup first.
    pause
    exit /b 1
)
echo Swagger: http://127.0.0.1:8000/docs
.venv\Scripts\python.exe -m uvicorn app.main:app --reload %*
if errorlevel 1 pause
