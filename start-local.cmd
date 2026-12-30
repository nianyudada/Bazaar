@echo off
setlocal
cd /d "%~dp0"
echo Starting local service on http://127.0.0.1:8765/
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3 app.py
goto finished
:use_python
python app.py
:finished
if errorlevel 1 (
  echo Local service stopped with an error. Check the message above.
  pause
)
