@echo off
rem Löscht den verschlüsselten Zwischenspeicher der zuletzt gelesenen Termine (wird beim nächsten Lesen aus Outlook neu angelegt).
rem Dauerhaft abschalten: in ..\config.json  "calendar": { "cache": false }
del /q "%LOCALAPPDATA%\Horizont\kalender.bin" "%LOCALAPPDATA%\Horizont\kalender.tmp" 2>nul
echo Zwischenspeicher geloescht.
timeout /t 2 >nul
