@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python scripts\blademaster\collect_client.py
) else (
    py -3 scripts\blademaster\collect_client.py
)
if errorlevel 1 (
    echo.
    echo Collection failed. Please send the error text.
) else (
    echo.
    echo Ready: Blademaster_Client_Input.zip
    echo Put this ZIP in your existing Google Drive WoW DBC folder.
)
pause
