@echo off
REM Runs the program from source in the project's own virtual environment.
cd /d "%~dp0\.."
if not exist "venv\Scripts\python.exe" python -m venv venv || goto :failed
venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt || goto :failed
venv\Scripts\python main.py || goto :failed
exit /b 0

:failed
echo.
echo The program could not run. See the messages above.
pause
exit /b 1
