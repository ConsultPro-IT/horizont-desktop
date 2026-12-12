@echo off
rem Startet den lebenden Hintergrund auf dem Hauptbildschirm (ohne Konsolenfenster). Beenden: "Hintergrund beenden.cmd"
rem Alle Bildschirme: --monitor all   |   ein bestimmter: --monitor 1   (jeder Bildschirm kostet etwa 0,5 GB Arbeitsspeicher)
start "" "%~dp0..\.venv\Scripts\pythonw.exe" "%~dp0livewall.py" --monitor primary
