# Systemlage-Widget (Vorläufer und Datenquelle von Horizont)

Das Widget ist die Grundlage von [Horizont](../README.md): Horizont nutzt seine Sammler (Wetter, Outlook, KI-Rechner, System) aus `sysmon_widget.py`.
Es lässt sich aber auch allein als Karten-Widget betreiben.

Desktop-Widget für Windows 11 im Look eines dunklen Dashboards (halbtransparent). Es liegt hinter allen Fenstern auf dem Desktop
und zeigt CPU, RAM, Datenträger, Netzwerk, Akku/Laufzeit, die größten Prozesse, die Messwerte bekannter lokaler KI-Rechner,
das Wetter und einen Kalender mit den Terminen aus Outlook. Standardmäßig sind es zwei Spalten: links System und KI-Rechner,
rechts Wetter, Kalender und Prozesse (`"columns": 1` in `config.json` stellt alles untereinander).

## Wetter

Karte mit aktueller Temperatur, Symbol, Temperaturverlauf der nächsten 24 Stunden, Wind, Luftfeuchte, Niederschlag, UV-Index und
den nächsten fünf Tagen, dazu eine Chip-Anzeige bei DWD-Warnungen. Quellen wie im Dashboard: Open-Meteo (Vorhersage) und der Deutsche
Wetterdienst über Brightsky (Warnungen), Abruf alle 15 Minuten über https mit dem System-Proxy. Der Ort steht in `config.json`
unter `weather` (`name`, `lat`, `lon`; Standard Frankfurt am Main). Gesendet werden nur diese Koordinaten.

## Kalender (Outlook)

Monatsübersicht mit Punkten an Tagen mit Terminen und darunter die nächsten Termine (heute, morgen, danach nach Tagen, höchstens sechs),
laufende Termine mit „jetzt“, vorläufige Termine in Gelb. Gelesen wird der Standardkalender des **laufenden, klassischen Outlook** per COM
(`pywin32`), nur lesend, einmal pro Minute. Das Widget startet Outlook nie selbst; läuft es nicht, bleibt die Karte bei der Monatsansicht und
meldet „Outlook ist nicht gestartet“. Termininhalte bleiben im Arbeitsspeicher und werden weder gespeichert noch protokolliert.
Einstellungen unter `calendar`: `days` (Vorschau in Tagen, Standard 14) und `show_titles` (`false` blendet alle Betreffzeilen aus;
private Termine zeigen immer nur „Privater Termin“). Das neue Outlook (ohne COM) wird nicht unterstützt.

## KI-Rechner und Netzwechsel

Das Widget kennt eine Liste von KI-Rechnern (`ai_servers`). Windows meldet Adressänderungen selbst; zwei Sekunden danach wird neu
geprüft, welche der bekannten Rechner im neuen Netz antworten. Nur deren Karten erscheinen (z. B. zu Hause die GPU-Server im Heimnetz, im Büro die dortigen).
Antwortet keiner, steht eine Hinweiskarte da. Ist die Liste leer (Standard), gibt es keine KI-Karten.

- Je erreichbarem Rechner ein kleiner lesender HTTP-GET alle 5 s, nicht erreichbare nur einmal pro Minute. Kein System-Proxy.
- Es werden keine Schlüssel oder Tokens gespeichert. Dienste, die einen Schlüssel verlangen, werden nicht abgefragt.
- Karte je Rechner: Ausgabe/Prompt in Tok/s, laufende und wartende Anfragen, Verlauf, KV-Cache, Prefix-Treffer, Zeit bis zum ersten Token.
  Mit `prometheus` zusätzlich 24-Stunden-Summen und Verlauf ab dem Start.

Einträge in `config.json` (wird beim Ändern über das Rechtsklick-Menü angelegt; Vorlage: [`config.example.json`](../config.example.json); sie ersetzen die Standardwerte aus `DEFAULTS`, die KI-Liste ist standardmäßig leer):

| Feld | Bedeutung |
| --- | --- |
| `name`, `site` | Anzeige: „Name · Standort“ |
| `kind` | `vllm` (`/metrics`), `llamacpp` (llama-server mit `--metrics`, ungetestet) oder `health` (nur erreichbar) |
| `url` | Adresse des Dienstes (bei `health` die komplette Health-URL) |
| `scope` | `lan` (Standard: nur prüfen, wenn die Adresse in einem Netz des Laptops liegt) oder `any` (immer prüfen, z. B. über VPN) |
| `prometheus` | optional, Prometheus-URL für Verlauf und 24-Stunden-Summen |

`.venv\Scripts\python.exe sysmon_widget.py --probe` zeigt, welche bekannten Rechner vom aktuellen Netz aus antworten.

## Einrichten

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe sysmon_widget.py        # oder: "Widget starten.cmd"
```

Voraussetzungen: Windows 11, Python 3.13 (so getestet), für den Kalender klassisches Outlook. Das Fenster erscheint oben rechts auf dem primären Bildschirm.
Rechtsklick auf das Widget: Position, Bildschirm, Spalten, Abschnitte, Beenden. Nur eine Instanz läuft gleichzeitig.

## Autostart

- `install_autostart_task.ps1` richtet eine Aufgabe „Beim Anmelden“ ein. Sie startet sofort; der Autostart-Ordner wird von
  Windows hier erst nach allen Run-Einträgen abgearbeitet (auf verwalteten Firmenrechnern kann das etwa 5 Minuten dauern).
- `install_autostart.ps1` legt stattdessen eine Verknüpfung im Autostart-Ordner an. Mit `-Remove` lässt sich jedes der beiden Skripte rückgängig machen.

## Technik

- PySide6 (Qt) mit eigener Zeichnung in einem Fenster ohne Rahmen; Z-Ordnung direkt über dem Desktop-Hintergrund.
- Prozessliste über einen einzigen `NtQuerySystemInformation`-Aufruf (rund 40 ms statt 2,4 s mit `psutil` auf einem Rechner mit Endpoint-Schutz),
  CPU-Takt über den PDH-Zähler „% Processor Performance“.
- `sysmon_widget.log` (nicht im Repository) protokolliert Start, Beenden und Abstürze.
- `--snapshot bild.png` schreibt ein Prüfbild des Widgets.
