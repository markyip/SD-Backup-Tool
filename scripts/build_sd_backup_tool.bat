@echo off
REM Builds the portable program and the installer into the dist folder.
cd /d "%~dp0\.."
if not exist "venv\Scripts\python.exe" python -m venv venv || goto :failed
venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements-build.txt || goto :failed
venv\Scripts\python build_config\build.py || goto :failed
echo.
echo Build completed. See the dist folder.
pause
exit /b 0

:failed
echo.
echo Build failed. See the messages above.
pause
exit /b 1
