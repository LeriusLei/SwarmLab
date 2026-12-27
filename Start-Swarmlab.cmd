@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -m swarmlab.studio --open
) else (
  python -B -m swarmlab.studio --open
)
if errorlevel 1 pause
