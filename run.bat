@echo off
rem Double-click to process new messages. Results are in output\output.csv
cd /d "%~dp0"
python --version >nul 2>&1
if errorlevel 1 (
    echo Python is not installed. Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)
python -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Could not install what the program needs. Check your internet connection and try again.
    pause
    exit /b 1
)
python run.py
echo.
pause
