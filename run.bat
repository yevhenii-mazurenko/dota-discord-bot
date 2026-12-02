@echo off
REM Runs the bot forever: if it crashes or the internet drops, restart after 10 seconds.
REM Output goes to bot.log in this folder. Works from any folder (uses its own location).
REM Python: "python" from PATH, or the full path written in python.local.txt (not in git).
cd /d "%~dp0"
set "PYTHON=python"
if exist python.local.txt set /p PYTHON=<python.local.txt
:loop
echo [%date% %time%] Starting bot... >> bot.log
"%PYTHON%" -u bot.py >> bot.log 2>&1
echo [%date% %time%] Bot stopped, restarting in 10 seconds... >> bot.log
timeout /t 10 /nobreak >nul
goto loop
