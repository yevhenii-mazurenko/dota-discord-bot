@echo off
REM Stops the background bot (both the restart loop and the bot itself).
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*dota-bot\run.bat*' -or $_.CommandLine -like '*bot.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Bot stopped.
timeout /t 3 >nul
