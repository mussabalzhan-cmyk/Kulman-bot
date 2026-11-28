@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .env (
    echo Нет файла .env — скопируй .env.example в .env и вставь токен бота.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m bot
pause
