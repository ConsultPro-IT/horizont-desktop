"""Langfuse-Anbindung: zeigt im Hintergrund, welche KI-Läufe gerade arbeiten und was sie tun (Schritt, Werkzeug, Modell, Dauer, Tokens).

Nur lesend (GET auf die öffentliche API von Langfuse) und nur Metadaten: Name des Laufs, Art und Name des Schritts, Modell, Zeiten, Tokenzahl.
Eingaben und Antworten der Modelle (Prompts, Ausgaben) werden nie ausgewertet, nie angezeigt und nie gespeichert.

Zugang: Adresse und Schlüsselpaar (Public/Secret Key) liegen verschlüsselt (Windows-DPAPI, nur für dieses Konto lesbar) in
%LOCALAPPDATA%\\Horizont\\langfuse.bin. Eingerichtet wird das mit „Langfuse verbinden.cmd“, dort tippt der Nutzer die Schlüssel selbst ein.
Die Schlüssel gehen nur an die eingetragene Adresse (keine Weiterleitungen), nie in ein Protokoll, nie ins Repository.

Was „arbeitet“ heißt: Langfuse kennt je Lauf (trace) Beobachtungen (observations). Läuft eine ohne Endzeit, arbeitet der Lauf. Viele SDKs senden Schritte erst
nach dem Ende; dann gilt ein Lauf als aktiv, solange sein letzter Schritt weniger als GRACE_S Sekunden zurückliegt und der Lauf nicht abgeschlossen ist.
Abgeschlossene Läufe bleiben GRACE_S Sekunden gedämpft stehen und verschwinden dann. Ohne aktive Läufe zeigt der Hintergrund nichts an.
"""
from __future__ import annotations
import base64
import datetime as DT
import hashlib
import http.client
import json
import os
import re
import ssl
import threading
import time
import urllib.parse
from email.utils import parsedate_to_datetime
from pathlib import Path

try: import win32crypt
except ImportError: win32crypt = None

HERE = Path(__file__).resolve().parent
DIR = Path(os.environ.get("HORIZONT_CACHE") or (Path(os.environ.get("LOCALAPPDATA", str(HERE))) / "Horizont"))
ACCESS = DIR / "langfuse.bin"
ENTROPY = b"Horizont-Langfuse-v1"                # zusätzlich zum Konto an dieses Programm gebunden

FIELD_SETS = ("basic,usage,model", "basic,model,usage", "basic")   # Feldgruppen der v2-Schnittstelle (core ist immer dabei); Reihenfolge wegen eines Fehlers in älteren Versionen (500 je nach Reihenfolge)
LIMIT = 300                                      # Beobachtungen je Abfrage (neueste zuerst)
WINDOW_S = 600.0                                 # so weit zurück werden Beobachtungen gelesen
GRACE_S = 25.0                                   # so lange gilt ein Lauf nach seinem letzten Schritt noch als aktiv bzw. bleibt „fertig“ sichtbar
MAX_RUNS = 4


# ── Zugang (verschlüsselt) ─────────────────────────────────────────────────────────────────────
def save_access(url: str, pk: str, sk: str, pin: str = "") -> None:
    if win32crypt is None: raise RuntimeError("pywin32 fehlt (Verschlüsselung über Windows-DPAPI)")
    blob = win32crypt.CryptProtectData(json.dumps({"v": 1, "url": url.rstrip("/"), "pk": pk, "sk": sk, "pin": pin}, separators=(",", ":")).encode("utf-8"),
                                       "Horizont Langfuse", ENTROPY, None, None, 0)
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = ACCESS.with_suffix(".tmp"); tmp.write_bytes(blob); os.replace(tmp, ACCESS)


def load_access():
    try:
        d = json.loads(win32crypt.CryptUnprotectData(ACCESS.read_bytes(), ENTROPY, None, None, 0)[1].decode("utf-8"))
        return d if d.get("v") == 1 and d.get("url") and d.get("pk") and d.get("sk") else None
    except Exception:
        return None                                # fehlt, beschädigt oder von anderem Konto: dann ist Langfuse eben nicht eingerichtet


def clear_access() -> None:
    for p in (ACCESS, ACCESS.with_suffix(".tmp")):
        try: p.unlink()
        except OSError: pass


# ── Abfrage ────────────────────────────────────────────────────────────────────────────────────
def call(acc: dict, path: str, query: dict | None = None, timeout: float = 8.0, cap: int = 6 << 20, auth: bool = True):
    """GET auf die Langfuse-API → (Status, Date-Kopfzeile, Inhalt). Keine Weiterleitungen (die Schlüssel gehen nur an die eingetragene Adresse).
    Hat acc einen „pin“ (SHA-256 des Serverzertifikats), wird statt der Zertifikatskette genau dieses Zertifikat verlangt (selbst ausgestellte Zertifikate im Heimnetz)."""
    u = urllib.parse.urlsplit(acc["url"])
    if u.scheme not in ("http", "https") or not u.hostname: raise ValueError("Die Adresse muss mit http:// oder https:// beginnen")
    target = u.path.rstrip("/") + path + ("?" + urllib.parse.urlencode(query) if query else "")
    if u.scheme == "https":
        ctx = ssl.create_default_context()
        if acc.get("pin"): ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=timeout, context=ctx)
    else:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    try:
        conn.connect()
        if u.scheme == "https" and acc.get("pin") and hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest() != acc["pin"].lower():
            raise ssl.SSLError("Das Zertifikat des Servers ist nicht das gemerkte")
        h = {"Accept": "application/json", "User-Agent": "Horizont"}
        if auth: h["Authorization"] = "Basic " + base64.b64encode(f'{acc["pk"]}:{acc["sk"]}'.encode()).decode()
        conn.request("GET", target, headers=h)
        r = conn.getresponse(); body = r.read(cap + 1)
        if len(body) > cap: raise ValueError("Antwort zu groß")
        return r.status, r.getheader("Date"), body
    finally:
        conn.close()


def cert_fingerprint(url: str, timeout: float = 8.0) -> str:
    """SHA-256 des Serverzertifikats (für „diesem Zertifikat vertrauen“ bei selbst ausgestelltem Zertifikat)."""
    u = urllib.parse.urlsplit(url)
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    conn = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=timeout, context=ctx)
    try:
        conn.connect(); return hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
    finally:
        conn.close()


# ── Auswertung ─────────────────────────────────────────────────────────────────────────────────
_FRAC = re.compile(r"(\.\d{6})\d+")


def _ts(s):
    """ISO-8601 (UTC, meist mit Z) → Unix-Zeit; None, wenn leer."""
    if not s or not isinstance(s, str): return None
    try:
        d = DT.datetime.fromisoformat(_FRAC.sub(r"\1", s.strip().replace("Z", "+00:00")))
        return (d if d.tzinfo else d.replace(tzinfo=DT.timezone.utc)).timestamp()
    except ValueError:
        return None


def _num(x) -> float:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0.0


def _tokens(o: dict) -> int:
    t = _num(o.get("totalUsage"))
    if t: return int(t)
    for key in ("usageDetails", "usage"):
        u = o.get(key)
        if isinstance(u, dict):
            t = _num(u.get("total")) or _num(u.get("totalTokens")) or (_num(u.get("input")) + _num(u.get("output"))) or (_num(u.get("promptTokens")) + _num(u.get("completionTokens")))
            if t: return int(t)
    return 0


def build_runs(obs: list, now: float, grace: float = GRACE_S) -> tuple[list, int]:
    """Beobachtungen → aktive und eben abgeschlossene Läufe (neueste zuerst). Gibt (Läufe, Zahl weiterer ausgeblendeter) zurück."""
    traces: dict = {}
    for o in obs:
        if not isinstance(o, dict) or not o.get("traceId"): continue
        s = _ts(o.get("startTime"))
        if s is None: continue
        o = {**o, "_s": s, "_e": _ts(o.get("endTime"))}
        traces.setdefault(o["traceId"], []).append(o)
    runs = []
    for tid, lst in traces.items():
        lst.sort(key=lambda o: o["_s"])
        running = [o for o in lst if o["_e"] is None]
        ended = [o for o in lst if o["_e"] is not None]
        roots = [o for o in lst if not o.get("parentObservationId")]
        root = roots[0] if roots else None
        last_end = max((o["_e"] for o in ended), default=None)
        if root is not None and root["_e"] is not None:                                  # Wurzel abgeschlossen: der Lauf ist fertig
            if now - root["_e"] > grace: continue
            state, t1 = "done", root["_e"]
        elif running or (last_end is not None and now - last_end <= grace):
            state, t1 = "run", None
        else:
            continue
        if running:                                                                      # tiefster laufender Schritt (keiner, der selbst einen laufenden Unterschritt hat), zuletzt gestartet
            parents = {o.get("parentObservationId") for o in running}
            leaf = [o for o in running if o.get("id") not in parents] or running
            cur = max(leaf, key=lambda o: o["_s"])
        else:
            cur = max(ended, key=lambda o: o["_e"]) if ended else lst[-1]
        gens = [o for o in lst if str(o.get("type", "")).upper() == "GENERATION"]
        model = next((str(m) for o in reversed(gens) for m in (o.get("model") or o.get("providedModelName"),) if m), "")
        name = lambda o: str(o.get("name") or "")
        runs.append({"id": tid[:8], "title": name(root) if root is not None and name(root) else name(cur) or "KI-Lauf", "state": state,
                     "type": str(cur.get("type") or "SPAN").upper(), "step": name(cur), "model": model, "tok": sum(_tokens(o) for o in gens),
                     "t0": lst[0]["_s"], "t1": t1, "n": len(lst), "err": any(str(o.get("level", "")).upper() == "ERROR" for o in lst)})
    runs.sort(key=lambda r: (r["state"] != "run", -(r["t1"] or r["t0"]) if r["state"] == "done" else -r["t0"]))
    return runs[:MAX_RUNS], max(0, len(runs) - MAX_RUNS)


class LangfuseWatch(threading.Thread):
    """Fragt Langfuse ab (alle 4 s, solange etwas läuft, sonst alle 10 s) und hält den Zustand für die Seite bereit.
    state ist None, solange Langfuse nicht eingerichtet (oder abgeschaltet) ist: dann zeigt der Hintergrund dazu gar nichts."""

    def __init__(self, cfg: dict | None = None):
        super().__init__(daemon=True)
        cfg = cfg or {}
        self.enabled, self.show_names = bool(cfg.get("enabled", True)), bool(cfg.get("show_names", True))
        self.window, self.grace = float(cfg.get("window_s", WINDOW_S)), float(cfg.get("grace_s", GRACE_S))
        self.scope = str(cfg.get("scope", "lan"))                 # lan: nur abfragen, wenn die Adresse in einem Netz des Laptops liegt; any: immer (z. B. über VPN geroutet)
        self.fields_ok = None
        self.stop_evt, self.state = threading.Event(), None
        self.v2, self._skew, self._acc, self._acc_mtime, self._fails, self._bad_since = None, 0.0, None, None, 0, 0.0

    def stop(self): self.stop_evt.set()

    def _reachable(self, acc: dict) -> bool:
        """Zuhause eingetragen, im Büro unterwegs: Liegt die Adresse in keinem Netz des Laptops, wird gar nicht erst abgefragt und nichts gemeldet
        (wie bei den KI-Rechnern; scope „any“ in der Konfiguration schaltet das ab). Namen statt Adressen und Loopback werden immer abgefragt."""
        try:
            import sysmon_widget as sw
            host = urllib.parse.urlsplit(acc["url"]).hostname or ""
            if host in ("localhost", "127.0.0.1", "::1"): return True
            return sw.in_scope({"url": acc["url"], "scope": self.scope}, sw.local_nets())
        except Exception:
            return True

    def _access(self):
        try: m = ACCESS.stat().st_mtime
        except OSError: m = None
        if m != self._acc_mtime:                                    # Zugang neu eingerichtet oder gelöscht: ohne Neustart übernehmen
            self._acc_mtime, self._acc = m, (load_access() if m else None)
            self.v2, self._fails = None, 0
        return self._acc

    def run(self):
        wait = 5.0
        while not self.stop_evt.wait(wait):
            if not self.enabled: self.state = None; wait = 60.0; continue
            acc = self._access()
            if not acc: self.state = None; wait = 15.0; continue
            if not self._reachable(acc): self.state, self._fails, self._bad_since, wait = None, 0, 0.0, 10.0; continue
            try:
                obs = self.fetch(acc)
                now = time.time() + self._skew
                runs, more = build_runs(obs, now, self.grace)
                self._fails, self._bad_since = 0, 0.0
                self.state = {"ok": True, "msg": "", "bad_s": 0, "at": time.time(), "more": more, "runs": [self._public(r) for r in runs]}
                wait = 4.0 if runs else 10.0
            except Exception as e:
                self._fails += 1; self._bad_since = self._bad_since or time.time()
                msg = "Zugang abgelehnt" if isinstance(e, PermissionError) else "nicht erreichbar"
                self.state = {"ok": False, "msg": msg, "bad_s": time.time() - self._bad_since, "at": time.time(), "more": 0,
                              "runs": (self.state or {}).get("runs", []) if self._fails < 3 else []}
                wait = min(60.0, 8.0 * self._fails) if not isinstance(e, PermissionError) else 60.0

    def _public(self, r: dict) -> dict:
        """Was an die Seite geht: ohne Namen (show_names=false) nur Art des Schritts, Modell und Zeiten."""
        out = {k: r[k] for k in ("id", "state", "type", "model", "tok", "t0", "t1", "n", "err")}
        out["t0"] = r["t0"] - self._skew; out["t1"] = None if r["t1"] is None else r["t1"] - self._skew       # in die Zeit dieses Rechners umgerechnet
        out["title"], out["step"] = (r["title"], r["step"]) if self.show_names else ("", "")
        return out

    def fetch(self, acc: dict) -> list:
        frm = DT.datetime.fromtimestamp(time.time() + self._skew - self.window, DT.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        if self.v2 is not False:                                    # neuere Langfuse-Versionen (ab 4 die einzige): schlanke Antwort ohne Eingaben und Ausgaben
            last = None
            for fs in ([self.fields_ok] if self.fields_ok else FIELD_SETS):
                st, date, body = call(acc, "/api/public/v2/observations", {"fields": fs, "limit": LIMIT, "fromStartTime": frm})
                if st == 200:
                    self.v2, self.fields_ok = True, fs; self._clock(date); return json.loads(body).get("data", [])
                if st in (401, 403): raise PermissionError(st)
                last = st
                if st in (404, 405, 501): break                      # Route fehlt: ältere Version, dann v1
            if self.v2 is None and last in (404, 405, 501): self.v2 = False
            else: self.fields_ok = None; raise ConnectionError(last)
        st, date, body = call(acc, "/api/public/observations", {"limit": 60, "fromStartTime": frm})
        if st in (401, 403): raise PermissionError(st)
        if st != 200: raise ConnectionError(st)
        self._clock(date); return json.loads(body).get("data", [])

    def _clock(self, date):
        """Gehen die Uhren von Server und Laptop auseinander, wird das aus der Date-Kopfzeile herausgerechnet (sonst wirkten Läufe zu alt oder zu neu)."""
        try:
            d = parsedate_to_datetime(date).timestamp() - time.time()
            self._skew = d if abs(d) > 3.0 else 0.0
        except Exception:
            pass
