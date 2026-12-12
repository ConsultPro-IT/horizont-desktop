# -*- coding: utf-8 -*-
"""Desktop-Widget „Systemlage“ im Look eines dunklen Dashboards (Karten, Verlaufsbalken).

Zeigt CPU, RAM, Datenträger, Netzwerk, Akku/Laufzeit und die größten Prozesse sowie die Messwerte
bekannter lokaler KI-Rechner (vLLM-Metriken), das Wetter (Open-Meteo, DWD-Warnungen) und einen Kalender mit den
Terminen aus dem laufenden Outlook (COM, nur lesend). Bei einem Netzwechsel wird neu geprüft, welche der
bekannten KI-Rechner im neuen Netz antworten; nur deren Karten erscheinen.
Farben, Radien, Schrift und Balken folgen einem dunklen Web-Dashboard
(--surface-solid #0e1321, --accent #8b9cff, --accent-2 #5eead4, Karten-Radius 22/20 px,
Icon-Kacheln mit Farbton, Balken mit Verlauf, Zustände ok/warn/crit).

Start:    .venv\\Scripts\\pythonw.exe sysmon_widget.py
Prüfbild: .venv\\Scripts\\python.exe sysmon_widget.py --snapshot bild.png
KI-Check: .venv\\Scripts\\python.exe sysmon_widget.py --probe   (welche bekannten KI-Rechner antworten hier?)
Rechtsklick auf das Widget: Position, Bildschirm, Abschnitte, Beenden.
"""
from __future__ import annotations

import calendar
import ctypes
import datetime as DT
import ipaddress
import json
import os
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
from PySide6.QtCore import QByteArray, QLockFile, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QWidget

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
DEFAULTS = {
    "screen": "primary",          # "primary" oder Nummer (0, 1, 2 …) aus dem Menü „Bildschirm“
    "anchor": "top-right",        # top-left | top-right | bottom-left | bottom-right
    "margin": 24,
    "width": 440,
    "bottom": True,               # hinter allen Fenstern auf dem Desktop
    "columns": 2,                 # 1 = alles untereinander, 2 = Wetter, Kalender und Prozesse in einer zweiten Spalte
    "sections": ["header", "cpu_ram", "disks", "net", "ai", "weather", "calendar", "power", "procs"],
    "sections_v": 2,
    "weather": {"name": "Frankfurt am Main", "lat": 50.1109, "lon": 8.6821},       # Open-Meteo (Vorhersage) und DWD über Brightsky (Warnungen)
    "calendar": {"days": 14, "show_titles": True},                                 # Outlook (klassisch, läuft er nicht, bleibt die Karte leer)
    # Bekannte KI-Rechner (nur lesende http-Abfragen). Das Widget prüft bei jedem Netzwechsel, welche davon im neuen Netz antworten.
    #   kind: "vllm" (/metrics) | "llamacpp" (llama-server mit --metrics) | "health" (nur erreichbar, z. B. Sprachdienst ohne LLM)
    #   scope: "lan" (Standard: nur prüfen, wenn die Adresse in einem Netz des Laptops liegt) | "any" (immer prüfen, z. B. über VPN geroutet)
    #   site: Anzeigename des Standorts; prometheus (optional): Verlauf beim Start und 24-Stunden-Summen
    #   Beispiel (in config.json eintragen, siehe config.example.json):
    #     {"name": "GPU-Server", "site": "Zuhause", "kind": "vllm", "url": "http://192.0.2.10:8000", "prometheus": "http://192.0.2.20:9090"}
    "ai_servers": [],             # leer: keine KI-Karten, keine Abfragen
}
ALL_SECTIONS = [("header", "Kopfzeile"), ("cpu_ram", "CPU und RAM"), ("disks", "Datenträger"),
                ("net", "Netzwerk"), ("ai", "KI-Server"), ("weather", "Wetter"), ("calendar", "Kalender"),
                ("power", "Akku und Laufzeit"), ("procs", "Top-Prozesse")]
COL2 = {"weather", "calendar", "procs"}          # bei zwei Spalten rechts
HIST = 60                          # Sekunden Verlauf

# ── Farbwelt (dunkles Dashboard) ────────────────────────────────────────────────────────────
def rgba(r, g, b, a): return QColor(r, g, b, int(round(a * 255)))
def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(int(a.red() * (1 - t) + b.red() * t), int(a.green() * (1 - t) + b.green() * t),
                  int(a.blue() * (1 - t) + b.blue() * t), int(a.alpha() * (1 - t) + b.alpha() * t))
def with_alpha(c: QColor, a: float) -> QColor:
    c2 = QColor(c); c2.setAlphaF(a); return c2

BG_CARD = QColor(14, 19, 33, 214)          # --surface-solid #0e1321, halbtransparent
SURFACE = rgba(255, 255, 255, .04)
LINE = rgba(255, 255, 255, .08)
LINE_STRONG = rgba(255, 255, 255, .17)
TEXT, TEXT2, TEXT3 = QColor("#eef1f8"), QColor("#a9b2c6"), QColor("#7b869b")
ACCENT, ACCENT2 = QColor("#8b9cff"), QColor("#5eead4")
OK, WARN, BAD = QColor("#34d399"), QColor("#fbbf24"), QColor("#f87171")
INK = QColor("#0a0f1d")
SEV = {"ok": OK, "hint": ACCENT, "warn": WARN, "crit": BAD}
BAR = {"ok": (ACCENT, ACCENT2), "warn": (QColor("#f59e0b"), WARN), "crit": (QColor("#ef4444"), BAD)}
CARD_R = 20.0

ICONS = {   # Linienzüge im 24er Raster
    "gauge": '<path d="M4 16a8 8 0 1 1 16 0"/><path d="m12 16 4-5"/>',
    "cpu": '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>',
    "ram": '<rect x="2.5" y="7" width="19" height="10" rx="2"/><path d="M7 17v2.5M12 17v2.5M17 17v2.5M7 10.5v3M12 10.5v3M17 10.5v3"/>',
    "db": '<path d="M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Z"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "net": '<path d="M12 9.8a2.2 2.2 0 1 0 0 4.4 2.2 2.2 0 0 0 0-4.4Z"/><path d="M7.5 7.5a6.4 6.4 0 0 0 0 9M16.5 7.5a6.4 6.4 0 0 1 0 9M4.5 4.5a10.6 10.6 0 0 0 0 15M19.5 4.5a10.6 10.6 0 0 1 0 15"/>',
    "battery": '<rect x="2.5" y="8" width="16" height="8" rx="2.2"/><path d="M21.5 11v2"/>',
    "clock": '<path d="M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17Z"/><path d="M12 7.5V12l3 2"/>',
    "list": '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    "cloud": '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
    "calendar": '<rect x="3" y="4.5" width="18" height="16.5" rx="2.5"/><path d="M8 2.5v4M16 2.5v4M3 10h18"/>',
    "sparkles": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8Z"/><path d="M19 15v4M17 17h4"/>',
}
_svg_cache: dict = {}
def draw_icon(p: QPainter, name: str, rect: QRectF, color: QColor, sw: float = 1.8):
    key = (name, color.name(), sw)
    r = _svg_cache.get(key)
    if r is None:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" stroke-width="%s" '
               'stroke-linecap="round" stroke-linejoin="round">%s</svg>' % (color.name(), sw, ICONS[name]))
        r = _svg_cache[key] = QSvgRenderer(QByteArray(svg.encode()))
    r.render(p, rect)

# ── Formate (deutsch) ──────────────────────────────────────────────────────────────────────────
def de(x: float, nd: int = 1) -> str: return f"{x:.{nd}f}".replace(".", ",")
def fmt_rate(b: float) -> str:
    if b < 1024: return f"{b:.0f} B/s"
    if b < 1024 ** 2: return f"{b / 1024:.0f} KB/s"
    return f"{de(b / 1024 ** 2)} MB/s"
def fmt_size(b: float) -> str:
    if b < 1024 ** 3: return f"{b / 1024 ** 2:.0f} MB"
    return f"{de(b / 1024 ** 3)} GB"
def fmt_dur(s: float) -> str:
    d, r = divmod(int(s), 86400); h, r = divmod(r, 3600); m = r // 60
    return f"{d} Tg. {h} Std." if d else f"{h} Std. {m} Min." if h else f"{m} Min."
WD = ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."]
MON = ["Jan.", "Feb.", "Mär.", "Apr.", "Mai", "Jun.", "Jul.", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."]
def sev_of(v: float, warn: float, crit: float) -> str: return "crit" if v >= crit else "warn" if v >= warn else "ok"
SEV_ORDER = {"ok": 0, "hint": 0, "warn": 1, "crit": 2}

def _flags(*fl) -> int:
    v = 0
    for f in fl: v |= int(getattr(f, "value", f))
    return v
AL = Qt.AlignmentFlag
A_L = _flags(AL.AlignLeft, AL.AlignVCenter)
A_R = _flags(AL.AlignRight, AL.AlignVCenter)
A_C = _flags(AL.AlignHCenter, AL.AlignVCenter)

# ── Windows-Abfragen ohne psutil-Umweg ─────────────────────────────────────────────────────────
# psutil braucht je Prozess ~7 ms (jede Abfrage liest die ganze Prozessliste): 364 Prozesse = 2,4 s pro Durchgang.
# Ein einziger NtQuerySystemInformation-Aufruf liefert alle Prozesse in wenigen Millisekunden.
_ntdll = ctypes.WinDLL("ntdll") if sys.platform == "win32" else None
if _ntdll:
    _ntdll.NtQuerySystemInformation.restype = ctypes.c_long
    _ntdll.NtQuerySystemInformation.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]


def nt_processes():
    """[(pid, name, cpu_zeit_100ns, arbeitssatz_byte)] aller Prozesse (x64-Aufbau von SYSTEM_PROCESS_INFORMATION)."""
    if not _ntdll: return []
    size = 1 << 20
    while True:
        buf = ctypes.create_string_buffer(size); need = ctypes.c_ulong(0)
        st = _ntdll.NtQuerySystemInformation(5, buf, size, ctypes.byref(need))     # 5 = SystemProcessInformation
        if st == -1073741820: size = need.value + (1 << 16); continue                 # STATUS_INFO_LENGTH_MISMATCH
        if st != 0: return []
        break
    raw, base, off, out = buf.raw, ctypes.addressof(buf), 0, []
    while True:
        nxt, = struct.unpack_from("<I", raw, off)
        wsp, = struct.unpack_from("<Q", raw, off + 8)                                # privater Arbeitssatz (wie Task-Manager „Speicher“)
        user, kern = struct.unpack_from("<qq", raw, off + 40)
        nlen, = struct.unpack_from("<H", raw, off + 56); nptr, = struct.unpack_from("<Q", raw, off + 64)
        pid, = struct.unpack_from("<Q", raw, off + 80); ws, = struct.unpack_from("<Q", raw, off + 144)
        name = raw[nptr - base: nptr - base + nlen].decode("utf-16-le", "replace") if nptr and nlen else ""
        out.append((pid, name, user + kern, wsp or ws))
        if not nxt: break
        off += nxt
    return out


class _PdhVal(ctypes.Structure):
    _fields_ = [("CStatus", ctypes.c_ulong), ("value", ctypes.c_double)]


class CpuPerf:
    """Effektiver CPU-Takt wie im Task-Manager: Basistakt × „% Prozessorleistung“ (psutil zeigt unter Windows nur den Basistakt)."""
    def __init__(self):
        self.ok = False
        try:
            pdh = ctypes.WinDLL("pdh"); q, c = ctypes.c_void_p(), ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0: return
            if pdh.PdhAddEnglishCounterW(q, r"\Processor Information(_Total)\% Processor Performance", 0, ctypes.byref(c)) != 0: return
            pdh.PdhCollectQueryData(q); self.pdh, self.q, self.c, self.ok = pdh, q, c, True
        except Exception:
            pass

    def read(self):
        if not self.ok: return None
        try:
            self.pdh.PdhCollectQueryData(self.q); v = _PdhVal()
            if self.pdh.PdhGetFormattedCounterValue(self.c, 0x200, None, ctypes.byref(v)) != 0 or v.CStatus != 0: return None
            return v.value
        except Exception:
            return None


# ── Datensammler (eigener Thread, damit das Zeichnen nie wartet) ───────────────────────────────
class Collector(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop_evt = threading.Event()
        self.snap = {"cpu": 0.0, "freq": None, "cores": psutil.cpu_count(logical=False) or 0, "threads": psutil.cpu_count() or 0,
                     "ram_pct": 0.0, "ram_used": 0, "ram_total": 1, "ram_free": 0, "disks": [], "rx": 0.0, "tx": 0.0,
                     "rx_hist": [], "tx_hist": [], "rx_tot": 0, "tx_tot": 0, "iface": None, "battery": None,
                     "boot": psutil.boot_time(), "procs": [], "ready": False}
        self.rx_hist, self.tx_hist = deque(maxlen=HIST), deque(maxlen=HIST)

    def stop(self): self.stop_evt.set()

    @staticmethod
    def _disks():
        out = []
        for part in psutil.disk_partitions(all=False):
            if sys.platform == "win32" and "fixed" not in part.opts: continue
            try: u = psutil.disk_usage(part.mountpoint)
            except Exception: continue
            out.append({"dev": part.device.rstrip("\\"), "pct": u.percent, "free": u.free, "total": u.total})
        return out

    @staticmethod
    def _iface():
        skip = re.compile(r"vethernet|loopback|virtualbox|vmware|hyper-v|wsl|bluetooth|pseudo|tailscale|vpn", re.I)
        try:
            stats, addrs, io = psutil.net_if_stats(), psutil.net_if_addrs(), psutil.net_io_counters(pernic=True)
        except Exception: return None
        best = None
        for name, st in stats.items():
            if not st.isup or skip.search(name): continue
            ip = next((a.address for a in addrs.get(name, []) if a.family == socket.AF_INET
                       and not a.address.startswith(("127.", "169.254."))), None)
            if not ip: continue
            tot = (io[name].bytes_recv + io[name].bytes_sent) if name in io else 0
            if best is None or tot > best[2]: best = (name, ip, tot)
        if not best: return None
        kind = "WLAN" if re.search(r"wi-?fi|wlan|wireless", best[0], re.I) else "LAN"
        return f"{kind} · {best[1]}"

    def run(self):
        n_cpu = psutil.cpu_count() or 1
        psutil.cpu_percent(None); perf = CpuPerf()
        f0 = psutil.cpu_freq(); base_mhz = (f0.max or f0.current) if f0 else None
        io = psutil.net_io_counters(); t_prev = time.monotonic()
        disks, t_disk, iface, t_if = [], 0.0, None, 0.0
        procs, prev_p, t_proc = [], {}, 0.0
        while not self.stop_evt.wait(1.0):
            now = time.monotonic(); s = {}
            try:
                s["cpu"] = psutil.cpu_percent(None)
                pf = perf.read(); s["freq"] = base_mhz * pf / 100 if (pf and base_mhz) else None
                vm = psutil.virtual_memory()
                s.update(ram_pct=vm.percent, ram_used=vm.total - vm.available, ram_total=vm.total, ram_free=vm.available)
            except Exception: pass
            try:
                io2 = psutil.net_io_counters(); dt = max(now - t_prev, 0.001)
                self.rx_hist.append(max(0.0, (io2.bytes_recv - io.bytes_recv) / dt))
                self.tx_hist.append(max(0.0, (io2.bytes_sent - io.bytes_sent) / dt))
                io, t_prev = io2, now
                s.update(rx=self.rx_hist[-1], tx=self.tx_hist[-1], rx_hist=list(self.rx_hist), tx_hist=list(self.tx_hist),
                         rx_tot=io2.bytes_recv, tx_tot=io2.bytes_sent)
            except Exception: pass
            try:
                if now - t_disk > 20: disks, t_disk = self._disks(), now
                if now - t_if > 10: iface, t_if = self._iface(), now
                s.update(disks=disks, iface=iface)
                b = psutil.sensors_battery()
                s["battery"] = None if b is None else {"pct": b.percent, "plugged": bool(b.power_plugged), "left": int(b.secsleft)}
            except Exception: pass
            try:
                if now - t_proc >= 1.9:                                  # alle 2 s; ein Aufruf, wenige Millisekunden
                    cur = {pid: (nm, t, ws) for pid, nm, t, ws in nt_processes() if pid != 0}
                    if prev_p and t_proc:
                        wall = (now - t_proc) * 1e7 * n_cpu              # 100-ns-Einheiten × logische Kerne
                        agg = {}
                        for pid, (nm, t, ws) in cur.items():
                            old = prev_p.get(pid)
                            d = (t - old[1]) if old and old[0] == nm else 0
                            a = agg.setdefault(re.sub(r"\.exe$", "", nm, flags=re.I) or "?", [0.0, 0, 0])
                            a[0] += d / wall * 100; a[1] += ws; a[2] += 1
                        procs = sorted(({"name": k, "cpu": v[0], "mem": v[1], "n": v[2]} for k, v in agg.items()),
                                       key=lambda x: (round(x["cpu"], 1), x["mem"]), reverse=True)[:5]
                    prev_p, t_proc = cur, now
                s["procs"] = procs
            except Exception: pass
            s["ready"] = True
            self.snap = {**self.snap, **s}

# ── KI-Server (Metriken per HTTP, nur lesend) ───────────────────────────────────────────────────
# Bekannte KI-Rechner stehen in config.json ("ai_servers"). Ändern sich die Netzwerkadressen des Laptops (WLAN-Wechsel, Kabel, VPN), meldet
# Windows das selbst (NotifyAddrChange, kein Abfragen im Takt). Danach wird nach 2 s neu geprüft, welche bekannten Rechner im neuen Netz sind:
# die des alten Netzes verschwinden sofort, die des neuen werden abgefragt. Je erreichbarem Rechner ein kleiner GET alle 5 s; antwortet einer
# nicht, ist die Karte nach zwei Fehlversuchen aus und er wird nur noch einmal pro Minute geprüft. Ohne System-Proxy (LAN direkt).
POLL_S, RETRY_S = 5.0, 60.0
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_LINE = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*:[A-Za-z0-9_]+)(?:\{([^}]*)\})?\s+(\S+)\s*$')
KINDS = {
    "vllm": {"prefix": "vllm:", "path": "/metrics", "gen": "vllm:generation_tokens_total", "pro": "vllm:prompt_tokens_total",
             "run": "vllm:num_requests_running", "wait": "vllm:num_requests_waiting", "kv": "vllm:kv_cache_usage_perc",
             "ttft": "vllm:time_to_first_token_seconds", "hit": ("vllm:prefix_cache_hits_total", "vllm:prefix_cache_queries_total")},
    # llama.cpp-Server (mit --metrics gestartet): Namen laut Dokumentation, noch gegen keinen echten Server getestet
    "llamacpp": {"prefix": "llamacpp:", "path": "/metrics", "gen": "llamacpp:tokens_predicted_total", "pro": "llamacpp:prompt_tokens_total",
                 "run": "llamacpp:requests_processing", "wait": "llamacpp:requests_deferred", "kv": None, "ttft": None, "hit": None},
}


def fmt_tok(n: float) -> str:
    if n < 1e3: return f"{n:.0f}"
    if n < 1e6: return f"{de(n / 1e3)} Tsd."
    if n < 1e9: return f"{de(n / 1e6)} Mio."
    return f"{de(n / 1e9)} Mrd."


def http_get(url: str, timeout: float = 2.0) -> bytes:
    if not url.lower().startswith(("http://", "https://")): raise ValueError("nur http(s)")
    with _OPENER.open(url, timeout=timeout) as r: return r.read(4 << 20)          # höchstens 4 MB


def parse_metrics(text: str, prefix: str = "vllm:"):
    """Summiert die Zeilen mit dem Präfix je Metrikname (über Label-Sätze hinweg); liefert (Werte, Modellname)."""
    tot, model = {}, None
    for ln in text.splitlines():
        if not ln.startswith(prefix): continue
        m = _LINE.match(ln)
        if not m: continue
        name, labels, val = m.groups()
        if name.endswith(("_created", "_bucket")): continue
        try: v = float(val)
        except ValueError: continue
        if v != v or v in (float("inf"), float("-inf")): continue
        tot[name] = tot.get(name, 0.0) + v
        if model is None and labels:
            mm = re.search(r'model_name="([^"]*)"', labels)
            if mm: model = mm.group(1)
    return tot, model


def parse_vllm(text: str): return parse_metrics(text, "vllm:")


def prom_value(base: str, query: str):
    d = json.loads(http_get(base.rstrip("/") + "/api/v1/query?" + urllib.parse.urlencode({"query": query})))
    res = d["data"]["result"]
    return float(res[0]["value"][1]) if res else None


def prom_series(base: str, query: str, secs: float, step: float):
    end = time.time()
    q = urllib.parse.urlencode({"query": query, "start": end - secs, "end": end, "step": step})
    res = json.loads(http_get(base.rstrip("/") + "/api/v1/query_range?" + q))["data"]["result"]
    return [float(v) for _, v in res[0]["values"] if v not in ("NaN", "+Inf", "-Inf")] if res else []


def local_nets() -> list:
    """Die IPv4-Netze, in denen der Laptop gerade ist (aktive Adapter, ohne Loopback und Link-Local)."""
    out = set()
    try:
        stats = psutil.net_if_stats()
        for name, addrs in psutil.net_if_addrs().items():
            st = stats.get(name)
            if not st or not st.isup: continue
            for a in addrs:
                if a.family != socket.AF_INET or not a.netmask or a.address.startswith(("127.", "169.254.")): continue
                out.add(ipaddress.ip_interface(f"{a.address}/{a.netmask}").network)
    except Exception:
        pass
    return sorted(out, key=str)


def in_scope(srv: dict, nets: list) -> bool:
    if srv.get("scope", "lan") == "any": return True
    try: ip = ipaddress.ip_address(urllib.parse.urlparse(srv["url"]).hostname)
    except (ValueError, TypeError): return True                                    # ein Name statt einer Adresse: immer prüfen
    return any(ip in n for n in nets)


class NetWatcher(threading.Thread):
    """Wartet blockierend auf Änderungen der IP-Adressen (Windows: NotifyAddrChange) und verbraucht dabei keine CPU."""
    def __init__(self, evt: threading.Event):
        super().__init__(daemon=True); self.evt = evt

    def run(self):
        try: wait = ctypes.windll.iphlpapi.NotifyAddrChange
        except Exception: return                                                   # dann gilt nur die Kontrolle einmal pro Minute
        while True:
            r = wait(None, None)                                                   # kehrt zurück, sobald sich eine Adresse ändert
            if r != 0: time.sleep(5)                                               # Fehler: nicht im Kreis drehen
            self.evt.set()


class AiCollector(threading.Thread):
    def __init__(self, servers: list):
        super().__init__(daemon=True)
        self.servers, self.stop_evt, self.net_event = servers, threading.Event(), threading.Event()
        self.state = [None] * len(servers)                      # je Server: Werte oder None (nicht erreichbar / nicht in diesem Netz → keine Karte)
        self.nets, self.scope = None, [False] * len(servers)
        self._ctx = [self._new_ctx() for _ in servers]
        self.pool = ThreadPoolExecutor(max_workers=max(2, len(servers)), thread_name_prefix="ai")

    @staticmethod
    def _new_ctx(): return {"prev": None, "next": 0.0, "fails": 0, "busy": False, "hist": deque(maxlen=HIST), "backfilled": False, "t_day": 0.0, "day": None}

    def stop(self): self.stop_evt.set(); self.pool.shutdown(wait=False, cancel_futures=True)

    def searching(self) -> bool:
        """True, solange noch ein Rechner dieses Netzes zum ersten Mal abgefragt wird (dann noch keine Meldung „kein Rechner bekannt“)."""
        return any(self.scope[i] and not self.state[i] and self._ctx[i]["fails"] < 2 for i in range(len(self.servers)))

    def _apply_nets(self, nets: list):
        """Neues Netz: alles Bisherige verwerfen, bekannte Rechner dieses Netzes sofort abfragen."""
        self.nets = nets
        for i, srv in enumerate(self.servers):
            self.scope[i] = in_scope(srv, nets); self.state[i] = None; self._ctx[i] = self._new_ctx()

    def run(self):
        NetWatcher(self.net_event).start()
        self._apply_nets(local_nets()); t_chk, due = time.monotonic(), 0.0
        while not self.stop_evt.wait(1.0):
            now = time.monotonic()
            if self.net_event.is_set(): self.net_event.clear(); due = now + 2.0   # Adressänderung: kurz warten, bis die Anmeldung im Netz durch ist
            if (due and now >= due) or now - t_chk >= 60:
                due, t_chk = 0.0, now
                nets = local_nets()
                if nets != self.nets: self._apply_nets(nets)
            for i, srv in enumerate(self.servers):
                c = self._ctx[i]
                if self.scope[i] and not c["busy"] and now >= c["next"]:
                    c["busy"] = True
                    try: self.pool.submit(self._task, i, srv, c)
                    except RuntimeError: return                                    # beim Beenden

    def _task(self, i: int, srv: dict, c: dict):
        try:
            st = self.poll(srv, c, time.monotonic())
            if self._ctx[i] is c: self.state[i] = st; c["fails"] = 0; c["next"] = time.monotonic() + POLL_S
        except Exception:
            if self._ctx[i] is c:                                                  # Ergebnis eines alten Netzes wird verworfen
                c["fails"] += 1
                if c["fails"] >= 2: self.state[i] = None; c["prev"] = None; c["hist"].clear(); c["backfilled"] = False
                c["next"] = time.monotonic() + (POLL_S if c["fails"] < 2 else RETRY_S)
        finally:
            c["busy"] = False

    def poll(self, srv: dict, c: dict, now: float) -> dict:
        kind = srv.get("kind", "vllm")
        if kind == "health":                                                       # nur „erreichbar“, z. B. Sprachdienst ohne LLM-Metriken
            d = json.loads(http_get(srv["url"]))
            if str(d.get("status", "")).lower() not in ("ok", "healthy", "up"): raise ValueError("Dienst meldet nicht ok")
            return {"up": True, "kind": "health", "version": d.get("version"), "label": srv.get("label", "erreichbar")}
        K = KINDS[kind]
        m, model = parse_metrics(http_get(srv["url"].rstrip("/") + K["path"]).decode("utf-8", "replace"), K["prefix"])
        if K["gen"] not in m: raise ValueError("keine Metriken vom Typ " + kind)
        prev, gen, pro = c["prev"], 0.0, 0.0
        if prev and now > prev[0]:
            dt = now - prev[0]
            def rate(k):
                d = m.get(k, 0.0) - prev[1].get(k, 0.0)           # Zähler zurückgesetzt (Neustart) → 0
                return d / dt if d > 0 else 0.0
            gen, pro = rate(K["gen"]), rate(K["pro"])
            if K.get("ttft"):
                dc = m.get(K["ttft"] + "_count", 0.0) - prev[1].get(K["ttft"] + "_count", 0.0)
                ds = m.get(K["ttft"] + "_sum", 0.0) - prev[1].get(K["ttft"] + "_sum", 0.0)
                if dc > 0 and ds >= 0: c["ttft"] = ds / dc        # mittlere Zeit bis zum ersten Token seit der letzten Abfrage
        c["prev"] = (now, m); c["hist"].append(gen)
        prom = srv.get("prometheus")
        if prom:
            if not c["backfilled"]:                                # beim ersten Mal den Verlauf der letzten 5 Minuten nachladen
                c["backfilled"] = True
                try:
                    old = prom_series(prom, f"sum(rate({K['gen']}[1m]))", POLL_S * (HIST - 1), POLL_S)
                    if old: c["hist"].clear(); c["hist"].extend(old[-(HIST - 1):]); c["hist"].append(gen)
                except Exception: pass
            if now - c["t_day"] >= 60:
                c["t_day"] = now
                try: c["day"] = (prom_value(prom, f"sum(increase({K['gen']}[24h]))"), prom_value(prom, f"sum(increase({K['pro']}[24h]))"))
                except Exception: c["day"] = None
        hit = None
        if K.get("hit"):
            q = m.get(K["hit"][1], 0.0); hit = 100.0 * m.get(K["hit"][0], 0.0) / q if q > 0 else None
        return {"up": True, "kind": kind, "model": model, "gen": gen, "pro": pro, "run": m.get(K["run"], 0.0), "wait": m.get(K["wait"], 0.0),
                "kv": 100.0 * m.get(K["kv"], 0.0) if K.get("kv") else None, "hit": hit, "ttft": c.get("ttft"), "hist": list(c["hist"]),
                "tot": (m.get(K["gen"], 0.0), m.get(K["pro"], 0.0)), "day": c.get("day")}


def probe(cfg: dict) -> int:
    """Kommandozeile: sysmon_widget.py --probe  zeigt, welche bekannten KI-Rechner von hier aus antworten (z. B. im Büro prüfen)."""
    nets = local_nets()
    print("Netze dieses Rechners:", ", ".join(str(n) for n in nets) or "keine")
    for srv in cfg["ai_servers"]:
        ai = AiCollector([srv])
        try: st = ai.poll(srv, ai._ctx[0], time.monotonic()); res = "ANTWORTET (" + str(st.get("model") or st["kind"]) + ")"
        except Exception as e: res = "keine Antwort: " + str(e)[:70]
        print(f"- {srv.get('name', '?'):16s} {srv['url']:44s} wird geprüft: {'ja' if in_scope(srv, nets) else 'nein (scope lan, nicht in diesem Netz)'} | {res}")
    return 0


# ── Wetter (Open-Meteo, Warnungen vom DWD über Brightsky) ──────────────────────────────────────
_WEB = urllib.request.build_opener()                     # Internet: mit dem System-Proxy des Systems (z. B. Firmen-Proxy)
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def web_get(url: str, timeout: float = 10.0) -> bytes:
    if not url.lower().startswith("https://"): raise ValueError("nur https")
    with _WEB.open(urllib.request.Request(url, headers={"User-Agent": "Systemlage-Widget"}), timeout=timeout) as r: return r.read(2 << 20)


def wmo(code: int, day: bool = True):
    """Wettercode (WMO) -> (Symbol, Text), wie im Dashboard."""
    if code == 0: return ("clear-day", "Klar") if day else ("clear-night", "Klare Nacht")
    if code in (1, 2):
        t = "Überwiegend klar" if code == 1 else "Teilweise bewölkt"; return ("partly-day" if day else "partly-night", t)
    if code == 3: return "cloud", "Bedeckt"
    if code in (45, 48): return "fog", "Nebel" if code == 45 else "Reifnebel"
    if 51 <= code <= 57: return "rain", "Starker Nieselregen" if code >= 55 else "Nieselregen"
    if 61 <= code <= 67: return "rain", "Starker Regen" if code >= 65 else "Regen" if code >= 63 else "Leichter Regen"
    if 71 <= code <= 77: return "snow", "Starker Schneefall" if code >= 75 else "Schneefall" if code >= 73 else "Leichter Schnee"
    if 80 <= code <= 82: return "rain", "Heftige Schauer" if code == 82 else "Schauer"
    if code in (85, 86): return "snow", "Schneeschauer"
    if code >= 95: return "storm", "Gewitter mit Hagel" if code >= 96 else "Gewitter"
    return "cloud", "Wechselhaft"


def draw_wx(p: QPainter, kind: str, rect: QRectF):
    """Wettersymbol im 64er Raster, Formen und Farben wie die Symbole im Dashboard."""
    p.save(); p.translate(rect.x(), rect.y()); p.scale(rect.width() / 64.0, rect.width() / 64.0)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    CLOUD, SUN, MOON = QColor("#c3cde3"), QColor("#fbbf24"), QColor("#e2e8f0")
    def cloud(dy=0.0, dx=0.0, col=CLOUD):
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        for cx, cy, r in ((24, 40, 9), (35, 33, 12), (46, 41, 8)): p.drawEllipse(QPointF(cx + dx, cy + dy), r, r)
        p.drawRect(QRectF(24 + dx, 39 + dy, 22, 10))
    def lines(segs, col, w):
        p.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.setBrush(Qt.BrushStyle.NoBrush)
        for a, b, c, d in segs: p.drawLine(QPointF(a, b), QPointF(c, d))
    def moon(cx, cy, r, cx2, cy2, r2):
        a = QPainterPath(); a.addEllipse(QPointF(cx, cy), r, r); b = QPainterPath(); b.addEllipse(QPointF(cx2, cy2), r2, r2)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(MOON); p.drawPath(a.subtracted(b))
    rays_small = [(25, 8, 25, 12), (25, 38, 25, 42), (8, 25, 12, 25), (38, 25, 42, 25), (13, 13, 16, 16), (34, 34, 37, 37), (13, 37, 16, 34), (34, 16, 37, 13)]
    if kind == "clear-day":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(SUN); p.drawEllipse(QPointF(32, 32), 12, 12)
        lines([(32, 7, 32, 13), (32, 51, 32, 57), (7, 32, 13, 32), (51, 32, 57, 32), (14.3, 14.3, 18.5, 18.5), (45.5, 45.5, 49.7, 49.7),
               (14.3, 49.7, 18.5, 45.5), (45.5, 18.5, 49.7, 14.3)], SUN, 3.5)
    elif kind == "clear-night": moon(30, 34, 19, 41, 25, 15)
    elif kind == "partly-day":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(SUN); p.drawEllipse(QPointF(25, 25), 9, 9); lines(rays_small, SUN, 3.2); cloud(4, 5)
    elif kind == "partly-night": moon(25, 27, 13, 31, 20, 10); cloud(4, 5)
    elif kind == "fog":
        cloud(-8); lines([(13, 49, 51, 49), (19, 56, 45, 56)], with_alpha(CLOUD, .65), 3.2)
    elif kind == "rain":
        cloud(-8); lines([(25, 48, 22, 57), (36, 48, 33, 57), (47, 48, 44, 57)], QColor("#60a5fa"), 3.2)
    elif kind == "snow":
        cloud(-8); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#bae6fd"))
        for cx, cy, r in ((25, 51, 2.6), (36, 55, 2.6), (47, 51, 2.6), (30, 60, 2.2), (42, 61, 2.2)): p.drawEllipse(QPointF(cx, cy), r, r)
    elif kind == "storm":
        cloud(-8, col=QColor("#94a3b8")); p.setPen(Qt.PenStyle.NoPen); p.setBrush(SUN)
        p.drawPolygon([QPointF(37, 39), QPointF(28, 52), QPointF(35, 52), QPointF(32, 62), QPointF(43, 47), QPointF(36, 47), QPointF(39, 39)])
    else: cloud(-2)
    p.restore()


class WeatherCollector(threading.Thread):
    """Holt die Vorhersage alle 15 Minuten (bei Fehlern nach 2 Minuten erneut). Läuft nur, solange die Karte eingeschaltet ist."""
    REFRESH_S, RETRY_S = 900.0, 120.0

    def __init__(self, loc: dict):
        super().__init__(daemon=True)
        self.loc, self.stop_evt, self.enabled, self.state, self.error = loc, threading.Event(), True, None, None

    def stop(self): self.stop_evt.set()

    def run(self):
        wait = 0.0
        while not self.stop_evt.wait(wait):
            if not self.enabled: wait = 5.0; continue
            try: self.state, self.error, wait = self.fetch(), None, self.REFRESH_S
            except Exception as e: self.error, wait = (str(e) or type(e).__name__)[:80], self.RETRY_S

    def fetch(self) -> dict:
        lat, lon = float(self.loc["lat"]), float(self.loc["lon"])
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": lat, "longitude": lon, "timezone": "Europe/Berlin", "forecast_days": 7,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m,uv_index,precipitation,is_day",
            "hourly": "temperature_2m,weather_code,is_day", "daily": "weather_code,temperature_2m_max,temperature_2m_min"}, safe=",")
        d = json.loads(web_get(url)); c = d["current"]; hr = d["hourly"]
        i0 = next((i for i, t in enumerate(hr["time"]) if t >= c["time"][:13] + ":00"), 0)
        hours = [{"temp": hr["temperature_2m"][i], "code": hr["weather_code"][i], "day": bool(hr["is_day"][i])} for i in range(i0, min(i0 + 25, len(hr["time"])))]
        dy = d["daily"]
        days = [{"date": DT.date.fromisoformat(t), "max": dy["temperature_2m_max"][i], "min": dy["temperature_2m_min"][i], "code": dy["weather_code"][i]} for i, t in enumerate(dy["time"])]
        try: alerts = [a for a in json.loads(web_get(f"https://api.brightsky.dev/alerts?lat={lat}&lon={lon}", 8.0)).get("alerts", []) if a.get("status") == "actual"]
        except Exception: alerts = []
        sev = "crit" if any(a.get("severity") in ("severe", "extreme") for a in alerts) else "warn" if alerts else None
        cur = {"t": c["temperature_2m"], "feel": c["apparent_temperature"], "code": c["weather_code"], "day": bool(c["is_day"]), "rh": c["relative_humidity_2m"],
               "wind": c["wind_speed_10m"], "wdir": c["wind_direction_10m"], "uv": c["uv_index"], "rain": c["precipitation"]}
        return {"cur": cur, "hours": hours, "days": days, "alerts": len(alerts), "sev": sev, "at": time.time()}


# ── Kalender (Outlook per COM, nur lesend) ─────────────────────────────────────────────────────
class _ST(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ushort) for n in ("y", "mo", "dow", "d", "h", "mi", "s", "ms")]


def outlook_stamp(d: DT.datetime) -> str:
    """Datum und Uhrzeit im Format der Windows-Regionseinstellungen: so erwartet Outlook sie in Restrict() (US-Format wäre hier falsch)."""
    st = _ST(d.year, d.month, 0, d.day, d.hour, d.minute, 0, 0); a, b = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
    k = ctypes.windll.kernel32
    k.GetDateFormatW(0x0400, 1, ctypes.byref(st), None, a, 64)      # LOCALE_USER_DEFAULT, DATE_SHORTDATE
    k.GetTimeFormatW(0x0400, 2, ctypes.byref(st), None, b, 64)      # TIME_NOSECONDS
    return f"{a.value} {b.value}"


class CalendarCollector(threading.Thread):
    """Liest die Termine des Standardkalenders im laufenden (klassischen) Outlook, einmal pro Minute. Startet Outlook nie selbst.
    Inhalte werden nur im Arbeitsspeicher gehalten, nichts wird gespeichert oder protokolliert."""
    REFRESH_S = 60.0

    def __init__(self, days: int = 14):
        super().__init__(daemon=True)
        self.days, self.stop_evt, self.enabled, self.state = int(days), threading.Event(), True, None

    def stop(self): self.stop_evt.set()

    def _msg(self, text: str): return {"ok": False, "msg": text, "events": [], "at": time.time()}

    def run(self):
        try:
            import pythoncom, win32com.client
        except ImportError:
            self.state = self._msg("pywin32 fehlt (pip install pywin32)"); return
        pythoncom.CoInitialize()
        app, wait = None, 0.0
        try:
            while not self.stop_evt.wait(wait):
                if not self.enabled: wait = 5.0; continue
                if app is None:
                    try: app = win32com.client.GetActiveObject("Outlook.Application")
                    except Exception:
                        self.state = self._msg("Outlook ist nicht gestartet"); wait = 15.0; continue
                try: self.state = self.read(app); wait = self.REFRESH_S
                except Exception:
                    app = None; wait = 30.0
                    if not (self.state and self.state.get("ok")): self.state = self._msg("Outlook antwortet nicht")
        finally:
            app = None; pythoncom.CoUninitialize()

    def read(self, app) -> dict:
        today = DT.date.today()
        first = DT.datetime.combine(today.replace(day=1), DT.time(0, 0))
        month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
        end = DT.datetime.combine(max(month_end, today + DT.timedelta(days=self.days)), DT.time(23, 59))
        items = app.GetNamespace("MAPI").GetDefaultFolder(9).Items       # 9 = olFolderCalendar
        items.IncludeRecurrences = True; items.Sort("[Start]")
        res = items.Restrict("[Start] <= '%s' AND [End] >= '%s'" % (outlook_stamp(end), outlook_stamp(first)))
        out = []
        for n, it in enumerate(res):
            if n >= 600: break
            try:
                if it.ResponseStatus == 4: continue                       # abgelehnt
                s, e = it.Start, it.End                                   # Ortszeit; die Zeitzonenangabe von pywin32 ist irreführend, deshalb nur die Felder nutzen
                out.append({"subject": str(it.Subject or ""), "location": str(it.Location or ""),
                            "start": DT.datetime(s.year, s.month, s.day, s.hour, s.minute), "end": DT.datetime(e.year, e.month, e.day, e.hour, e.minute),
                            "allday": bool(it.AllDayEvent), "busy": int(it.BusyStatus), "private": int(it.Sensitivity) >= 2})
            except Exception:
                continue
        out.sort(key=lambda x: x["start"])
        return {"ok": True, "events": out, "at": time.time()}


# ── Zeichenbausteine ───────────────────────────────────────────────────────────────────────────
def pick_family() -> str:
    fams = set(QFontDatabase.families())
    for f in ("Inter", "Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI"):
        if f in fams: return f
    return QFont().family()

class Panel(QWidget):
    GAP = 12

    def __init__(self, cfg: dict, col: Collector, ai: AiCollector, wx: WeatherCollector | None = None, cal: CalendarCollector | None = None):
        super().__init__()
        self.cfg, self.col, self.ai, self.wx, self.cal = cfg, col, ai, wx, cal
        self.content_w = float(cfg["width"])
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
        if cfg["bottom"]: flags |= Qt.WindowType.WindowStaysOnBottomHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Systemlage")
        self.family, self._fonts, self.ai_compact = pick_family(), {}, False
        self.rows, self.scale_f, self.content_h, self._sig = [], 1.0, 0.0, None
        self.relayout()
        self.n = 0
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)

    # Schrift: Pixelgröße, Stärke, Buchstabenabstand
    def F(self, px: float, w: int = 400, sp: float = 0.0) -> QFont:
        k = (px, w, sp); f = self._fonts.get(k)
        if f is None:
            f = QFont(self.family); f.setPixelSize(int(round(px)))
            f.setWeight(QFont.Weight.Bold if w >= 700 else QFont.Weight.DemiBold if w >= 600 else QFont.Weight.Medium if w >= 500 else QFont.Weight.Normal)
            if sp: f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, sp)
            self._fonts[k] = f
        return f

    def tw(self, s: str, f: QFont) -> float: return QFontMetricsF(f).horizontalAdvance(s)

    def txt(self, p: QPainter, s: str, x: float, y: float, w: float, h: float, f: QFont, col: QColor, al: int = A_L):
        p.setFont(f); p.setPen(col); p.drawText(QRectF(x, y, w, h), al, s)

    # Layout: Liste von (Schlüssel, x, y, w, h), je nach Abschnitten, Spalten und vorhandenen Daten
    def build_rows(self, snap: dict):
        W, G = self.cfg["width"], self.GAP
        two = int(self.cfg.get("columns", 2)) >= 2
        ys, rows = [0.0, 0.0], []
        for sec in self.cfg["sections"]:
            c = 1 if (two and sec in COL2) else 0
            x0, y = c * (W + G), ys[c]
            if sec == "header": rows.append(("header", x0, y, W, 64)); h = 64
            elif sec == "cpu_ram":
                half = (W - G) / 2; h = 184
                rows += [("cpu", x0, y, half, h), ("ram", x0 + half + G, y, half, h)]
            elif sec == "disks" and snap["disks"]: h = 66 + 42 * len(snap["disks"]); rows.append(("disks", x0, y, W, h))
            elif sec == "net": h = 194; rows.append(("net", x0, y, W, h))
            elif sec == "ai":
                live = [(i, st) for i, st in enumerate(self.ai.state) if st]
                self.ai_compact = sum(1 for _, st in live if st["kind"] != "health") >= 2      # zwei LLM-Karten: knappere Darstellung
                h = 0
                for i, st in live:
                    hh = self.ai_h(st); rows.append((f"ai{i}", x0, y + h, W, hh)); h += hh + G
                if not live and self.cfg["ai_servers"] and not getattr(self.ai, "searching", lambda: False)():      # Netz ohne bekannten KI-Rechner: kleine Hinweiskarte
                    rows.append(("ainone", x0, y, W, 60)); h = 60 + G
                h = max(0, h - G)
            elif sec == "weather" and self.wx is not None:
                h = 272 if self.wx.state else 60; rows.append(("weather", x0, y, W, h))
            elif sec == "calendar" and self.cal is not None:
                h = self.cal_geometry(self.cal.state, DT.datetime.now())[3]; rows.append(("calendar", x0, y, W, h))
            elif sec == "power":
                if snap["battery"]:
                    half = (W - G) / 2
                    rows += [("battery", x0, y, half, 128), ("uptime", x0 + half + G, y, half, 128)]
                else:
                    rows.append(("uptime", x0, y, W, 120))
                h = 128
            elif sec == "procs" and snap["procs"]: h = 92 + 28 * len(snap["procs"]); rows.append(("procs", x0, y, W, h))
            else: continue
            ys[c] = y + h + G
        self.content_w = float(2 * W + G if ys[1] > 0 else W)
        return rows, max(0.0, max(ys) - G)

    def screen_obj(self):
        scr = QGuiApplication.screens()
        s = self.cfg["screen"]
        if isinstance(s, int) and 0 <= s < len(scr): return scr[s]
        return QGuiApplication.primaryScreen()

    def relayout(self):
        snap = self.col.snap
        self.rows, self.content_h = self.build_rows(snap)
        g = self.screen_obj().availableGeometry(); m = self.cfg["margin"]
        self.scale_f = max(0.4, min(1.0, (g.height() - 2 * m) / max(self.content_h, 1), (g.width() - 2 * m) / max(self.content_w, 1)))
        w, h = int(round(self.content_w * self.scale_f)), int(round(self.content_h * self.scale_f))
        if self.wx is not None: self.wx.enabled = "weather" in self.cfg["sections"]
        if self.cal is not None: self.cal.enabled = "calendar" in self.cfg["sections"]
        self.setFixedSize(max(w, 10), max(h, 10))
        x = g.left() + m if "left" in self.cfg["anchor"] else g.right() - w - m + 1
        y = g.top() + m if "top" in self.cfg["anchor"] else g.bottom() - h - m + 1
        self.move(x, y)
        self._sig = tuple((r[0], round(r[1]), round(r[4])) for r in self.rows)

    def tick(self):
        self.n += 1
        rows, _ = self.build_rows(self.col.snap)
        if tuple((r[0], round(r[1]), round(r[4])) for r in rows) != self._sig: self.relayout()
        if self.cfg["bottom"] and self.n % 5 == 0: self.to_bottom()
        self.update()

    def to_bottom(self):
        if sys.platform != "win32": return
        try: ctypes.windll.user32.SetWindowPos(int(self.winId()), 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # HWND_BOTTOM, ohne Aktivieren
        except Exception: pass

    def showEvent(self, e):
        super().showEvent(e)
        if self.cfg["bottom"]: self.to_bottom()

    # Zustände
    def overall(self, s: dict):
        sevs = [sev_of(s["cpu"], 85, 95), sev_of(s["ram_pct"], 80, 92)] + [sev_of(d["pct"], 85, 95) for d in s["disks"]]
        b = s["battery"]
        if b and not b["plugged"]: sevs.append("crit" if b["pct"] <= 10 else "warn" if b["pct"] <= 20 else "ok")
        n = sum(1 for x in sevs if x != "ok"); top = max(sevs, key=lambda x: SEV_ORDER[x])
        return top, n

    # ── Karten und Teile ──
    def card(self, p, x, y, w, h, sev="ok", glow: QColor | None = None):
        rect = QRectF(x, y, w, h); path = QPainterPath(); path.addRoundedRect(rect, CARD_R, CARD_R)
        p.fillPath(path, BG_CARD)
        p.save(); p.setClipPath(path)
        if glow is not None:
            g = QRadialGradient(x, y, 300); g.setColorAt(0, with_alpha(glow, .17)); g.setColorAt(.7, with_alpha(glow, 0)); p.fillRect(rect, g)
        if sev in ("warn", "crit"):
            lg = QLinearGradient(rect.topLeft(), rect.bottomRight()); lg.setColorAt(0, with_alpha(SEV[sev], .09)); lg.setColorAt(.55, with_alpha(SEV[sev], 0))
            p.fillRect(rect, lg)
        p.restore()
        p.setPen(QPen(LINE if sev == "ok" else mix(LINE, SEV[sev], .5), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        p.setPen(rgba(255, 255, 255, .05)); p.drawLine(QPointF(x + CARD_R, y + 1.5), QPointF(x + w - CARD_R, y + 1.5))

    def isq(self, p, x, y, size, hue, icon):
        rect = QRectF(x, y, size, size); r = size * .32
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, QColor.fromHslF(hue / 360, .55, .24)); g.setColorAt(1, QColor.fromHslF(hue / 360, .50, .14))
        p.setBrush(g); p.setPen(QPen(with_alpha(QColor.fromHslF(hue / 360, .60, .42), .45), 1)); p.drawRoundedRect(rect, r, r)
        d = size * .5; draw_icon(p, icon, QRectF(x + (size - d) / 2, y + (size - d) / 2, d, d), QColor.fromHslF(hue / 360, .88, .74))

    def chip(self, p, right, cy, text, sev="plain", dot=False) -> float:
        f = self.F(12.5, 500); w = self.tw(text, f) + 20 + (14 if dot else 0); rect = QRectF(right - w, cy - 11, w, 22)
        col = TEXT2 if sev == "plain" else SEV[sev]
        p.setBrush(SURFACE if sev == "plain" else with_alpha(col, .10))
        p.setPen(QPen(LINE_STRONG if sev == "plain" else mix(LINE, col, .45), 1)); p.drawRoundedRect(rect, 11, 11)
        tx = rect.left() + 10
        if dot:
            p.setBrush(col); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(QPointF(tx + 4, cy), 4, 4); tx += 14
        self.txt(p, text, tx, rect.top(), rect.right() - tx - 10 + 4, 22, f, col, A_L)
        return rect.left()

    def head(self, p, x, y, w, icon, hue, title, chip=None, chip_sev="plain"):
        self.isq(p, x + 16, y + 14, 32, hue, icon)
        self.txt(p, title.upper(), x + 16 + 32 + 10, y + 14, w - 120, 32, self.F(11.5, 600, 1.5), TEXT3, A_L)
        if chip: self.chip(p, x + w - 16, y + 30, chip, chip_sev)

    def bar(self, p, x, y, w, pct, sev, h=8.0):
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(LINE); p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
        if pct <= 0: return
        fw = max(3.0, w * min(pct, 100) / 100); c0, c1 = BAR[sev if sev in BAR else "ok"]
        g = QLinearGradient(x, 0, x + fw, 0); g.setColorAt(0, c0); g.setColorAt(1, c1)
        p.setBrush(g); p.drawRoundedRect(QRectF(x, y, fw, h), h / 2, h / 2)

    def donut(self, p, cx, cy, d, pct, sev, big, small):
        sw = 9.0; r = QRectF(cx - d / 2 + sw / 2, cy - d / 2 + sw / 2, d - sw, d - sw)
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(LINE, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)); p.drawEllipse(r)
        if pct > .4:
            if sev == "ok":
                g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, ACCENT); g.setColorAt(1, ACCENT2); pen = QPen(g, sw)
            else:
                pen = QPen(SEV[sev], sw)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap); p.setPen(pen); p.drawArc(r, 90 * 16, -int(min(pct, 100) / 100 * 360 * 16))
        fb, fs = self.F(26, 700, -.5), self.F(12.5, 500)
        wb, ws = self.tw(big, fb), self.tw(small, fs) + 1; x0 = cx - (wb + ws) / 2
        self.txt(p, big, x0, cy - 20, wb + 2, 40, fb, TEXT, A_L)
        self.txt(p, small, x0 + wb + 1, cy - 20 + 3, ws + 2, 40, fs, TEXT2, A_L)

    def spark(self, p, rect: QRectF, series, colors, vmax):
        p.save(); p.setBrush(Qt.BrushStyle.NoBrush)
        gp = QPen(LINE, 1, Qt.PenStyle.CustomDashLine); gp.setDashPattern([3, 4])
        p.setPen(gp)
        for k in (0.0, .5, 1.0): p.drawLine(QPointF(rect.left(), rect.top() + rect.height() * k), QPointF(rect.right(), rect.top() + rect.height() * k))
        for idx, (s, c) in enumerate(zip(series, colors)):
            if len(s) < 2: continue
            step = rect.width() / (HIST - 1); x0 = rect.right() - step * (len(s) - 1)
            pts = [QPointF(x0 + i * step, rect.bottom() - min(v / vmax, 1.0) * rect.height()) for i, v in enumerate(s)]
            line = QPainterPath(pts[0])
            for q in pts[1:]: line.lineTo(q)
            if idx == 0:
                area = QPainterPath(line); area.lineTo(pts[-1].x(), rect.bottom()); area.lineTo(pts[0].x(), rect.bottom()); area.closeSubpath()
                g = QLinearGradient(0, rect.top(), 0, rect.bottom()); g.setColorAt(0, with_alpha(c, .28)); g.setColorAt(1, with_alpha(c, 0)); p.fillPath(area, g)
            p.setPen(QPen(c, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPath(line)
            if idx == 0:
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(with_alpha(c, .22)); p.drawEllipse(pts[-1], 8, 8); p.setBrush(c); p.drawEllipse(pts[-1], 4.5, 4.5)
        p.restore()

    # ── Abschnitte ──
    def paint_header(self, p, r, s, sev, nbad):
        x, y, w, h = r; self.card(p, x, y, w, h, "ok", glow=SEV[sev])
        logo = QRectF(x + 16, y + 13, 38, 38); g = QLinearGradient(logo.topLeft(), logo.bottomRight()); g.setColorAt(0, QColor("#a9b6ff")); g.setColorAt(1, QColor("#5eead4"))
        p.setBrush(g); p.setPen(Qt.PenStyle.NoPen); p.drawRoundedRect(logo, 12, 12); draw_icon(p, "gauge", QRectF(x + 24, y + 21, 22, 22), INK, 2.1)
        bx = x + 16 + 38 + 12
        self.txt(p, socket.gethostname(), bx, y + 11, 200, 24, self.F(17, 700), TEXT, A_L)
        sites = list(dict.fromkeys(sv["site"] for sv, st in zip(self.cfg["ai_servers"], self.ai.state) if st and sv.get("site")))
        self.txt(p, "Systemlage" + (" · " + " + ".join(sites) if sites else ""), bx, y + 33, 200, 18, self.F(12, 400), TEXT3, A_L)
        t = time.localtime(); fc = self.F(22, 600, .5); clock = time.strftime("%H:%M", t); cw = self.tw(clock, fc) + 2
        self.txt(p, clock, x + w - 16 - cw, y + 8, cw, 28, fc, TEXT, A_R)
        self.txt(p, f"{WD[t.tm_wday]} {t.tm_mday}. {MON[t.tm_mon - 1]}", x + w - 16 - 120, y + 35, 120, 18, self.F(12, 400), TEXT3, A_R)
        label = "in Ordnung" if sev == "ok" else "Störung" if sev == "crit" else f"{nbad} Warnung" + ("en" if nbad != 1 else "")
        self.chip(p, x + w - 16 - cw - 16, y + 22, label, sev if sev != "hint" else "ok", dot=True)

    def paint_gauge(self, p, r, icon, hue, title, pct, sev, chip, caption):
        x, y, w, h = r; self.card(p, x, y, w, h, sev)
        self.head(p, x, y, w, icon, hue, title, chip, "plain")
        self.donut(p, x + w / 2, y + 14 + 32 + 12 + 42, 84, pct, sev, f"{pct:.0f}", "%")
        self.txt(p, caption, x + 8, y + 152, w - 16, 18, self.F(12.5, 400), TEXT3, A_C)

    def paint_disks(self, p, r, s):
        x, y, w, h = r; worst = max((sev_of(d["pct"], 85, 95) for d in s["disks"]), key=lambda v: SEV_ORDER[v]); self.card(p, x, y, w, h, worst)
        self.head(p, x, y, w, "db", 28, "Datenträger")
        yy = y + 60
        for d in s["disks"]:
            sv = sev_of(d["pct"], 85, 95)
            self.txt(p, d["dev"], x + 16, yy, 40, 18, self.F(13.5, 600), TEXT, A_L)
            self.txt(p, f"{fmt_size(d['free'])} frei von {fmt_size(d['total'])}", x + 16 + 34, yy, w - 32 - 80, 18, self.F(12.5, 400), TEXT3, A_L)
            self.txt(p, f"{d['pct']:.0f} %", x + w - 16 - 60, yy, 60, 18, self.F(13.5, 600), SEV[sv] if sv != "ok" else TEXT, A_R)
            self.bar(p, x + 16, yy + 24, w - 32, d["pct"], sv); yy += 42

    def paint_net(self, p, r, s):
        x, y, w, h = r; self.card(p, x, y, w, h)
        self.head(p, x, y, w, "net", 190, "Netzwerk", s["iface"] or "nicht verbunden")
        half = (w - 32) / 2
        for i, (lab, val, col) in enumerate((("↓ Download", s["rx"], ACCENT), ("↑ Upload", s["tx"], ACCENT2))):
            cx = x + 16 + i * half
            self.txt(p, lab.upper(), cx, y + 56, half, 14, self.F(11.5, 600, 1.2), TEXT3, A_L)
            self.txt(p, fmt_rate(val), cx, y + 70, half, 32, self.F(24, 700, -.5), col, A_L)
        hist = max(max(s["rx_hist"] or [0]), max(s["tx_hist"] or [0]), 100 * 1024)
        self.spark(p, QRectF(x + 20, y + 112, w - 40, 46), [s["rx_hist"], s["tx_hist"]], [ACCENT, ACCENT2], hist)
        self.txt(p, f"letzte {HIST} s · Spitze {fmt_rate(max(s['rx_hist'] + s['tx_hist'] or [0]))}", x + 16, y + 164, w - 32, 16, self.F(12, 400), TEXT3, A_L)
        self.txt(p, f"seit Start ↓ {fmt_size(s['rx_tot'])} · ↑ {fmt_size(s['tx_tot'])}", x + 16, y + 164, w - 32, 16, self.F(12, 400), TEXT3, A_R)

    def paint_battery(self, p, r, s):
        x, y, w, h = r; b = s["battery"]; sv = "ok" if b["plugged"] else ("crit" if b["pct"] <= 10 else "warn" if b["pct"] <= 20 else "ok")
        self.card(p, x, y, w, h, sv)
        self.head(p, x, y, w, "battery", 140, "Akku", "Netzbetrieb" if b["plugged"] else "Akku", "ok" if b["plugged"] else "plain")
        fb = self.F(30, 700, -.8); big = f"{b['pct']:.0f}"; wb = self.tw(big, fb)
        self.txt(p, big, x + 16, y + 50, wb + 2, 36, fb, TEXT, A_L); self.txt(p, "%", x + 16 + wb + 2, y + 53, 30, 36, self.F(14, 500), TEXT2, A_L)
        self.bar(p, x + 16, y + 92, w - 32, b["pct"], "crit" if sv == "crit" else "warn" if sv == "warn" else "ok")
        left = b["left"]
        cap = ("voll geladen" if b["pct"] >= 99 else "wird geladen") if b["plugged"] else (f"noch {fmt_dur(left)}" if left and left > 0 else "Restlaufzeit unbekannt")
        self.txt(p, cap, x + 16, y + 104, w - 32, 16, self.F(12.5, 400), TEXT3, A_L)

    def paint_uptime(self, p, r, s):
        x, y, w, h = r; self.card(p, x, y, w, h)
        self.head(p, x, y, w, "clock", 250, "Laufzeit")
        up = time.time() - s["boot"]; self.txt(p, fmt_dur(up), x + 16, y + 50, w - 32, 36, self.F(26, 700, -.6), TEXT, A_L)
        self.txt(p, "seit " + time.strftime("%d.%m., %H:%M Uhr", time.localtime(s["boot"])), x + 16, y + 92, w - 32, 16, self.F(12.5, 400), TEXT3, A_L)

    def paint_procs(self, p, r, s):
        x, y, w, h = r; self.card(p, x, y, w, h)
        self.head(p, x, y, w, "list", 268, "Top-Prozesse", "nach CPU")
        fh = self.F(11, 600, 1.3); ry = y + 56
        rr = x + w - 16; cpu_x = rr - 74 - 14 - 60           # RAM-Spalte rechts (74 breit), davor 14 Abstand, davor die CPU-Spalte (60 breit)
        self.txt(p, "PROZESS", x + 16, ry, 120, 16, fh, TEXT3, A_L); self.txt(p, "CPU", cpu_x, ry, 60, 16, fh, TEXT3, A_R); self.txt(p, "RAM", rr - 74, ry, 74, 16, fh, TEXT3, A_R)
        yy = ry + 22
        for i, pr in enumerate(s["procs"]):
            if i: p.setPen(LINE); p.drawLine(QPointF(x + 16, yy), QPointF(x + w - 16, yy))
            sv = "crit" if pr["cpu"] >= 60 else "warn" if pr["cpu"] >= 30 else "ok"
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(SEV[sv]); p.drawEllipse(QPointF(x + 20, yy + 14), 4, 4)
            f = self.F(13.5, 500); avail = cpu_x - (x + 34) - 18
            name = QFontMetricsF(f).elidedText(pr["name"], Qt.TextElideMode.ElideRight, avail); self.txt(p, name, x + 34, yy, avail, 28, f, TEXT, A_L)
            if pr["n"] > 1: self.txt(p, f"×{pr['n']}", x + 34 + self.tw(name, f) + 6, yy, 40, 28, self.F(12, 400), TEXT3, A_L)
            self.txt(p, f"{de(pr['cpu'])} %", cpu_x, yy, 60, 28, self.F(13.5, 600), SEV[sv] if sv != "ok" else TEXT, A_R)
            self.txt(p, fmt_size(pr["mem"]), rr - 74, yy, 74, 28, self.F(13, 400), TEXT2, A_R); yy += 28

    def ai_h(self, st) -> int:
        if st["kind"] == "health": return 60
        if self.ai_compact: return 148
        return 232 if st["kv"] is not None else 194

    def paint_ai(self, p, r, st, srv):
        x, y, w, h = r
        title = srv.get("name", "KI-Server") + (" · " + srv["site"] if srv.get("site") else "")
        if st["kind"] == "health":                                          # Rechner ist da, bietet aber keine LLM-Werte an
            self.card(p, x, y, w, h); self.head(p, x, y, w, "sparkles", 150, title, st["label"], "ok"); return
        kv = st["kv"]; kv_sev = sev_of(kv, 80, 92) if kv is not None else "ok"
        sev = "warn" if (st["wait"] >= 3 and kv_sev == "ok") else kv_sev
        busy = st["run"] > 0 or st["wait"] > 0 or st["gen"] > .5
        self.card(p, x, y, w, h, sev)
        chip, csev = (f"{st['wait']:.0f} wartend", "warn") if st["wait"] > 0 else (("aktiv", "ok") if busy else ("Leerlauf", "plain"))
        self.head(p, x, y, w, "sparkles", 165, title, chip, csev)
        cw = (w - 32) / 4; fl, fv, fu = self.F(11.5, 600, 1.2), self.F(24, 700, -.5), self.F(12, 500)
        cols = [("Ausgabe", de(st["gen"], 1 if st["gen"] < 100 else 0), "Tok/s", ACCENT2), ("Prompt", f"{st['pro']:.0f}", "Tok/s", ACCENT),
                ("Läuft", f"{st['run']:.0f}", "", TEXT), ("Wartet", f"{st['wait']:.0f}", "", WARN if st["wait"] > 0 else TEXT)]
        for i, (lab, val, unit, col) in enumerate(cols):
            cx = x + 16 + i * cw; wv = self.tw(val, fv)
            self.txt(p, lab.upper(), cx, y + 54, cw, 14, fl, TEXT3, A_L); self.txt(p, val, cx, y + 68, wv + 2, 32, fv, col, A_L)
            if unit: self.txt(p, unit, cx + wv + 4, y + 72, cw - wv - 4, 32, fu, TEXT3, A_L)
        fc = self.F(12, 400); pct = lambda v: de(v, 1) if v < 10 else format(v, ".0f")
        ttft = f"1. Token nach {de(st['ttft'], 2 if st['ttft'] < 1 else 1)} s" if st["ttft"] is not None else None
        if self.ai_compact:                                                 # zwei Rechner gleichzeitig: ohne Verlauf, eine Zeile Kennzahlen
            parts = ([f"KV-Cache {pct(kv)} %"] if kv is not None else []) + ([f"Prefix-Treffer {st['hit']:.0f} %"] if st["hit"] is not None else []) + ([ttft] if ttft else [])
            if parts: self.txt(p, " · ".join(parts), x + 16, y + 104, w - 32, 16, fc, TEXT3, A_L)
            fy = y + 124
        else:
            hist = st["hist"]; peak = max(hist or [0.0])
            self.spark(p, QRectF(x + 20, y + 106, w - 40, 36), [hist], [ACCENT2], max(peak * 1.15, 10.0))
            self.txt(p, f"letzte 5 Min. · Spitze {pct(peak)} Tok/s", x + 16, y + 146, w - 32, 14, fc, TEXT3, A_L)
            if ttft: self.txt(p, ttft, x + 16, y + 146, w - 32, 14, fc, TEXT3, A_R)
            if kv is not None:
                self.txt(p, "KV-Cache", x + 16, y + 168, 80, 18, self.F(13, 500), TEXT2, A_L)
                if st["hit"] is not None: self.txt(p, f"Prefix-Treffer {st['hit']:.0f} %", x + 16 + 76, y + 168, 200, 18, fc, TEXT3, A_L)
                self.txt(p, f"{pct(kv)} %", x + w - 16 - 60, y + 168, 60, 18, self.F(13.5, 600), SEV[kv_sev] if kv_sev != "ok" else TEXT, A_R)
                self.bar(p, x + 16, y + 190, w - 32, kv, kv_sev); fy = y + 206
            else:
                fy = y + 168
        day = st["day"]
        tot = (f"24 h: {fmt_tok(day[0])} Ausgabe · {fmt_tok(day[1])} Prompt" if day and None not in day
               else f"seit Start: {fmt_tok(st['tot'][0])} Ausgabe · {fmt_tok(st['tot'][1])} Prompt")
        self.txt(p, tot, x + w - 16 - 250, fy, 250, 16, fc, TEXT3, A_R)
        model = QFontMetricsF(fc).elidedText(st["model"] or "", Qt.TextElideMode.ElideMiddle, max(20.0, w - 32 - self.tw(tot, fc) - 14))
        self.txt(p, model, x + 16, fy, w - 32, 16, fc, TEXT3, A_L)

    def paint_weather(self, p, r):
        x, y, w, h = r; loc = self.cfg["weather"]; st = self.wx.state if self.wx else None
        title = f"Wetter · {loc.get('name', '')}"
        if not st:
            self.card(p, x, y, w, h); err = self.wx.error if self.wx else None
            self.head(p, x, y, w, "cloud", 200, title, "keine Wetterdaten" if err else "lädt …", "warn" if err else "plain"); return
        c = st["cur"]; kind, desc = wmo(c["code"], c["day"]); sev = st["sev"] or "ok"
        self.card(p, x, y, w, h, sev)
        chip = f"{st['alerts']} DWD-Warnung" + ("en" if st["alerts"] > 1 else "") if st["alerts"] else None
        self.head(p, x, y, w, "cloud", 200, title, chip, st["sev"] or "plain")
        draw_wx(p, kind, QRectF(x + 16, y + 54, 62, 62))
        fb, fu = self.F(46, 400, -1.5), self.F(20, 400); t = f"{c['t']:.0f}"; wt = self.tw(t, fb)
        self.txt(p, t, x + 90, y + 56, wt + 4, 56, fb, TEXT, A_L); self.txt(p, "°C", x + 90 + wt + 3, y + 62, 40, 30, fu, TEXT2, A_L)
        hs = [hh["temp"] for hh in st["hours"][:25]]
        if len(hs) >= 2:                                                       # Temperaturverlauf der nächsten 24 Stunden
            sx, sy, sw_, sh = x + w - 16 - 176, y + 60, 176.0, 36.0; mn, mx = min(hs), max(hs); rng = (mx - mn) or 1.0
            pts = [QPointF(sx + i * sw_ / (len(hs) - 1), sy + sh - (v - mn) / rng * sh) for i, v in enumerate(hs)]
            area = QPainterPath(); area.moveTo(sx, sy + sh)
            for pt in pts: area.lineTo(pt)
            area.lineTo(sx + sw_, sy + sh); area.closeSubpath()
            g = QLinearGradient(0, sy, 0, sy + sh); g.setColorAt(0, with_alpha(ACCENT, .28)); g.setColorAt(1, with_alpha(ACCENT, 0)); p.fillPath(area, g)
            line = QPainterPath(); line.moveTo(pts[0])
            for pt in pts[1:]: line.lineTo(pt)
            p.setPen(QPen(ACCENT, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(line)
            self.txt(p, f"24 Std. · {mn:.0f}° bis {mx:.0f}°", sx, sy + sh + 4, sw_, 16, self.F(11.5, 400), TEXT3, A_R)
        self.txt(p, f"{desc} · gefühlt {c['feel']:.0f}°", x + 16, y + 118, w - 32, 20, self.F(13.5, 400), TEXT2, A_L)
        p.setPen(QPen(LINE, 1)); p.drawLine(QPointF(x + 16, y + 146), QPointF(x + w - 16, y + 146))
        wd = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"][int(round(c["wdir"] / 45)) % 8]
        stats = [("Wind", f"{c['wind']:.0f} km/h {wd}"), ("Luftfeuchte", f"{c['rh']:.0f} %"), ("Niederschlag", f"{de(c['rain'])} mm"), ("UV-Index", de(c["uv"]))]
        cw = (w - 32) / 4
        for i, (lab, val) in enumerate(stats):
            self.txt(p, lab, x + 16 + i * cw, y + 152, cw, 16, self.F(11.5, 400), TEXT3, A_L); self.txt(p, val, x + 16 + i * cw, y + 168, cw, 20, self.F(13.5, 600), TEXT, A_L)
        p.setPen(QPen(LINE, 1)); p.drawLine(QPointF(x + 16, y + 196), QPointF(x + w - 16, y + 196))
        today = DT.date.today(); dw = (w - 32) / 5
        for i, d in enumerate(st["days"][:5]):
            cx = x + 16 + i * dw + dw / 2
            self.txt(p, "Heute" if d["date"] == today else WD[d["date"].weekday()], cx - dw / 2, y + 203, dw, 14, self.F(11.5, 500), TEXT3, A_C)
            draw_wx(p, wmo(d["code"], True)[0], QRectF(cx - 13, y + 219, 26, 26))
            self.txt(p, f"{d['max']:.0f}°", cx - 38, y + 247, 36, 16, self.F(13, 600), TEXT, A_R); self.txt(p, f"{d['min']:.0f}°", cx + 2, y + 247, 36, 16, self.F(13, 400), TEXT3, A_L)

    # Kalender: Monatsübersicht mit Terminpunkten; darunter die heutigen Termine einzeln und die Folgetage als Zusammenfassung
    MAX_EV, MAX_DAYS, ROW = 6, 4, 28

    def cal_geometry(self, cs, now: DT.datetime):
        today = now.date(); weeks = calendar.monthcalendar(today.year, today.month); items = []
        days = int(self.cfg["calendar"].get("days", 14))
        if cs and cs.get("ok"):
            horizon = today + DT.timedelta(days=days); by = {}
            for e in cs["events"]:
                if e["end"] > now and e["start"].date() <= horizon: by.setdefault(max(e["start"].date(), today), []).append(e)
            for d in by: by[d].sort(key=lambda e: (not e["allday"], e["start"]))
            if not by:
                items.append(("msg", f"Keine Termine in den nächsten {days} Tagen"))
            else:
                t = by.pop(today, []); items.append(("day", today))
                if t:
                    items += [("ev", e) for e in t[:self.MAX_EV]]
                    if len(t) > self.MAX_EV: items.append(("more", f"+ {len(t) - self.MAX_EV} weitere heute"))
                else:
                    items.append(("msg", "Keine weiteren Termine heute"))
                nxt = sorted(by)
                if nxt:
                    items.append(("sub", "Danach"))
                    items += [("sum", (d, by[d])) for d in nxt[:self.MAX_DAYS]]
                    if len(nxt) > self.MAX_DAYS: items.append(("more", f"+ {len(nxt) - self.MAX_DAYS} weitere Tage mit Terminen"))
        else:
            items.append(("msg", (cs or {}).get("msg") or "Termine werden geladen …"))
        grid_h = 22 + 18 + self.ROW * len(weeks)
        hh = {"day": 20, "ev": 30, "sub": 26, "sum": 24}
        ah = sum(hh.get(k, 24) for k, _ in items)
        return weeks, grid_h, items, 54 + grid_h + 12 + ah + 12

    def paint_calendar(self, p, r):
        x, y, w, h = r; cs = self.cal.state if self.cal else None; now = DT.datetime.now(); today = now.date()
        weeks, grid_h, items, _ = self.cal_geometry(cs, now); ok = bool(cs and cs.get("ok"))
        self.card(p, x, y, w, h)
        self.head(p, x, y, w, "calendar", 28, "Kalender · Outlook", f"{WD[today.weekday()]} {today.day}. {MON[today.month - 1]}" if ok or not cs else "Outlook aus", "plain" if ok or not cs else "warn")
        counts = {}
        for e in (cs["events"] if ok else []):                                     # Tage mit Terminen (mehrtägige an jedem Tag)
            d, last = e["start"].date(), (e["end"] - DT.timedelta(seconds=1)).date() if e["end"] > e["start"] else e["start"].date()
            for _ in range(31):
                if d > last: break
                counts[d] = counts.get(d, 0) + 1; d += DT.timedelta(days=1)
        gx, gy, cw = x + 16, y + 54, (w - 32) / 7
        self.txt(p, f"{MONTHS[today.month - 1]} {today.year}", gx, gy, 240, 22, self.F(14.5, 600), TEXT, A_L)
        self.txt(p, f"KW {today.isocalendar()[1]}", gx + w - 32 - 100, gy, 100, 22, self.F(12, 500), TEXT3, A_R)
        for i, nm in enumerate(("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")):
            self.txt(p, nm, gx + i * cw, gy + 24, cw, 16, self.F(11, 600, .6), TEXT3, A_C)
        ry = gy + 44; fd = self.F(13, 500); ft = self.F(13, 700)
        for wi, week in enumerate(weeks):
            for di, d in enumerate(week):
                if d == 0: continue
                cx, cy = gx + di * cw + cw / 2, ry + wi * self.ROW + 10; date = DT.date(today.year, today.month, d)
                if date == today:
                    p.setPen(Qt.PenStyle.NoPen); p.setBrush(ACCENT); p.drawEllipse(QPointF(cx, cy), 11, 11)
                    self.txt(p, str(d), cx - 14, cy - 11, 28, 22, ft, INK, A_C)
                else:
                    self.txt(p, str(d), cx - 14, cy - 11, 28, 22, fd, TEXT2 if di < 5 else TEXT3, A_C)
                n = min(counts.get(date, 0), 3)
                if n:
                    p.setPen(Qt.PenStyle.NoPen); p.setBrush(ACCENT2)
                    for k in range(n): p.drawEllipse(QPointF(cx + (k - (n - 1) / 2) * 5.5, cy + 15.5), 1.7, 1.7)
        ay = ry + self.ROW * len(weeks) + 6
        p.setPen(QPen(LINE, 1)); p.drawLine(QPointF(x + 16, ay), QPointF(x + w - 16, ay)); ay += 6
        cal_cfg = self.cfg["calendar"]; fm = QFontMetricsF(self.F(13.5, 500)); ftime = self.F(12.5, 600)
        for kind, v in items:
            if kind == "day":
                self.txt(p, f"HEUTE · {WD[v.weekday()]} {v.day}. {MON[v.month - 1]}".upper(), x + 16, ay, w - 32, 20, self.F(11, 600, 1.1), TEXT3, A_L); ay += 20
            elif kind == "sub":
                self.txt(p, v.upper(), x + 16, ay + 6, w - 32, 20, self.F(11, 600, 1.1), TEXT3, A_L); ay += 26
            elif kind == "ev":
                run = v["start"] <= now < v["end"] and not v["allday"]
                col = ACCENT2 if run else WARN if v["busy"] == 1 else ACCENT if v["busy"] in (2, 3) else TEXT3
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(col); p.drawRoundedRect(QRectF(x + 16, ay + 5, 3, 20), 1.5, 1.5)
                tm = "ganztägig" if v["allday"] else f"{v['start']:%H:%M}–{v['end']:%H:%M}"
                if v["allday"] and (v["end"] - v["start"]).days > 1: tm = f"{(v['end'] - v['start']).days} Tage"
                self.txt(p, tm, x + 26, ay, 96, 30, ftime, TEXT2 if not run else ACCENT2, A_L)
                title = (v["subject"] or "(ohne Betreff)") if cal_cfg.get("show_titles", True) and not v["private"] else ("Privater Termin" if v["private"] else "Termin")
                tw_max = w - 16 - 124 - (44 if run else 0)
                self.txt(p, fm.elidedText(title, Qt.TextElideMode.ElideRight, tw_max), x + 124, ay, tw_max, 30, self.F(13.5, 500), TEXT, A_L)
                if run: self.txt(p, "jetzt", x + w - 16 - 40, ay, 40, 30, self.F(12, 600), ACCENT2, A_R)
                ay += 30
            elif kind == "sum":                                              # Folgetag: Anzahl und erster Termin
                d, evs = v; timed = [e for e in evs if not e["allday"]]
                lab = "Morgen" if d == today + DT.timedelta(days=1) else f"{WD[d.weekday()]} {d.day}. {MON[d.month - 1]}"
                info = f"{len(evs)} Termin" + ("e" if len(evs) != 1 else "") + (f" · ab {timed[0]['start']:%H:%M}" if timed else "")
                self.txt(p, lab, x + 16, ay, 130, 24, self.F(13, 600), TEXT2, A_L); self.txt(p, info, x + 140, ay, w - 156, 24, self.F(12.5, 400), TEXT3, A_R); ay += 24
            else:
                self.txt(p, v, x + 16, ay, w - 32, 24, self.F(12.5, 400), TEXT3, A_L); ay += 24

    # ── Zeichnen ──
    def paintEvent(self, _):
        s = self.col.snap; sev, nbad = self.overall(s)
        p = QPainter(self); p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(self.scale_f, self.scale_f)
        for key, x, y, w, h in self.rows:
            r = (x, y, w, h); p.save()
            if key == "header": self.paint_header(p, r, s, sev, nbad)
            elif key == "cpu":
                fr = f"{de(s['freq'] / 1000)} GHz" if s["freq"] else None
                self.paint_gauge(p, r, "cpu", 214, "CPU", s["cpu"], sev_of(s["cpu"], 85, 95), fr, f"{s['cores']} Kerne · {s['threads']} Threads")
            elif key == "ram":
                self.paint_gauge(p, r, "ram", 165, "RAM", s["ram_pct"], sev_of(s["ram_pct"], 80, 92), f"{fmt_size(s['ram_free'])} frei",
                                 f"{fmt_size(s['ram_used'])} von {fmt_size(s['ram_total'])}")
            elif key == "disks": self.paint_disks(p, r, s)
            elif key == "net": self.paint_net(p, r, s)
            elif key == "weather": self.paint_weather(p, r)
            elif key == "calendar": self.paint_calendar(p, r)
            elif key == "ainone":
                self.card(p, r[0], r[1], r[2], r[3]); self.head(p, r[0], r[1], r[2], "sparkles", 215, "KI-Rechner", "kein bekannter im Netz")
            elif key.startswith("ai"):
                i = int(key[2:]); st = self.ai.state[i] if i < len(self.ai.state) else None
                if st: self.paint_ai(p, r, st, self.cfg["ai_servers"][i])
            elif key == "battery": self.paint_battery(p, r, s)
            elif key == "uptime": self.paint_uptime(p, r, s)
            elif key == "procs": self.paint_procs(p, r, s)
            p.restore()
        p.end()

    # ── Bedienung ──
    def save_cfg(self):
        try: CONFIG.write_text(json.dumps(self.cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception: pass

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.setStyleSheet("QMenu{background:#0e1321;color:#eef1f8;border:1px solid #2a3145;border-radius:10px;padding:6px;font-size:13px}"
                        "QMenu::item{padding:6px 22px 6px 14px;border-radius:6px}QMenu::item:selected{background:#1d2540}"
                        "QMenu::separator{height:1px;background:#222a3f;margin:5px 8px}")
        pm = m.addMenu("Position")
        for key, lab in (("top-left", "Oben links"), ("top-right", "Oben rechts"), ("bottom-left", "Unten links"), ("bottom-right", "Unten rechts")):
            a = pm.addAction(lab); a.setCheckable(True); a.setChecked(self.cfg["anchor"] == key); a.triggered.connect(lambda _=False, k=key: self.set_cfg("anchor", k))
        sm = m.addMenu("Bildschirm")
        for i, sc in enumerate(QGuiApplication.screens()):
            g = sc.geometry(); a = sm.addAction(f"{i + 1}: {sc.name().lstrip(chr(92) + '.')}  ({g.width()}×{g.height()})")
            a.setCheckable(True); a.setChecked(self.screen_obj() is sc); a.triggered.connect(lambda _=False, k=i: self.set_cfg("screen", k))
        cm = m.addMenu("Spalten")
        for n, lab in ((1, "Eine Spalte"), (2, "Zwei Spalten")):
            a = cm.addAction(lab); a.setCheckable(True); a.setChecked(int(self.cfg.get("columns", 2)) == n); a.triggered.connect(lambda _=False, k=n: self.set_cfg("columns", k))
        am = m.addMenu("Abschnitte")
        for key, lab in ALL_SECTIONS:
            a = am.addAction(lab); a.setCheckable(True); a.setChecked(key in self.cfg["sections"]); a.triggered.connect(lambda _=False, k=key: self.toggle_section(k))
        m.addSeparator(); m.addAction("Beenden").triggered.connect(QApplication.quit)
        m.exec(e.globalPos())

    def set_cfg(self, k, v): self.cfg[k] = v; self.save_cfg(); self.relayout(); self.update()
    def toggle_section(self, k):
        secs = [s for s, _ in ALL_SECTIONS if (s in self.cfg["sections"]) != (s == k)]
        self.cfg["sections"] = secs; self.save_cfg(); self.relayout(); self.update()

    def snapshot(self, path: str):
        pm = self.grab(); dpr = pm.devicePixelRatio(); pad = int(round(40 * dpr))             # auf einem Wallpaper-ähnlichen Verlauf, damit die Transparenz sichtbar ist
        bg = QImage(pm.width() + 2 * pad, pm.height() + 2 * pad, QImage.Format.Format_ARGB32); bg.setDevicePixelRatio(dpr)
        q = QPainter(bg); g = QLinearGradient(0, 0, bg.width() / dpr, bg.height() / dpr); g.setColorAt(0, QColor("#2a3558")); g.setColorAt(1, QColor("#0e1424"))
        q.fillRect(QRectF(0, 0, bg.width() / dpr, bg.height() / dpr), g); q.drawPixmap(QPointF(40, 40), pm); q.end(); bg.save(path)


def load_cfg() -> dict:
    cfg, loaded = dict(DEFAULTS), {}
    try: loaded = json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception: pass
    cfg.update(loaded)
    for k in ("weather", "calendar"): cfg[k] = {**DEFAULTS[k], **(loaded.get(k) or {})}
    if "sections" in loaded and loaded.get("sections_v", 1) < 2:         # ältere config.json: Wetter und Kalender ergänzen
        cfg["sections"] = [s for s, _ in ALL_SECTIONS if s in loaded["sections"] or s in ("weather", "calendar")]; cfg["sections_v"] = 2
    if "ai_servers" not in loaded and "sections" in loaded:      # ältere config.json: KI-Karte ergänzen
        cfg["sections"] = [s for s, _ in ALL_SECTIONS if s in cfg["sections"] or s == "ai"]
    return cfg


LOG = HERE / "sysmon_widget.log"


def log(msg: str):
    """Kleines Startprotokoll (pythonw hat keine Konsole): zeigt, ob und wann Windows das Widget startet und warum es endet."""
    try:
        if LOG.exists() and LOG.stat().st_size > 100_000: LOG.write_text("", encoding="utf-8")
        with LOG.open("a", encoding="utf-8") as f: f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} PID {os.getpid()} {msg}\n")
    except Exception:
        pass


def _crash(kind, val, tb):
    import traceback
    log("ABSTURZ: " + "".join(traceback.format_exception(kind, val, tb)).strip().replace("\n", "\n    "))


def main():
    args = sys.argv[1:]; snap_path = args[args.index("--snapshot") + 1] if "--snapshot" in args else None
    if "--probe" in args: return probe(load_cfg())
    if not snap_path: sys.excepthook = _crash; log(f"Start (Eltern-PID {os.getppid()})")
    app = QApplication(sys.argv)
    lock = QLockFile(str(Path(tempfile.gettempdir()) / ("sysmon_widget_snap.lock" if snap_path else "sysmon_widget.lock")))
    if not lock.tryLock(100):                               # läuft schon
        if not snap_path: log("laeuft schon - beendet")
        return 0
    col = Collector(); col.start()
    cfg = load_cfg(); ai = AiCollector(cfg["ai_servers"]); ai.start()
    wx = WeatherCollector(cfg["weather"]); wx.start()
    cal = CalendarCollector(cfg["calendar"].get("days", 14)); cal.start()
    w = Panel(cfg, col, ai, wx, cal); w.show()
    if snap_path:
        delay = int(args[args.index("--delay") + 1]) if "--delay" in args else 5200          # ms bis zum Prüfbild (Kalender braucht beim ersten Lesen ein paar Sekunden)
        QTimer.singleShot(delay, lambda: (w.relayout(), w.update(), QTimer.singleShot(400, lambda: (w.snapshot(snap_path), app.quit()))))
    if not snap_path: log(f"Widget sichtbar ({w.width()}x{w.height()} px logisch)")
    rc = app.exec(); col.stop(); ai.stop(); wx.stop(); cal.stop(); lock.unlock()
    if not snap_path: log(f"Ende (Code {rc})")
    return rc


if __name__ == "__main__":
    sys.exit(main())
