@echo off
cd /d "%~dp0"
pyw -3 main.py
if errorlevel 1 (
  py -3 main.py
  pause
)
