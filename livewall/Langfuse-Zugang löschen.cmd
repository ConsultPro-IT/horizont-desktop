@echo off
rem Loescht den verschluesselten Langfuse-Zugang; der Hintergrund zeigt dann keine KI-Laeufe mehr an (Wiederherstellen: "Langfuse verbinden.cmd").
del /q "%LOCALAPPDATA%\Horizont\langfuse.bin" "%LOCALAPPDATA%\Horizont\langfuse.tmp" 2>nul
echo Langfuse-Zugang geloescht.
timeout /t 2 >nul
