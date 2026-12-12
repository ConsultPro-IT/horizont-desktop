@echo off
rem Startet das Desktop-Widget "Systemlage" ohne Konsolenfenster (pythonw). Ein zweiter Start tut nichts, solange es schon läuft.
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0sysmon_widget.py"
