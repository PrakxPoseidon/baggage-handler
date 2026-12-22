@echo off
cd /d "%~dp0"
python -B start_relay.py
if errorlevel 1 pause
