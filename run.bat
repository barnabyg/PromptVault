@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
set "PYTHON_EXE=%PROJECT_ROOT%.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
    echo PromptVault's virtual environment was not found.
    echo From PowerShell in "%PROJECT_ROOT%", run:
    echo   python -m venv .venv
    echo   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    exit /b 1
)

"%PYTHON_EXE%" --version >nul 2>&1
if errorlevel 1 (
    echo PromptVault's virtual environment refers to a Python installation that is no longer available.
    echo Remove .venv and recreate it with the setup commands in README.md.
    exit /b 1
)

"%PYTHON_EXE%" -c "import operator, sys; raise SystemExit(not operator.ge(sys.version_info, (3, 11)))" >nul 2>&1
if errorlevel 1 (
    echo PromptVault requires Python 3.11 or newer.
    echo Remove .venv and recreate it with a supported Python version.
    exit /b 1
)

"%PYTHON_EXE%" -c "import uvicorn" >nul 2>&1
if errorlevel 1 (
    echo PromptVault's Python dependencies are not installed.
    echo From PowerShell in "%PROJECT_ROOT%", run:
    echo   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    exit /b 1
)

pushd "%PROJECT_ROOT%"
"%PYTHON_EXE%" -m uvicorn main:app --app-dir promptvault --host 127.0.0.1 --port 43127 --reload
set "PROMPTVAULT_EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %PROMPTVAULT_EXIT_CODE%
