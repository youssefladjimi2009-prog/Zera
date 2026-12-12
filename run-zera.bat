@echo off
setlocal
cd /d "%~dp0"

set "ZERA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%ZERA_PYTHON%" (
    echo Zera's Python environment was not found in this folder.
    echo Run the setup steps in README.md, then double-click this file again.
    pause
    exit /b 1
)

"%ZERA_PYTHON%" "%~dp0main.py" %*
set "ZERA_EXIT_CODE=%ERRORLEVEL%"
if not "%ZERA_EXIT_CODE%"=="0" (
    echo.
    echo Zera stopped with exit code %ZERA_EXIT_CODE%.
    pause
)
exit /b %ZERA_EXIT_CODE%
