@echo off
rem Verbindet den Hintergrund mit Langfuse (einmalig): fragt Adresse und Schluessel ab, prueft die Verbindung nur lesend und speichert alles verschluesselt (Windows-DPAPI).
rem Die Schluessel tippst du selbst ein (unsichtbar). Zugang wieder loeschen: "Langfuse-Zugang loeschen.cmd"
"%~dp0..\.venv\Scripts\python.exe" "%~dp0langfuse_verbinden.py"
echo.
pause
