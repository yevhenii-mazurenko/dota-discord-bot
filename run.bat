@echo off
REM Runs the bot forever: if it crashes or the internet drops, restart after 10 seconds.
REM Output goes to bot.log in this folder. Works from any folder (uses its own location).
cd /d "%~dp0"
:loop
echo [%date% %time%] Starting bot... >> bot.log
"C:\Users\User\AppData\Local\Python\pythoncore-3.15-64\python.exe" -u bot.py >> bot.log 2>&1
echo [%date% %time%] Bot stopped, restarting in 10 seconds... >> bot.log
timeout /t 10 /nobreak >nul
goto loop
