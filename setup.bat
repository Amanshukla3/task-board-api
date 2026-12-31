@echo off
rem First-time setup. Run it once:  .\setup
rem It asks for your PostgreSQL password, then for the SUPER_ADMIN's details.
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    py -3.14 -m venv .venv || goto failed
    .venv\Scripts\python.exe -m pip install -r requirements-dev.txt || goto failed
)
if not exist .env (
    .venv\Scripts\python.exe -m scripts.setup_local_db || goto failed
)
.venv\Scripts\python.exe -m alembic upgrade head || goto failed
.venv\Scripts\python.exe -m alembic -x db=test upgrade head || goto failed
.venv\Scripts\python.exe -m scripts.create_super_admin || goto failed

echo.
echo Setup is done. Start the server with:  .\run
pause
exit /b 0

:failed
echo.
echo Setup stopped. Read the message above, then run .\setup again.
pause
exit /b 1
