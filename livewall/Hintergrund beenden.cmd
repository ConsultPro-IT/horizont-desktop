@echo off
rem Beendet den lebenden Hintergrund. Danach ist wieder Ihr normales Hintergrundbild zu sehen.
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'livewall\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Hintergrund beendet.
timeout /t 2 >nul
