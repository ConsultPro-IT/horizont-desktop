# Horizont – lebender Hintergrund

Das Desktop-Hintergrundbild als lebendes Bild: ein WebGL-Himmel über der Frankfurter Skyline mit echtem Sonnen- und Mondstand,
dem aktuellen Wetter (Wolken, Regen, Schnee, Nebel, Gewitter), und die Daten des Systemlage-Widgets als Teil des Bildes:

| Information | Darstellung |
|---|---|
| Uhrzeit | Tag/Nacht, Dämmerung, Sterne, Mond mit Phase, beleuchtete Fenster ab Abend |
| Wetter (Open-Meteo, DWD) | Himmel nach Wetterlage (Wolken, Regen, Schnee, Nebel als Standbild); große Temperatur mit Wind (Böen), Luftfeuchte und -druck, Sonnenauf-/-untergang, UV-Spitze; **24-Stunden-Verlauf** unter den Tageskarten (Temperaturkurve, Regenmenge je Stunde, Wetterzeichen, Nacht abgedunkelt); 5-Tage-Vorschau mit Regenwahrscheinlichkeit und -menge; DWD-Warnungen mit Text und Ende („Windböen · bis 02:00“) |
| Termine (Outlook) | **Tagesbogen** 06–22 Uhr über dem Himmel: Termine liegen als Bögen darauf, „jetzt“ läuft mit; ab 19 Uhr zeigt er den nächsten Tag |
| KI-Server (vLLM, z. B. NVIDIA DGX Spark) | Instrumentenfeld: Tokens/s live, Auslastung (läuft/wartet, KV-Cache), Tempo je Anfrage und Zeit bis zum ersten Token, Anfragen und Tokens der letzten 24 h, Speicher und Temperatur (aus einem Prometheus, nur lesend); Dienste vom Typ `health` (z. B. ein Sprachdienst): nur Status und Version |
| CPU, Speicher, Netz, Akku, Datenträger | Instrumentenband im „Wasser“ unter der Skyline |
| Speicher | links unter dem Wetter: **wohin der belegte Arbeitsspeicher geht** (belegt = gesamt − verfügbar, wie „In Verwendung“ im Task-Manager). Eine Leiste mit den Teilen **Programme · Komprimiert · Grafik · Windows · Geteilt & Cache**, die zusammen genau die belegte Menge ergeben, darunter die fünf größten Programme (privater Arbeitssatz wie im Task-Manager, je Programm über alle Prozesse summiert, z. B. „Edge WebView × 39“) und eine Zeile „+ N weitere“ mit dem Rest der Programme |
| Seltene Momente | **Sternschnuppen** in den Nächten der großen Schauer (Quadrantiden, Lyriden, Perseiden, Orioniden, Leoniden, Geminiden, Ursiden); **ISS-Überflüge**, die man wirklich sehen kann (Bahn als feine Linie, beim Überflug eine helle Spur mit Kopf, ab 30 Minuten vorher ein Hinweis); **Aufglühen der Fenster**, wenn die Sonne knapp über oder unter der Skyline steht |
| KI-Aktivität (Langfuse) | oben in der Mitte, **nur wenn ein Lauf arbeitet** (danach kurz gedämpft als „fertig“): je Lauf Name, Modell, aktueller Schritt (Generierung, Werkzeug, Abruf, Agent …) mit Namen, Laufzeit, Schritte und Tokens |

## Starten und beenden

- `Hintergrund starten.cmd` – Hauptbildschirm (`--monitor all` für alle Bildschirme, `--monitor 1` für einen bestimmten)
- `Hintergrund beenden.cmd` – danach ist wieder das normale Hintergrundbild zu sehen
- Autostart: `install_autostart_task.ps1` richtet die Aufgabe „Horizont-Hintergrund“ (beim Anmelden, ohne Verzögerung) ein und schaltet den
  Widget-Autostart ab (Aufgabe „Systemlage-Widget“ deaktiviert, Verknüpfung im Autostart-Ordner entfernt – beides nicht gelöscht).
  Zurück zum Widget: `install_autostart_task.ps1 -Remove`, danach `..\install_autostart.ps1` für die Verknüpfung (falls gewünscht).
  Beim Anmelden wartet der Hintergrund bis zu 2 Minuten, bis der Desktop fertig aufgebaut ist, und holt die Einbettung sonst nach.
- Entwicklung im Browser: `..\.venv\Scripts\python.exe livewall.py --serve` und `http://127.0.0.1:8765/?mock&h=16.5&code=61&ai=30`
  (`h` Uhrzeit, `d` Tage verschieben, `code` Wettercode, `cover/rain/snow/fog` einzeln, `ai` Tokens/s (nur Demo), `hot` heißer Spark (Demo), `q` Himmelsauflösung, `dbg`)
- Prüfbild ohne Einbettung: `livewall.py --snapshot x.png --query "mock&h=16.6&code=2" --delay 5500`

## Konfiguration (`config.json`, optional)

Eine `config.json` im Hauptordner (eine Ebene über `livewall/`, von Git ausgenommen) ersetzt die Standardwerte; Vorlage: [`../config.example.json`](../config.example.json).

| Schlüssel | Bedeutung |
|---|---|
| `weather` | `name`, `lat`, `lon`: Ort für Sonnen-/Mondstand, Wetter und DWD-Warnungen (Standard Frankfurt am Main) |
| `calendar` | `days` (Vorschau, Standard 14), `show_titles` (`false` blendet alle Titel aus), `cache` (`false` schaltet den verschlüsselten Zwischenspeicher ab) |
| `ai_servers` | Liste der KI-Rechner (Standard leer): `name`, `site`, `kind` (`vllm`, `llamacpp`, `health`), `url`, optional `prometheus`, `scope` (`lan` oder `any`) – Einzelheiten in [../docs/systemlage-widget.md](../docs/systemlage-widget.md) |
| `iss` | `enabled` (`false` schaltet die ISS-Überflüge samt Bahndaten-Abruf ab), `min_peak` (kleinste Höhe des höchsten Punktes, Standard 15°) |
| `langfuse` | `enabled`, `show_names`, `scope` (`lan`/`any`), `window_s` (Abfragefenster, Standard 600 s), `grace_s` (Anzeigedauer fertiger Läufe, Standard 25 s) |

## Seltene Momente

Drei Dinge, die nur selten zu sehen sind und den Hintergrund lebendig machen, ohne Dauer-Animation (sie kosten im Alltag nichts):

- **Sternschnuppen** (`web/events.js`, `showerNow()` in `web/astro.js`): In den Nächten der sieben großen Schauer erscheint gelegentlich ein heller Strich, der vom
  Radianten wegweist und in 2,4 s ausblendet. Die Zahl folgt der Stundenrate des Schauers (ZHR) mit dem Abstand zum Höhepunkt, der Radianten-Höhe, dem Mond (Phase und
  Höhe) und der Bewölkung; angezeigt wird gut ein Zehntel (Stadthimmel, Bildausschnitt): im Höhepunkt der Geminiden bei klarem Himmel etwa 6–13 je Stunde.
  In Schauer-Nächten steht in der Mitte „STERNSCHNUPPEN · GEMINIDEN“ mit der Stundenrate. Alles ohne Netz, rein gerechnet.
- **ISS-Überflug** (`iss.py`, `web/events.js`): Sichtbar heißt ISS über 10° Höhe, von der Sonne beschienen und der Beobachter im Dunkeln (Sonne unter −6°). Die Bahndaten (TLE)
  lädt der Hintergrund alle 8 Stunden von `celestrak.org` (eine anonyme GET-Anfrage, ohne Ort oder Kennung; bei Fehlern wird die zuletzt gespeicherte Datei in
  `%LOCALAPPDATA%\Horizont\iss.tle` weiterverwendet, bis zu 10 Tage). Gerechnet wird lokal mit einem kleinen Bahnmodell (Brouwer-Mittelwerte, J2-Drehung von Knoten und Perigäum, Luftwiderstand
  als t²-Term). Gegen eine unabhängige SGP4-Quelle geprüft: Abweichung 2–11 km, höchstens 2 s über 36 Stunden. Ab 30 Minuten vor dem Überflug steht in der Mitte „ISS-ÜBERFLUG · 07:26“ mit Dauer, größter Höhe
  und Richtung; die Bahn ist als gestrichelte Linie vorgezeichnet, während des Überflugs wandert ein heller Kopf mit Spur darüber. Ort = `weather` aus der `config.json`.
  Abschalten (samt Abruf): `"iss": {"enabled": false}` in der `config.json`; `"iss": {"min_peak": 25}` zeigt nur höhere Überflüge (Standard 15°).
- **Aufglühen der Fenster** (`skyline.js`): Steht die Sonne zwischen etwa 4° über und 2° unter dem Horizont (Sonnenauf- und -untergang, bei freiem Himmel), spiegeln sich in den
  Scheiben der Türme nahe der Sonne goldene Lichtpunkte, dazwischen einzelne grelle Blitze, und die der Sonne zugewandte Kante leuchtet. Die Skyline wird dafür nur alle paar Minuten neu gezeichnet.

Zum Gestalten: `?mock&iss=12` (Überflug in 12 Minuten), `&iss=0` (mittendrin), `&meteor=2` (Sternschnuppen sofort, 6 Striche), `&h=16.2` (Sonnenuntergang).

## Langfuse anbinden (KI-Aktivität)

Einmalig `Langfuse verbinden.cmd` ausführen: fragt die Adresse (z. B. `http://192.0.2.10:3000`) und das Schlüsselpaar (Public/Secret Key, Eingabe
unsichtbar) ab, prüft die Verbindung **nur lesend** und speichert alles **verschlüsselt** (Windows-DPAPI) in `%LOCALAPPDATA%\Horizont\langfuse.bin`.
Der Hintergrund übernimmt den Zugang binnen 30 Sekunden ohne Neustart. Löschen: `Langfuse-Zugang löschen.cmd`.

- Gelesen werden nur **Metadaten** der Beobachtungen (Name, Art, Modell, Zeiten, Tokenzahl). Eingaben und Antworten der Modelle (Prompts, Ausgaben) werden nie
  ausgewertet, angezeigt oder gespeichert. Namen von Läufen und Schritten ausblenden: `"langfuse": {"show_names": false}` in `../config.json`
  (`"enabled": false` schaltet es ganz ab).
- Die Schlüssel gehen nur an die eingetragene Adresse (keine Weiterleitungen). Selbst ausgestellte Zertifikate (https) werden beim Einrichten gemerkt (SHA-256),
  nicht blind akzeptiert. Langfuse-Schlüssel dürfen auch schreiben; der Hintergrund sendet nur GET-Abfragen. Am besten ein eigenes Schlüsselpaar nur dafür anlegen.
- Abfrage alle 4 s, solange etwas läuft, sonst alle 10 s (bei Störung mit Pause bis 60 s); die Uhr des Servers wird aus der `Date`-Kopfzeile herausgerechnet.
  Zuerst die schlanke v2-Beobachtungs-Schnittstelle, sonst die v1.
- „Arbeitet“: ein Lauf mit Beobachtung ohne Endzeit, oder – bei SDKs, die Schritte erst nach dem Ende senden – ein nicht abgeschlossener Lauf, dessen letzter Schritt
  weniger als 25 s zurückliegt. Abgeschlossene Läufe bleiben 25 s gedämpft stehen. Ohne aktiven Lauf bleibt die Fläche leer; bei Störung meldet die Statuszeile unten
  rechts nach anderthalb Minuten „Langfuse: nicht erreichbar“ bzw. „Zugang abgelehnt“.
- **Aktualität:** Laut Langfuse-Dokumentation kommen Daten über die v2-Schnittstelle (die einzige ab Langfuse 4) **bis zu 15 Minuten verspätet** an, wenn sie von
  `langfuse-python` älter als 4.7.0, `langfuse-js` älter als 5.4.0 oder von einem OpenTelemetry-Exporter ohne die Kopfzeile `x-langfuse-ingestion-version: 4`
  stammen. Für „arbeitet gerade“ müssen die KI-Anwendungen also aktuelle SDKs nutzen (oder die Kopfzeile setzen). Zeigt das Panel Läufe erst Minuten später, liegt es daran.
  Viele SDKs senden einen Schritt erst, wenn er beendet ist; ein langer laufender Schritt erscheint dann erst am Ende (das Panel zeigt den Lauf aber schon
  über seine fertigen Teilschritte).
- **Netz:** Liegt die Langfuse-Adresse in keinem Netz des Laptops (z. B. im Büro statt zu Hause), wird nicht abgefragt und nichts gemeldet; `"langfuse": {"scope": "any"}`
  in `../config.json` fragt immer ab (z. B. über VPN geroutet). Adresse auch direkt übergeben: `Langfuse verbinden.cmd` ruft `langfuse_verbinden.py [Adresse]` auf.
- Entwurf ohne Langfuse: `?mock&llm=3` (Läufe), `&llmidle` (nur fertige), `&llmbad` (Störung).

## Technik

- `livewall.py` – Host: ein Qt-Quick-Fenster mit WebEngine (Chromium, `web/host.qml`) wird als Kind von `Progman` **direkt hinter die Symbolebene** gehängt
  (Windows 11 ab 24H2; die alte WorkerW-Struktur wird ebenfalls erkannt). Symbole, Taskleiste und Maus bleiben unberührt.
- `state.py` – nutzt die Sammler aus `../sysmon_widget.py` (Wetter, Outlook, KI, System) und liefert einen JSON-Zustand.
- `iss.py` – ISS-Überflüge; `web/events.js` – Sternschnuppen und Überflug in einer kleinen SVG-Ebene hinter der Skyline.
- `langfuse.py` / `langfuse_verbinden.py` – Langfuse-Abfrage und Einrichtung; `RamTop` in `state.py` – Speicheraufteilung und Top 5 (alle 10 s, rund 20 ms).
- `web/` – die Szene: `sky.js` (Fragment-Shader), `skyline.js` (Skyline + Spiegelung), `astro.js` (Sonne/Mond/Farben/Wetter), `app.js` (Informationsebene).
- Voraussetzung: `pip install -r requirements.txt` (enthält das offizielle `PySide6-WebEngine`).

## Was die Speicher-Teile bedeuten

Die Top 5 allein erklären nur einen Bruchteil des belegten Speichers (Beispiel: 5 Programme ≈ 5 GB von 21,4 GB). Windows zählt auch anderes als „belegt“:

| Teil | Quelle | Bedeutung |
|---|---|---|
| Programme | privater Arbeitssatz aller Prozesse (ohne Systemteile) | was die Programme für sich allein belegen; darunter die Liste |
| Komprimiert | Prozess „Memory Compression“ | Windows verdichtet selten gebrauchte Seiten der Programme; gehört wirtschaftlich zu den Programmen, lässt sich aber keinem einzeln zuordnen |
| Grafik | Leistungsindikator „GPU Adapter Memory – Shared Usage“ | Arbeitsspeicher, den die Grafik belegt (Notebook ohne eigenen Grafikspeicher) |
| Windows | `GetPerformanceInfo` (Kernpools: ausgelagert + nicht auslagerbar) | Windows-Kern und Treiber |
| Geteilt & Cache | Rest (belegt − alle anderen Teile) | gemeinsam genutzte Seiten (Programmbibliotheken, Dateien), Dateicache u. Ä.; steht in keinem einzelnen Programm |

Die fünf Teile sind so gebildet, dass ihre Summe immer genau die belegte Menge ist. „Geteilt & Cache“ ist ein Rest und darum nur eine Näherung; einzelnen Programmen lässt sich dieser Teil ohne Administratorrechte nicht zuordnen (das kann nur z. B. RamMap).

## Sparsam, weil ein Hintergrund immer läuft

- Alle 3 s wird an 20 Punkten geprüft, ob der Desktop noch irgendwo zu sehen ist; ist er überall verdeckt (Programmfenster, Vollbild, Sperrbildschirm),
  **pausiert die Seite** (`livewall.setPaused`: Zeichentakt und Aktualisierung stehen still, das letzte Bild bleibt stehen, kein Flackern beim Aufdecken).
  Gemessen: rund 1 % eines Kerns statt 7 %. (`lifecycleState`/Frozen ist keine Lösung: eine sichtbare Seite lässt sich damit nicht einfrieren.)
- **Der Himmel ist ein Standbild, keine Animation:** Er wird nur einmal pro Minute neu gerechnet (Sonne, Mond und Farben wandern, Wolken rücken ein Stück)
  oder wenn sich das Wetter ändert. Regen, Schnee, Sterne und die Spiegelung im Wasser sind als Bild enthalten, bewegen sich aber nicht; Nordlicht und
  Blitze gibt es nicht mehr. Jedes Bild pro Sekunde hatte rund 2,4 % eines Kerns gekostet.
- Werte und Uhr werden alle 4 s aktualisiert. Der Kalender liest nur heute bis übermorgen und nur alle 2 Minuten (der Monat des Widgets kostete rund 4 %).
- Bewusst vermieden: `backdrop-filter`, SVG-Weichzeichner und CSS-Animationen über dem Himmel – sie zwingen Chromium zum ständigen Neuzeichnen
  (kostete in der Messung über einen ganzen Prozessorkern) –, ebenso `requestAnimationFrame` (weckt den Browser 60-mal pro Sekunde; stattdessen eigener Takt).
- Speicher: Qt Quick (`host.qml`) statt `QWebEngineView`-Widget spart rund 110 MB bei gleicher CPU-Last; Chromium-Schalter `--num-raster-threads=1` und
  `--disable-gpu-shader-disk-cache` sparen weitere rund 30 MB. Die Prozessliste des Widgets wird nicht mehr eingelesen, Daten und Aktualisierung laufen im 2-s-Takt.
- Gemessen (Intel Iris Xe, 3456×2160, ein Bildschirm): vorher 11 % eines Kerns / 395 MB privat, jetzt 7–8 % / 250 MB, bei verdecktem Desktop rund 1 % / 250 MB.
  Rund 180 MB davon sind der Grundbedarf von Chromium selbst; weniger geht nur mit einem Renderer ohne Browser (aufwendiger Umbau).

## Datenschutz

Der Browser läuft ohne Datenträger-Cache. Einzige gespeicherte Termindaten: die **zuletzt gelesenen Termine, verschlüsselt** mit der Windows-DPAPI
(nur für Ihr Windows-Konto lesbar) in `%LOCALAPPDATA%\Horizont\kalender.bin` – damit sie auch nach einem Neustart ohne laufendes Outlook mit dem
Hinweis „Stand …“ angezeigt werden können. Private Termine werden ohne Titel gespeichert, bei `"show_titles": false` gar keine Titel; Daten älter als
14 Tage werden verworfen. Abschalten (und Datei löschen): `"calendar": {"cache": false}` in `../config.json`; einmalig löschen:
`Termine-Zwischenspeicher löschen.cmd`. Die ISS-Bahndaten (öffentliche Satellitendaten, nichts Persönliches) liegen unverschlüsselt in `%LOCALAPPDATA%\Horizont\iss.tle`. Alles andere bleibt im Arbeitsspeicher. Im Entwicklungsserver ist `/state.json` nur über `127.0.0.1` mit passendem
Host-Kopf erreichbar. Titel privater Termine werden nie übertragen. Achtung bei Bildschirmfreigabe: der Hintergrund zeigt Termintitel
(abschaltbar mit `"calendar": {"show_titles": false}` in `../config.json`).
