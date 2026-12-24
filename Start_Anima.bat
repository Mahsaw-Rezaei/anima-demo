@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
    py -3.12 -c "import sys; assert sys.version_info[:2] == (3,12)" >nul 2>&1
    if not errorlevel 1 goto py_launcher
)
where python >nul 2>&1
if errorlevel 1 goto missing_python
python -c "import sys; assert sys.version_info[:2] == (3,12)" >nul 2>&1
if errorlevel 1 goto missing_python
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 goto failed
goto dependencies
:py_launcher
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -c "import flask,waitress,cryptography,numpy,tzdata" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies - internet access required for first run...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
echo Starting Anima on http://127.0.0.1:8090/
echo Open the address in your browser after the codes appear.
".venv\Scripts\python.exe" start.py
if errorlevel 1 goto failed
exit /b 0
:missing_python
echo Install Python 3.12 from python.org and run this file again.
pause
exit /b 1
:failed
echo Anima could not start. Read the error above or see README.md.
pause
exit /b 1
