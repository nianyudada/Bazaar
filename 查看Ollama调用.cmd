@echo off
pushd "%~dp0"
python -m tools.ai_monitor
if errorlevel 1 pause
popd
