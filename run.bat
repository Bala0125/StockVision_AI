@echo off
REM ==========================================================
REM  StockVision AI - Windows launcher (double-click to run)
REM ==========================================================
setlocal
cd /d "%~dp0"
title StockVision AI

REM ---- 1. Find Python 3.10+ (py launcher first, then python)
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo.
    echo  Python 3.10 or newer was not found on this computer.
    echo.
    echo  1. Download it from https://www.python.org/downloads/
    echo  2. During installation tick "Add python.exe to PATH".
    echo  3. Then double-click run.bat again.
    echo.
    pause
    exit /b 1
)

REM ---- 2. Create the virtual environment on first run
if not exist "venv\Scripts\python.exe" (
    echo Creating virtual environment (first run only^)...
    %PY% -m venv venv
    if errorlevel 1 (
        echo Could not create the virtual environment.
        pause
        exit /b 1
    )
)

REM ---- 3. Install / update requirements when requirements.txt changed
fc /b requirements.txt "venv\.requirements_installed" >nul 2>&1
if errorlevel 1 (
    echo Installing required packages - this takes a few minutes the first time...
    "venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    "venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Package installation failed. Check your internet connection and run again.
        pause
        exit /b 1
    )
    copy /y requirements.txt "venv\.requirements_installed" >nul
)

REM ---- 4. Start the app (opens your browser automatically)
"venv\Scripts\python.exe" launch.py
pause
