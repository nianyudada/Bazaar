@echo off
cd /d "%~dp0"
title Linju Local Demo
echo Starting Linju local demo on port 8766...
echo Keep this window open while using the demo.
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" goto use_python311
where python >nul 2>nul
if errorlevel 1 goto use_py
python -u app.py --port 8766 --open-browser %*
goto finished
:use_python311
"%LOCALAPPDATA%\Programs\Python\Python311\python.exe" -u app.py --port 8766 --open-browser %*
goto finished
:use_py
where py >nul 2>nul
if errorlevel 1 goto no_python
py -3 -u app.py --port 8766 --open-browser %*
goto finished
:no_python
echo Python was not found. Install Python 3.11 or run app.py with your Python interpreter.
pause
exit /b 1
:finished
echo.
echo Service stopped. Read the error above. You can try: "%~nx0" --port 8767
pause
