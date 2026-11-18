@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo Start Program
python main.py
if errorlevel 1 (
    echo.
    echo Error occurred. Press any key to exit.
    pause
)
