@echo off
setlocal
pushd "%~dp0"
python -X utf8 -m tools.test_monitor
if errorlevel 1 pause
popd
