"""Lebender Hintergrund „Horizont“ – eine Webseite (WebGL) hinter den Desktop-Symbolen, gespeist mit den Daten des Systemlage-Widgets.

  livewall.py                 Hintergrund auf dem Hauptbildschirm einbetten (Standard)
  livewall.py --monitor all   auf allen Bildschirmen
  livewall.py --serve [8765]  nur Entwicklungsserver auf 127.0.0.1 (Seite + /state.json), zum Gestalten im Browser
  livewall.py --snapshot x.png [--delay ms]   Seite ohne Einbettung in ein Bild rendern (Prüfbild)

Beenden: das Fenster im Desktop hat kein Menü; `Hintergrund beenden.cmd` (oder Prozess beenden). Danach ist wieder das normale Hintergrundbild zu sehen.
"""
from __future__ import annotations
import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
LOG = HERE / "livewall.log"
u32 = ctypes.windll.user32


def log(msg: str):
    try:
        if LOG.exists() and LOG.stat().st_size > 100_000: LOG.write_text("", encoding="utf-8")
        with LOG.open("a", encoding="utf-8") as f: f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} PID {os.getpid()} {msg}\n")
    except Exception:
        pass


# ── Entwicklungsserver ─────────────────────────────────────────────────────────────────────────
def serve(port: int, sources) -> int:
    ok_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}           # schützt vor „DNS-Rebinding“ (fremde Seiten dürfen den Zustand nicht lesen)
    types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            if self.headers.get("Host", "") not in ok_hosts: self.send_error(403); return
            path = self.path.split("?")[0]
            if path == "/state.json":
                body = json.dumps(sources.build() if sources else {"t": time.time(), "sys": None}).encode(); ctype = "application/json"
            else:
                f = (WEB / ("index.html" if path in ("", "/") else path.lstrip("/"))).resolve()
                if WEB.resolve() not in f.parents and f != WEB.resolve() / "index.html" or not f.is_file(): self.send_error(404); return
                body, ctype = f.read_bytes(), types.get(f.suffix, "application/octet-stream")
            self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"Entwicklungsserver: http://127.0.0.1:{port}/   (Strg+C beendet)")
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    return 0


# ── Desktop-Einbettung (Windows 11 ab 24H2: Symbolebene und Hintergrund sind Kinder von „Progman“) ─────────
def _cls(h) -> str:
    b = ctypes.create_unicode_buffer(256); u32.GetClassNameW(h, b, 256); return b.value


def desktop_anchor(spawn: bool = False):
    """(Elternfenster, Fenster, hinter dem eingefügt wird) – direkt hinter die Symbolebene, aber vor das Hintergrundbild.
    spawn=True fordert (nur beim Start nötig) die Hintergrundebene an; ständig wiederholt soll das nicht geschehen."""
    prog = u32.FindWindowW("Progman", None)
    if spawn:
        res = wt.DWORD()
        u32.SendMessageTimeoutW(prog, 0x052C, 0xD, 0x1, 0, 1000, ctypes.byref(res))   # erzeugt die Hintergrundebene
    dv = u32.FindWindowExW(prog, None, "SHELLDLL_DefView", None)
    if dv: return prog, dv                                                            # neue Struktur
    found = []                                                                        # alte Struktur: WorkerW hinter dem mit der Symbolebene
    EP = ctypes.WINFUNCTYPE(ctypes.c_int, wt.HWND, wt.LPARAM)

    def cb(h, _):
        if u32.FindWindowExW(h, None, "SHELLDLL_DefView", None):
            w = u32.FindWindowExW(None, h, "WorkerW", None)
            if w: found.append(w)
        return 1
    u32.EnumWindows(EP(cb), 0)
    return (found[0], 1) if found else (prog, 0)                                      # (…, 0): Desktop noch nicht fertig aufgebaut


def wait_desktop(timeout: float = 120.0):
    """Beim Anmelden ist der Desktop anfangs oft noch nicht fertig (keine Symbolebene): bis zu zwei Minuten darauf warten."""
    t0 = time.time(); a = desktop_anchor(spawn=True)
    while not a[1] and time.time() - t0 < timeout:
        time.sleep(1.0); a = desktop_anchor(spawn=True)
    return a


def on_target(hwnd: int, rect: tuple, tol: int = 2) -> bool:
    """Liegt das Fenster (Bildschirmkoordinaten) wirklich auf dem Bildschirm? Ändert sich die Anordnung der Bildschirme, verschiebt sich der Ursprung
    der Desktop-Fläche, und ein als Kind eingehängtes Fenster rutscht samt seiner alten relativen Position mit (so war das Bild um 1476 px versetzt)."""
    r = wt.RECT()
    if not u32.GetWindowRect(hwnd, ctypes.byref(r)): return True
    return all(abs(a - b) <= tol for a, b in zip((r.left, r.top, r.right - r.left, r.bottom - r.top), rect[:4]))


def keep_behind_icons(hwnd: int, anchor) -> bool:
    """Windows baut die Hintergrundebene (WorkerW) gelegentlich neu auf (Hintergrundwechsel, Anzeige- oder Designänderung); unser Fenster
    landet dann hinter dem Hintergrundbild und ist unsichtbar. Darum regelmäßig prüfen, ob es noch direkt hinter der Symbolebene liegt."""
    after = anchor[1]
    if after <= 1: return False                                              # alte Struktur oder noch nichts da
    if u32.GetWindow(after, 2) == hwnd: return False                        # GW_HWNDNEXT: das Fenster direkt unter der Symbolebene sind wir
    u32.SetWindowPos(hwnd, after, 0, 0, 0, 0, 0x10 | 0x01 | 0x02)           # NOACTIVATE | NOSIZE | NOMOVE
    return True


def monitors() -> list:
    """Physische Rechtecke aller Bildschirme: [(x, y, b, h, primär)]."""
    out = []
    P = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wt.RECT), ctypes.c_void_p)

    class MI(ctypes.Structure): _fields_ = [("cb", wt.DWORD), ("rc", wt.RECT), ("wk", wt.RECT), ("fl", wt.DWORD)]

    def cb(h, dc, r, d):
        mi = MI(); mi.cb = ctypes.sizeof(mi); u32.GetMonitorInfoW(ctypes.c_void_p(h), ctypes.byref(mi))
        rc = mi.rc; out.append((rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top, bool(mi.fl & 1))); return 1
    u32.EnumDisplayMonitors(None, None, P(cb), 0)
    return out


def embed(hwnd: int, rect: tuple, anchor=None):
    """Fenster als Kind in den Desktop hängen und auf das Rechteck (physisch, Bildschirmkoordinaten) legen. Liefert den benutzten Anker."""
    parent, after = anchor or desktop_anchor()
    st = (u32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF & ~0x80000000) | 0x40000000 | 0x10000000      # ohne POPUP, mit CHILD und VISIBLE
    u32.SetWindowLongW(hwnd, -16, ctypes.c_long(st - (1 << 32) if st >= (1 << 31) else st))
    ex = u32.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x00000080                                     # NOACTIVATE, TOOLWINDOW
    u32.SetWindowLongW(hwnd, -20, ctypes.c_long(ex - (1 << 32) if ex >= (1 << 31) else ex))
    u32.SetParent(hwnd, parent)
    pr = wt.RECT(); u32.GetWindowRect(parent, ctypes.byref(pr))
    u32.SetWindowPos(hwnd, after or 1, rect[0] - pr.left, rect[1] - pr.top, rect[2], rect[3], 0x10 | 0x40)   # NOACTIVATE | SHOWWINDOW
    return (parent, after)


u32.WindowFromPoint.argtypes = [wt.POINT]; u32.WindowFromPoint.restype = wt.HWND
u32.GetAncestor.argtypes = [wt.HWND, wt.UINT]; u32.GetAncestor.restype = wt.HWND


def desktop_visible(rect: tuple) -> bool:
    """True, wenn auf dem Bildschirm irgendwo noch der Desktop zu sehen ist. Geprüft wird an 20 Punkten, welches Fenster dort ganz oben liegt:
    ist es überall ein Programmfenster (oder der Sperrbildschirm), sieht niemand den Hintergrund, und er wird angehalten (0 % CPU)."""
    x, y, w, h = rect[:4]
    for fx in (.10, .30, .50, .70, .90):
        for fy in (.10, .35, .60, .85):
            hw = u32.WindowFromPoint(wt.POINT(int(x + fx * w), int(y + fy * h)))
            if hw:
                root = u32.GetAncestor(hw, 2) or hw                              # GA_ROOT: Progman, wenn es der Desktop selbst ist
                if _cls(root) in ("Progman", "WorkerW"): return True
    return False


def make_surface_class():
    """Ein Fenster mit der Seite. Qt Quick (host.qml) statt QWebEngineView: gleiche CPU-Last, aber rund 110 MB weniger Speicher."""
    from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
    from PySide6.QtQuick import QQuickView

    class Bridge(QObject):
        loaded_sig = Signal()

        @Slot(str)
        def log(self, msg): log(msg)                                          # Meldungen der Seite, die mit „[lw]“ beginnen, kommen ins Protokoll

        @Slot()
        def loaded(self): self.loaded_sig.emit()

    class Surface:
        def __init__(self, on_top: bool):
            self.n, self.frozen, self.bridge = 0, False, Bridge()
            self.view = QQuickView()
            self.view.engine().rootContext().setContextProperty("host", self.bridge)
            self.view.setFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | (Qt.WindowType.WindowStaysOnTopHint if on_top else Qt.WindowType(0)))
            self.view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView); self.view.setColor(Qt.GlobalColor.black)
            self.view.setSource(QUrl.fromLocalFile(str(WEB / "host.qml"))); self.root = self.view.rootObject()
            if self.root is None: raise RuntimeError("host.qml konnte nicht geladen werden: " + "; ".join(e.toString() for e in self.view.errors()))

        def load(self, url): self.root.setProperty("src", url)
        def run_js(self, js: str): self.n += 1; self.root.setProperty("cmd", f"{self.n}\n{js}")
        def set_frozen(self, f: bool):                                        # Seite pausiert sich selbst (Zeichentakt und Aktualisierung stehen still)
            self.frozen = f; self.run_js("window.livewall&&livewall.setPaused&&livewall.setPaused(" + ("true" if f else "false") + ")")

        def reapply(self):                                                    # nach dem Laden der Seite den Zustand erneut setzen (falls vorher schon verdeckt)
            if self.frozen: self.set_frozen(True)
        def hwnd(self) -> int: return int(self.view.winId())
        def resize(self, w, h): self.view.resize(w, h)
        def move(self, x, y): self.view.setPosition(x, y)
        def show(self): self.view.show()
        def x(self): return self.view.x()
        def y(self): return self.view.y()
        def width(self): return self.view.width()
        def height(self): return self.view.height()
    return Surface


def run_host(args: list) -> int:
    # Sparschalter (gemessen): ein Raster-Thread genügt für eine so ruhige Seite, und der Shader-Cache auf der Platte würde nur Dateien anlegen (−30 MB)
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--ignore-gpu-blocklist --enable-gpu-rasterization --num-raster-threads=1 --disable-gpu-shader-disk-cache")
    from PySide6.QtWebEngineQuick import QtWebEngineQuick
    QtWebEngineQuick.initialize()                                             # muss vor der Anwendung aufgerufen werden
    from PySide6.QtCore import QLockFile, QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from state import Sources

    snap = args[args.index("--snapshot") + 1] if "--snapshot" in args else None
    delay = int(args[args.index("--delay") + 1]) if "--delay" in args else 6000
    which = args[args.index("--monitor") + 1] if "--monitor" in args else "primary"
    sys.excepthook = lambda k, v, tb: log("ABSTURZ: " + "".join(__import__("traceback").format_exception(k, v, tb)).strip())
    app = QGuiApplication(sys.argv)
    lock = QLockFile(str(Path(tempfile.gettempdir()) / ("livewall_snap.lock" if snap else "livewall.lock")))
    if not lock.tryLock(100):
        log("laeuft schon - beendet"); return 0
    log("Start" + (" (Prüfbild)" if snap else ""))
    src = Sources(); src.start()
    Surface = make_surface_class()
    mons = monitors()
    sel = [m for m in mons if m[4]] if which == "primary" else mons if which == "all" else [mons[min(int(which), len(mons) - 1)]]
    views = []
    for m in sel:
        v = Surface(on_top=bool(snap))
        url = QUrl.fromLocalFile(str(WEB / "index.html"))
        if "--query" in args: url.setQuery(args[args.index("--query") + 1])           # Gestaltungsschalter, z. B. "h=14.6&code=61"
        v.load(url)
        v.resize(1280, 720); v.show()
        views.append([v, m, 0, None])                                  # Fenster, Bildschirm, 1 = angehalten, Anker im Desktop
    if snap:
        views[0][0].resize(1728, 1080); views[0][0].move(0, 0)        # Prüfbild ohne Einbettung: Fenster oben links
    else:
        anchor = wait_desktop()
        if not anchor[1]: log("Desktop nach 2 Minuten noch nicht fertig - Einbettung wird später nachgeholt")
        for e in views: e[3] = embed(e[0].hwnd(), e[1], anchor)

    last = {"wx": None, "cal": None, "slow": 0.0}

    def push():
        d = src.build()
        now = time.time()
        for k in ("wx", "cal"):                                        # Wetter und Termine ändern sich selten: nur bei Änderung mitsenden
            at = ((d[k] or {}).get("at"), (d[k] or {}).get("stale")) if d.get(k) else None
            if at == last[k] and now - last["slow"] < 60: d.pop(k, None)
            else: last[k] = at
        if "wx" in d or "cal" in d: last["slow"] = now
        js = "window.livewall&&livewall.push(" + json.dumps(d, separators=(",", ":")) + ")"
        for e in views: e[0].run_js(js)

    def watch():                                                       # alle paar Sekunden: Bildschirme, Explorer-Neustart, verdeckt?
        cur = monitors(); anchor = desktop_anchor() if not snap else None
        for e in views:
            if snap: break
            m = next((c for c in cur if (c[0], c[1]) == (e[1][0], e[1][1])), None) or next((c for c in cur if c[4]), cur[0])
            if m != e[1] or anchor != e[3]: e[1], e[3] = m, embed(e[0].hwnd(), m, anchor)   # Bildschirm geändert, Explorer neu gestartet oder Desktop jetzt erst fertig
            elif not on_target(e[0].hwnd(), m):                                                # Anordnung der Bildschirme geändert: der Ursprung der Desktop-Fläche wandert, das Fenster bliebe verschoben
                e[3] = embed(e[0].hwnd(), m, anchor); log("Fenster lag nicht auf dem Bildschirm (Anzeigeanordnung geändert) - neu positioniert")
            elif keep_behind_icons(e[0].hwnd(), anchor): log("Fenster lag hinter dem Hintergrundbild - wieder hinter die Symbole gelegt")
            hid = not desktop_visible(e[1])
            if e[0].frozen != hid:
                e[0].set_frozen(hid); e[2] = 1 if hid else 0
                if not hid: last["wx"] = last["cal"] = None; last["slow"] = 0.0; push()          # wieder sichtbar: sofort alles nachliefern
        active[0] = any(e[2] == 0 for e in views)

    active = [True]
    t1 = QTimer(); t1.timeout.connect(lambda: active[0] and push()); t1.start(4000)           # alle 4 s genügt (die Seite zeigt die Werte ohnehin im 4-s-Takt); nichts senden, solange alles verdeckt ist
    t2 = QTimer(); t2.timeout.connect(watch); t2.start(3000)
    for e in views: e[0].bridge.loaded_sig.connect(lambda sf=e[0]: (sf.reapply(), last.update(wx=None, cal=None, slow=0.0), push()))       # erste Daten gleich nach dem Laden
    if snap:
        def grab():
            v0 = views[0][0]
            img = v0.view.grabWindow()                                 # Qt Quick liefert den echten Bildinhalt; sonst (Schwarz) vom Bildschirm fotografieren
            pts = [(img.width() * a // 10, img.height() * b // 10) for a in range(1, 10, 2) for b in range(1, 10, 2)]
            if all(img.pixelColor(x, y).red() + img.pixelColor(x, y).green() + img.pixelColor(x, y).blue() == 0 for x, y in pts):
                img = app.primaryScreen().grabWindow(0, v0.x(), v0.y(), v0.width(), v0.height())
            img.save(snap); log("Prüfbild " + snap); app.quit()
        QTimer.singleShot(delay, grab)
    log(f"Hintergrund sichtbar auf {len(views)} Bildschirm(en)" if not snap else "Prüfbild wird erzeugt")
    rc = app.exec(); src.stop(); lock.unlock(); log(f"Ende (Code {rc})")
    return rc


def main():
    a = sys.argv[1:]
    if "--serve" in a:
        i = a.index("--serve"); port = int(a[i + 1]) if i + 1 < len(a) and a[i + 1].isdigit() else 8765
        from state import Sources
        src = None if "--no-sources" in a else Sources()
        if src: src.start()
        try: return serve(port, src)
        finally:
            if src: src.stop()
    return run_host(a)


if __name__ == "__main__":
    sys.exit(main())
