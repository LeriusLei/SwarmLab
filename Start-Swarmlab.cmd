@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys;sys.exit(sys.version_info<(3,11))" >nul 2>&1
  if not errorlevel 1 goto venv
)
py -3 -c "import sys;sys.exit(sys.version_info<(3,11))" >nul 2>&1
if not errorlevel 1 goto py
python -c "import sys;sys.exit(sys.version_info<(3,11))" >nul 2>&1
if not errorlevel 1 goto python
echo Install Python 3.11+ to run new studies. Open RESEARCH.html for offline examples.
pause
exit /b 1
:venv
".venv\Scripts\python.exe" -B -m swarmlab.studio --open %*
goto finish
:py
py -3 -B -m swarmlab.studio --open %*
goto finish
:python
python -B -m swarmlab.studio --open %*
:finish
if errorlevel 1 (
  echo For a local self-test, run python -B -m swarmlab.studio --doctor
  pause
  exit /b 1
)
exit /b 0
