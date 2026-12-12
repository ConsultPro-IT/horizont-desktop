"""Zustand für den lebenden Hintergrund: sammelt die Daten der vorhandenen Sammler (sysmon_widget.py) in ein JSON.

Datenschutz: Der Zustand geht nur an die eigene Seite (Fenster im Desktop oder Entwicklungsserver auf 127.0.0.1); nichts wird protokolliert.
Einzige Ausnahme, mit Zustimmung des Nutzers (11.12.2026): Die zuletzt gelesenen Termine werden **verschlüsselt** zwischengespeichert
(Windows-DPAPI, nur für dieses Windows-Konto lesbar), damit sie nach einem Neustart ohne laufendes Outlook weiter angezeigt werden können.
Private Termine und – bei show_titles=false – alle Titel werden gar nicht erst mitgespeichert. Abschalten und löschen: "calendar": {"cache": false}
in config.json oder „Termine-Zwischenspeicher löschen.cmd“.
"""
from __future__ import annotations
import datetime as DT
import json
import ctypes
import os
import re
import socket
import sys
import threading
import time
import urllib.parse
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))          # sysmon_widget.py liegt eine Ebene höher
import sysmon_widget as sw                    # noqa: E402  (nur Definitionen, startet nichts)

try: import win32crypt
except ImportError: win32crypt = None

CACHE_DIR = Path(os.environ.get("HORIZONT_CACHE") or (Path(os.environ.get("LOCALAPPDATA", str(HERE))) / "Horizont"))
CACHE = CACHE_DIR / "kalender.bin"
ENTROPY = b"Horizont-Kalender-v1"              # zusätzlich zum Konto an dieses Programm gebunden
MAX_AGE = 14 * 86400                             # ältere Zwischenstände werden verworfen


def seal(obj) -> bytes:
    return win32crypt.CryptProtectData(json.dumps(obj, separators=(",", ":")).encode("utf-8"), "Horizont Kalender", ENTROPY, None, None, 0)


def unseal(blob: bytes):
    return json.loads(win32crypt.CryptUnprotectData(blob, ENTROPY, None, None, 0)[1].decode("utf-8"))


class WallCalendar(sw.CalendarCollector):
    """Kalender wie beim Widget, liest aber nur heute bis übermorgen und nur alle 2 Minuten: der Hintergrund zeigt nur heute oder morgen, der ganze
    Monat des Widgets (rund 120 Termine, Tausende Outlook-Aufrufe pro Minute) kostete im Mittel mehrere Prozent eines Prozessorkerns."""
    REFRESH_S = 120.0

    def read(self, app) -> dict:
        today = DT.date.today()
        first = DT.datetime.combine(today, DT.time(0, 0)); end = DT.datetime.combine(today + DT.timedelta(days=2), DT.time(23, 59))
        items = app.GetNamespace("MAPI").GetDefaultFolder(9).Items          # 9 = olFolderCalendar
        items.IncludeRecurrences = True; items.Sort("[Start]")
        res = items.Restrict("[Start] <= '%s' AND [End] >= '%s'" % (sw.outlook_stamp(end), sw.outlook_stamp(first)))
        out = []
        for n, it in enumerate(res):
            if n >= 200: break
            try:
                if it.ResponseStatus == 4: continue                          # abgelehnt
                s, e = it.Start, it.End                                      # Ortszeit; die Zeitzonenangabe von pywin32 ist irreführend, deshalb nur die Felder nutzen
                out.append({"subject": str(it.Subject or ""), "start": DT.datetime(s.year, s.month, s.day, s.hour, s.minute), "end": DT.datetime(e.year, e.month, e.day, e.hour, e.minute),
                            "allday": bool(it.AllDayEvent), "busy": int(it.BusyStatus), "private": int(it.Sensitivity) >= 2})
            except Exception:
                continue
        out.sort(key=lambda x: x["start"])
        return {"ok": True, "events": out, "at": time.time()}


class WallWeather(sw.WeatherCollector):
    """Wie die Wetterabfrage des Widgets, holt aber mehr: Niederschlag (Wahrscheinlichkeit und Menge) je Stunde und Tag, Böen, Luftdruck, UV-Maximum,
    Sonnenauf- und -untergang, Windspitze je Tag und den Text der DWD-Warnungen. Eine Abfrage alle 15 Minuten, nur Koordinaten gehen hinaus."""

    def fetch(self) -> dict:
        lat, lon = float(self.loc["lat"]), float(self.loc["lon"])
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": lat, "longitude": lon, "timezone": "Europe/Berlin", "forecast_days": 7,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,uv_index,precipitation,is_day,pressure_msl",
            "hourly": "temperature_2m,weather_code,is_day,precipitation_probability,precipitation",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,uv_index_max,sunrise,sunset"}, safe=",")
        d = json.loads(sw.web_get(url)); c = d["current"]; hr = d["hourly"]; dy = d["daily"]
        i0 = next((i for i, t in enumerate(hr["time"]) if t >= c["time"][:13] + ":00"), 0)
        hours = [{"t": hr["time"][i], "temp": hr["temperature_2m"][i], "code": hr["weather_code"][i], "day": bool(hr["is_day"][i]),
                  "pop": hr["precipitation_probability"][i], "mm": hr["precipitation"][i]} for i in range(i0, min(i0 + 25, len(hr["time"])))]
        days = [{"date": DT.date.fromisoformat(t), "max": dy["temperature_2m_max"][i], "min": dy["temperature_2m_min"][i], "code": dy["weather_code"][i],
                 "mm": dy["precipitation_sum"][i], "pop": dy["precipitation_probability_max"][i], "wind": dy["wind_speed_10m_max"][i], "uv": dy["uv_index_max"][i],
                 "rise": dy["sunrise"][i][-5:], "set": dy["sunset"][i][-5:]} for i, t in enumerate(dy["time"])]
        try: alerts = [a for a in json.loads(sw.web_get(f"https://api.brightsky.dev/alerts?lat={lat}&lon={lon}", 8.0)).get("alerts", []) if a.get("status") == "actual"]
        except Exception: alerts = []
        sev = "crit" if any(a.get("severity") in ("severe", "extreme") for a in alerts) else "warn" if alerts else None
        cur = {"t": c["temperature_2m"], "feel": c["apparent_temperature"], "code": c["weather_code"], "day": bool(c["is_day"]), "rh": c["relative_humidity_2m"],
               "wind": c["wind_speed_10m"], "wdir": c["wind_direction_10m"], "gust": c.get("wind_gusts_10m"), "uv": c["uv_index"], "rain": c["precipitation"], "hpa": c.get("pressure_msl")}
        return {"cur": cur, "hours": hours, "days": days, "alerts": len(alerts), "sev": sev, "at": time.time(),
                "alert_list": [{"event": a.get("event_de") or a.get("event_en") or "Warnung", "sev": a.get("severity"), "onset": (a.get("onset") or "")[:16], "expires": (a.get("expires") or "")[:16]} for a in alerts[:3]]}


_NT_PROCESSES = sw.nt_processes                    # Original merken: Sources.__init__ ersetzt sw.nt_processes für den Sammler durch eine leere Liste

FRIENDLY = {"chrome": "Chrome", "msedge": "Edge", "msedgewebview2": "Edge WebView", "ms-teams": "Teams", "teams": "Teams", "outlook": "Outlook", "olk": "Outlook (neu)",
            "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "onenote": "OneNote", "code": "VS Code", "claude": "Claude", "python": "Python", "pythonw": "Python",
            "explorer": "Explorer", "svchost": "Windows-Dienste", "msmpeng": "Defender", "memory compression": "Speicherkompression", "qtwebengineprocess": "Horizont",
            "vmmem": "WSL / Hyper-V", "vmmemwsl": "WSL", "dwm": "Fenster-Manager", "searchhost": "Windows-Suche", "onedrive": "OneDrive", "slack": "Slack",
            "firefox": "Firefox", "node": "Node.js", "java": "Java", "docker desktop": "Docker", "sqlservr": "SQL Server", "ollama": "Ollama"}


class _PdhItem(ctypes.Structure):                     # PDH_FMT_COUNTERVALUE_ITEM_W (x64): Name, Status, Wert
    _fields_ = [("name", ctypes.c_void_p), ("status", ctypes.c_ulong), ("pad", ctypes.c_ulong), ("value", ctypes.c_longlong)]


class GpuShared:
    """Gemeinsam genutzter Grafikspeicher: Arbeitsspeicher, den die Grafik belegt (bei Notebooks ohne eigenen Grafikspeicher mehrere GB). Summe über alle
    Grafikadapter aus dem Leistungsindikator von Windows; fehlt er (ältere Treiber), gibt es None."""

    def __init__(self):
        self.ok = False
        try:
            pdh = ctypes.WinDLL("pdh"); q, c = ctypes.c_void_p(), ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0: return
            if pdh.PdhAddEnglishCounterW(q, r"\GPU Adapter Memory(*)\Shared Usage", 0, ctypes.byref(c)) != 0: return
            pdh.PdhCollectQueryData(q); self.pdh, self.q, self.c, self.ok = pdh, q, c, True
        except Exception:
            pass

    def read(self):
        if not self.ok: return None
        try:
            if self.pdh.PdhCollectQueryData(self.q) != 0: return None
            size, cnt = ctypes.c_ulong(0), ctypes.c_ulong(0)
            r = self.pdh.PdhGetFormattedCounterArrayW(self.c, 0x400, ctypes.byref(size), ctypes.byref(cnt), None)      # 0x400 = 64-Bit-Ganzzahl
            if (r & 0xFFFFFFFF) != 0x800007D2 or not size.value: return None                                          # PDH_MORE_DATA: so groß muss der Puffer sein
            buf = ctypes.create_string_buffer(size.value)
            if self.pdh.PdhGetFormattedCounterArrayW(self.c, 0x400, ctypes.byref(size), ctypes.byref(cnt), buf) != 0: return None
            items = (_PdhItem * cnt.value).from_buffer(buf)
            return sum(max(0, i.value) for i in items if i.status in (0, 1))
        except Exception:
            return None


class _PerfInfo(ctypes.Structure):                    # PERFORMANCE_INFORMATION (psapi)
    _fields_ = [("cb", ctypes.c_ulong), ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t), ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
                ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t), ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
                ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t), ("HandleCount", ctypes.c_ulong), ("ProcessCount", ctypes.c_ulong), ("ThreadCount", ctypes.c_ulong)]


def kernel_bytes() -> int:
    """Speicher der Windows-Kernpools (ausgelagert + nicht auslagerbar) in Byte; 0, wenn nicht lesbar."""
    try:
        pi = _PerfInfo(); pi.cb = ctypes.sizeof(pi)
        return int(pi.KernelTotal * pi.PageSize) if ctypes.WinDLL("psapi").GetPerformanceInfo(ctypes.byref(pi), pi.cb) else 0
    except Exception:
        return 0


class RamTop(threading.Thread):
    """Wohin der belegte Arbeitsspeicher geht: die fünf größten Programme (privater Arbeitssatz, wie „Speicher“ im Task-Manager, je Programm über alle seine
    Prozesse summiert; Chrome mit 30 Prozessen ist ein Eintrag) und eine Aufteilung, die zusammen genau die belegte Menge ergibt (belegt = gesamt − verfügbar wie
    im Task-Manager): Programme · komprimiert (Speicherkompression von Windows hält die verdichteten Seiten der Programme) · Grafik (geteilter Grafikspeicher) ·
    Windows (Kernpools) · geteilt (Rest: gemeinsam genutzte Seiten wie Programmbibliotheken und Dateien, die sich keinem Programm allein zuordnen lassen).
    Ein Systemaufruf für die Prozessliste (~17 ms) plus zwei kleine Abfragen, alle 10 s."""
    REFRESH_S = 10.0
    SKIP = {"system", "registry"}                           # Systemteile, die keinem Programm gehören

    def __init__(self):
        super().__init__(daemon=True)
        self.stop_evt, self.top, self.split, self.gpu = threading.Event(), [], None, GpuShared()

    def stop(self): self.stop_evt.set()

    def run(self):
        while True:
            try: self.top, self.split = self.read()
            except Exception: pass                          # alte Werte bleiben stehen
            if self.stop_evt.wait(self.REFRESH_S): return

    def read(self, n: int = 5):
        vm = psutil.virtual_memory(); used = int(vm.total - vm.available)
        agg: dict = {}; comp = prog = 0
        for pid, nm, _cpu, ws in _NT_PROCESSES():
            if pid == 0 or not nm: continue                 # pid 0: Leerlaufprozess
            low = nm.lower()
            if low == "memory compression": comp += ws; continue
            if low in RamTop.SKIP: continue
            stem = re.sub(r"\.exe$", "", nm, flags=re.I)
            a = agg.setdefault(stem.lower(), [stem, 0, 0]); a[1] += ws; a[2] += 1; prog += ws
        rows = sorted(agg.items(), key=lambda kv: kv[1][1], reverse=True)[:n]
        top = [{"name": FRIENDLY.get(k) or (v[0][:1].upper() + v[0][1:] if v[0].islower() else v[0]), "mem": v[1], "n": v[2]} for k, v in rows]
        gpu, kern = self.gpu.read() or 0, kernel_bytes()
        split = {"used": used, "prog": prog, "comp": comp, "gpu": gpu, "kern": kern, "rest": max(0, used - prog - comp - gpu - kern), "nprog": len(agg)}
        return top, split


class Sources:
    """Startet die Sammler (je ein eigener Thread) und baut daraus den Zustand."""

    def __init__(self):
        sw.nt_processes = lambda: iter(())        # die Prozessliste des Sammlers (CPU-Top-Prozesse des Widgets) zeigt der Hintergrund nicht: nicht alle 2 s alle Prozesse einlesen
        self.cfg = sw.load_cfg()
        self.ram = RamTop()                        # eigene, seltene Abfrage für die fünf größten Speicherverbraucher
        from langfuse import LangfuseWatch
        self.llm = LangfuseWatch(self.cfg.get("langfuse") or {})        # laufende KI-Läufe aus Langfuse (nur wenn eingerichtet: „Langfuse verbinden.cmd“)
        from iss import IssWatch
        self.iss = IssWatch(self.cfg.get("iss") or {}, self.cfg["weather"])      # sichtbare ISS-Überflüge am eingestellten Ort (Bahndaten von celestrak.org, Rechnung lokal)
        self.col = sw.Collector()
        self.ai = sw.AiCollector(self.cfg["ai_servers"])
        self.wx = WallWeather(self.cfg["weather"])
        self.cal = WallCalendar(2)
        from aiextra import AiExtra
        self.extra = AiExtra(self.ai)                # Zusatzwerte der KI-Rechner (Speicher, Temperatur, Tempo, Anfragen) aus dem Prometheus
        self.host = socket.gethostname()
        self.keep = bool(self.cfg["calendar"].get("cache", True)) and win32crypt is not None
        self._saved_ev, self._saved_t = None, 0.0
        self._cal_last = self._load_cache() if self.keep else None     # zuletzt gelesener Kalender, schon in Ausgabeform (Titel gefiltert)
        if not self.cfg["calendar"].get("cache", True): self.clear_cache()

    # ── verschlüsselter Zwischenspeicher ───────────────────────────────────────────────────────
    def _load_cache(self):
        try:
            d = unseal(CACHE.read_bytes())
            if d.get("v") != 1 or time.time() - float(d["at"]) > MAX_AGE: return None
            return {"ok": True, "events": d["events"], "at": float(d["at"])}
        except Exception:
            return None                                                  # fehlt, beschädigt oder von anderem Konto: dann gibt es eben keinen

    def _save_cache(self, cur: dict):
        """Nur bei geänderten Terminen oder höchstens alle 10 Minuten schreiben (Platte schonen); atomar ersetzen."""
        try:
            ev = json.dumps(cur["events"], sort_keys=True)
            if ev == self._saved_ev and time.time() - self._saved_t < 600: return
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            tmp = CACHE.with_suffix(".tmp"); tmp.write_bytes(seal({"v": 1, "at": cur["at"], "events": cur["events"]})); os.replace(tmp, CACHE)
            self._saved_ev, self._saved_t = ev, time.time()
        except Exception:
            pass

    @staticmethod
    def clear_cache():
        for p in (CACHE, CACHE.with_suffix(".tmp")):
            try: p.unlink()
            except OSError: pass

    def start(self):
        for t in (self.col, self.ai, self.wx, self.cal, self.extra, self.ram, self.llm, self.iss): t.start()

    def stop(self):
        for t in (self.col, self.ai, self.wx, self.cal, self.extra, self.ram, self.llm, self.iss):
            try: t.stop()
            except Exception: pass

    # ── Zustand ────────────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _iso(d) -> str: return d.isoformat(timespec="seconds")

    def build(self) -> dict:
        s = self.col.snap
        show_titles = bool(self.cfg["calendar"].get("show_titles", True))
        out = {
            "t": time.time(), "host": self.host, "loc": self.cfg["weather"],
            "sys": {k: s.get(k) for k in ("cpu", "freq", "cores", "threads", "ram_pct", "ram_used", "ram_total", "rx", "tx",
                                           "rx_hist", "tx_hist", "iface", "battery", "disks", "procs", "ready")},
            "boot": s.get("boot"),
            "ramtop": self.ram.top, "ramsplit": self.ram.split, "llm": self.llm.state,                       # llm ist None, solange Langfuse nicht eingerichtet ist
            "iss": self.iss.state,                                                                            # nächste sichtbare ISS-Überflüge (None: keine Bahndaten oder abgeschaltet)
            "ai": [], "wx": None, "cal": None,
        }
        for i, srv in enumerate(self.ai.servers):
            st = self.ai.state[i]
            if st: out["ai"].append({"name": srv.get("name", "KI"), "extra": self.extra.data.get(srv.get("name", str(i))), **{k: v for k, v in st.items() if k != "tot"}})
        out["ai_searching"] = bool(self.ai.searching())
        w = self.wx.state
        if w:
            out["wx"] = {"cur": w["cur"], "hours": w["hours"], "alerts": w["alerts"], "sev": w["sev"], "at": w["at"], "alert_list": w.get("alert_list", []),
                         "days": [{**d, "date": d["date"].isoformat()} for d in w["days"]]}
        c = self.cal.state
        if c and c.get("ok"):                                                        # Outlook liefert: anzeigen und als „zuletzt bekannt“ merken
            ev = [{"s": self._iso(e["start"]), "e": self._iso(e["end"]), "allday": e["allday"], "busy": e["busy"],
                   "private": e["private"], "title": "" if (e["private"] or not show_titles) else e["subject"]} for e in c.get("events", [])]
            cur = {"ok": True, "stale": False, "msg": "", "events": ev, "at": c.get("at")}
            self._cal_last = {"ok": True, "events": ev, "at": c.get("at")}
            if self.keep: self._save_cache(cur)
            out["cal"] = cur
        elif self._cal_last:                                                         # Outlook weg (oder noch nicht gelesen): letzte bekannte Termine mit Stand
            out["cal"] = {**self._cal_last, "stale": True, "msg": (c or {}).get("msg", "")}
        elif c:
            out["cal"] = {"ok": False, "stale": False, "msg": c.get("msg", ""), "events": [], "at": c.get("at")}
        return out
