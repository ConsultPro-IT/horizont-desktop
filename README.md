# Horizont – der lebende Desktop-Hintergrund für Windows 11

![Horizont am Vormittag](docs/horizont-tag.jpg)

*In short (English):* Horizont turns the Windows 11 desktop background into a living picture. A WebGL sky over a stylised Frankfurt
skyline shows the real position of the sun and moon, the current weather, your Outlook appointments as an arc over the sky, and live
system, memory and local-AI data (vLLM metrics, Langfuse runs) as part of the image. It is rendered by an embedded Chromium window that
sits *behind* the desktop icons. Python + PySide6, no cloud service of its own, read-only access to all data sources.
The documentation is written in German.

Die Bilder in dieser Beschreibung sind mit Demodaten erzeugt (`?mock`), sie zeigen keine echten Termine oder Rechner.

## Was Horizont zeigt

| Information | Darstellung |
|---|---|
| Uhrzeit und Ort | Tag, Dämmerung, Nacht mit Sternen, **echter Sonnen- und Mondstand** (Phase, Auf- und Untergang), beleuchtete Fenster ab Abend |
| Wetter | Himmel nach Wetterlage (Wolken, Regen, Schnee, Nebel), große Temperatur mit Wind, Luftfeuchte und -druck, UV, 24-Stunden-Verlauf mit Regenmenge, 5-Tage-Vorschau, DWD-Warnungen |
| Termine (klassisches Outlook) | **Tagesbogen** über dem Himmel: Termine liegen als Bögen darauf, „jetzt“ läuft mit, Beschriftungen weichen einander aus |
| Arbeitsspeicher | wohin der belegte Speicher geht: Programme, Komprimiert, Grafik, Windows, Geteilt & Cache – die Teile ergeben genau die belegte Menge – und die fünf größten Programme |
| CPU, Netz, Akku, Datenträger | Instrumentenband im „Wasser“ unter der Skyline |
| Lokale KI-Server (vLLM) | Tokens/s live, Auslastung, Tempo, Anfragen der letzten 24 h, Speicher und Temperatur (aus Prometheus) |
| Seltene Momente | **Sternschnuppen** in den Nächten der großen Schauer, **ISS-Überflüge** (Bahn, Spur, Hinweis ab 30 Minuten vorher), **Aufglühen der Fenster** bei Sonnenauf- und -untergang |
| KI-Aktivität | Panel „KI arbeitet“: laufende Anfragen der KI-Server live, dazu Läufe aus **Langfuse** (nur Metadaten) |

Mehr Bilder: [Regen am Abend](docs/horizont-regen-abend.jpg) · [Nacht](docs/horizont-nacht.jpg) · [Sonnenuntergang mit Aufglühen](docs/horizont-sonnenuntergang.jpg) · [Sternschnuppen](docs/horizont-sternschnuppen.jpg) · [ISS-Überflug](docs/horizont-iss-ueberflug.jpg)

## Schnellstart

Voraussetzungen: Windows 11 ab 24H2 (Build 26200 geprüft; die ältere WorkerW-Struktur wird ebenfalls erkannt), Python 3.13, für die Termine das klassische Outlook.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r livewall\requirements.txt
livewall\"Hintergrund starten.cmd"          # Hauptbildschirm; beenden mit "Hintergrund beenden.cmd"
```

Ohne etwas einzurichten zeigt Horizont Wetter, Himmel, System und Termine (sofern Outlook läuft). Ort, KI-Server und Langfuse sind optional und
stehen in einer `config.json` im Hauptordner – Vorlage: [`config.example.json`](config.example.json). Die Datei ist von Git ausgenommen.

Ausprobieren ohne den Desktop anzufassen, mit erfundenen Werten im Browser:

```powershell
.\.venv\Scripts\python.exe livewall\livewall.py --serve
# dann http://127.0.0.1:8765/?mock&h=16.5&code=61&ai=30   (h = Uhrzeit, code = Wettercode, ai = Tokens/s, llm=3 = laufende KI-Läufe)
```

Ein Prüfbild ohne Einbettung: `livewall.py --snapshot bild.png --query "mock&h=21.4&code=2" --delay 5500`.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `livewall/` | **Horizont**: Host (`livewall.py`), Zustand (`state.py`), Langfuse (`langfuse.py`), KI-Zusatzwerte (`aiextra.py`), Skripte zum Starten und Autostart |
| `livewall/web/` | die Szene: `sky.js` (Himmel als Fragment-Shader), `skyline.js` (Skyline und Spiegelung), `astro.js` (Sonne, Mond, Farben), `app.js` (Informationsebene), `style.css` |
| `sysmon_widget.py` | die Datensammler (System, Wetter, Outlook, KI-Server); zugleich das eigenständige Karten-Widget „Systemlage“ |
| `docs/` | Bilder und die Beschreibung des Widgets: [docs/systemlage-widget.md](docs/systemlage-widget.md) |
| `config.example.json` | Vorlage für die lokale `config.json` |

Die vollständige Beschreibung von Horizont – Technik, Datenschutz, Langfuse-Anbindung, Speicheraufteilung, Sparsamkeit – steht in
[livewall/README.md](livewall/README.md).

## Datenschutz und Sicherheit in Kürze

- Horizont **liest nur**: Outlook per COM, KI-Server und Prometheus per HTTP-GET, Langfuse nur über GET und nur Metadaten (nie Prompts oder Antworten).
- Es gibt keinen eigenen Server und keine Telemetrie. Nach außen gehen nur die Wetterabfragen (Open-Meteo, DWD über Brightsky) mit den eingestellten Koordinaten und, alle 8 Stunden, der Abruf der öffentlichen ISS-Bahndaten von celestrak.org (anonym, ohne Ort; abschaltbar mit `"iss": {"enabled": false}`).
- Zugangsdaten (Langfuse) werden mit der Windows-DPAPI verschlüsselt abgelegt und nur an die eingetragene Adresse gesendet; sie gehören nie in dieses Repository.
- Termine liegen im Arbeitsspeicher; als einzige Ausnahme gibt es einen verschlüsselten Zwischenspeicher der zuletzt gelesenen Termine (abschaltbar).
- Achtung bei Bildschirmfreigabe: Der Hintergrund zeigt Termintitel (`"calendar": {"show_titles": false}` blendet sie aus).

## Grenzen

- Nur Windows 11; der Hintergrund hängt sich per Win32 als Kind von `Progman` hinter die Symbolebene.
- Die Skyline ist die von Frankfurt am Main (stilisiert); Sonne, Mond und Wetter folgen dem eingestellten Ort, die Zeitzone ist fest `Europe/Berlin`.
- Oberfläche und Beschreibung sind deutsch.
- Der Himmel ist ein Standbild, das einmal pro Minute neu gerechnet wird – bewusst, damit der Hintergrund nur wenige Prozent eines Kerns braucht (Messwerte in [livewall/README.md](livewall/README.md)).

## Quellen und Lizenzen

- Horizont steht unter der [MIT-Lizenz](LICENSE).
- Wetterdaten: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0); Warnungen: Deutscher Wetterdienst, abgerufen über [Brightsky](https://brightsky.dev/).
- ISS-Bahndaten: [CelesTrak](https://celestrak.org/) (öffentliche Satellitendaten).
- Eingesetzte Bibliotheken: PySide6 / Qt (LGPL), psutil (BSD), pywin32 (PSF).
- Die Skyline ist eine eigene, stilisierte Zeichnung; „Frankfurt“ dient nur als Motiv.
