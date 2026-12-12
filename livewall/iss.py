# -*- coding: utf-8 -*-
"""Sichtbare ISS-Überflüge für den eingestellten Ort – als „seltener Moment“ im Hintergrund.

Die Bahndaten (TLE der ISS) kommen von celestrak.org und werden alle 8 Stunden erneuert; es geht nur eine anonyme Abfrage hinaus, kein Ort und
keine Kennung. Gerechnet wird lokal mit einem kleinen Bahnmodell (Brouwer-Mittelwerte mit den J2-Drehungen von Knoten und Perigäum, Luftwiderstand
als Term in t²). Das ist deutlich einfacher als SGP4, bleibt aber über 1–2 Tage nach der TLE-Epoche auf wenige Kilometer genau – für ein Bild, das
den Überflug zeigt, reicht es (wenige Sekunden Zeitfehler, unter einem Grad Winkelfehler).

„Sichtbar“ heißt: ISS über 10° Höhe, von der Sonne beschienen (nicht im Erdschatten) und der Beobachter im Dunkeln (Sonne unter −6°). Ergebnis in
`state`: {"ok", "at", "tle_age_h", "passes": [{"t0", "t1", "max", "path": [[Sekunden ab t0, Azimut °, Höhe °], …]}]} – die nächsten Überflüge in den
kommenden 36 Stunden. `state` ist None, solange keine brauchbaren Bahndaten da sind oder die Funktion abgeschaltet ist
(`"iss": {"enabled": false}` in ../config.json).
"""
from __future__ import annotations
import math
import os
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIR = Path(os.environ.get("HORIZONT_CACHE") or (Path(os.environ.get("LOCALAPPDATA", str(HERE))) / "Horizont"))
TLE_FILE = DIR / "iss.tle"
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=tle"
FETCH_EVERY = 8 * 3600                 # so alt darf die Bahndatei werden, bevor neu geladen wird
RETRY_EVERY = 30 * 60                  # nach einem Fehlschlag (kein Netz, Proxy) so lange warten
MAX_TLE_AGE = 10 * 86400               # ältere Bahndaten sind zu ungenau
HORIZON = 36 * 3600                    # so weit voraus wird gerechnet
RECALC_EVERY = 2 * 3600
MIN_EL, MIN_PEAK = 10.0, 15.0          # Mindesthöhe der Sichtbarkeit und des höchsten Punktes (Grad)
MU, RE, J2 = 398600.4418, 6378.137, 1.082626e-3
KE = 0.0743669161331734                # sqrt(GM) in Erdradien^1,5 je Minute
TAU = 2 * math.pi
RAD = math.pi / 180


def parse_tle(text: str):
    """Die zwei Datenzeilen der ISS finden; gibt (Zeile 1, Zeile 2) oder None."""
    lines = [l.strip() for l in text.replace("\r", "").split("\n") if l.strip()]
    for i in range(len(lines) - 1):
        a, b = lines[i], lines[i + 1]
        if a.startswith("1 25544") and b.startswith("2 25544") and len(a) >= 63 and len(b) >= 63: return a, b
    return None


class Orbit:
    """Mittelwert-Bahn aus einer TLE (siehe Kopf der Datei)."""

    def __init__(self, l1: str, l2: str):
        yy = int(l1[18:20]); year = 2000 + yy if yy < 57 else 1900 + yy
        day = float(l1[20:32])
        self.epoch = self._unix(year, day)
        ndot2 = float(l1[33:43])                                                # erste Ableitung der Bahnbewegung / 2 (Umläufe je Tag²)
        self.i, self.W0, self.e = float(l2[8:16]) * RAD, float(l2[17:25]) * RAD, float("0." + l2[26:33].strip())
        self.w0, self.M0, rev = float(l2[34:42]) * RAD, float(l2[43:51]) * RAD, float(l2[52:63])
        n0 = rev * TAU / 1440.0                                                 # rad/min (Kozai-Mittelwert)
        k2 = 0.5 * J2
        cosi = math.cos(self.i); th2 = cosi * cosi; x3 = 3 * th2 - 1; bet2 = 1 - self.e ** 2; bet = math.sqrt(bet2)
        a1 = (KE / n0) ** (2 / 3)
        d1 = 1.5 * k2 * x3 / (a1 * a1 * bet * bet2)
        a0 = a1 * (1 - d1 / 3 - d1 * d1 - 134 / 81 * d1 ** 3)
        d0 = 1.5 * k2 * x3 / (a0 * a0 * bet * bet2)
        n = n0 / (1 + d0); a = a0 / (1 - d0)                                    # Brouwer-Mittelwerte (a in Erdradien)
        t1 = 1.5 * J2 / (a * a * bet2 * bet2) * n
        self.mdot = n + 0.5 * t1 * bet * x3
        self.wdot = -0.5 * t1 * (1 - 5 * th2)
        self.Wdot = -t1 * cosi
        self.ndt = ndot2 * TAU / 1440.0 ** 2                                    # rad/min² für den t²-Term
        self.a_km = a * RE
        self.sini, self.cosi, self.sq = math.sin(self.i), cosi, bet

    @staticmethod
    def _unix(year: int, day: float) -> float:
        import calendar
        return calendar.timegm((year, 1, 1, 0, 0, 0)) + (day - 1.0) * 86400.0

    def teme(self, t: float):
        """Ort (km) im erdfesten-Himmels-Rahmen (TEME, genähert) zur Unix-Zeit t."""
        tm = (t - self.epoch) / 60.0
        M = self.M0 + self.mdot * tm + self.ndt * tm * tm
        W, w, e = self.W0 + self.Wdot * tm, self.w0 + self.wdot * tm, self.e
        M = (M + math.pi) % TAU - math.pi
        E = M + e * math.sin(M)
        for _ in range(6):
            d = (E - e * math.sin(E) - M) / (1 - e * math.cos(E)); E -= d
            if abs(d) < 1e-12: break
        x, y = self.a_km * (math.cos(E) - e), self.a_km * self.sq * math.sin(E)
        cw, sw, cW, sW, ci, si = math.cos(w), math.sin(w), math.cos(W), math.sin(W), self.cosi, self.sini
        return (x * (cw * cW - sw * sW * ci) - y * (sw * cW + cw * sW * ci),
                x * (cw * sW + sw * cW * ci) + y * (cw * cW * ci - sw * sW),
                x * sw * si + y * cw * si)


def gmst(t: float) -> float:
    """Sternzeit von Greenwich (rad) zur Unix-Zeit t."""
    d = t / 86400.0 + 2440587.5 - 2451545.0
    return ((280.46061837 + 360.98564736629 * d) % 360.0) * RAD


def sun_dir(t: float):
    """Einheitsvektor zur Sonne im selben Rahmen (Näherung auf Bruchteile eines Grades)."""
    n = t / 86400.0 + 2440587.5 - 2451545.0
    g = (357.528 + 0.9856003 * n) * RAD
    lam = (280.460 + 0.9856474 * n + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * RAD
    eps = (23.439 - 0.0000004 * n) * RAD
    return math.cos(lam), math.cos(eps) * math.sin(lam), math.sin(eps) * math.sin(lam)


def observer(lat: float, lon: float, h_km: float = 0.1):
    """Ort des Beobachters (WGS84) im erdfesten Rahmen und die Hilfswerte für Himmelsrichtungen."""
    f = 1 / 298.257223563; e2 = f * (2 - f); p, l = lat * RAD, lon * RAD
    N = RE / math.sqrt(1 - e2 * math.sin(p) ** 2)
    return ((N + h_km) * math.cos(p) * math.cos(l), (N + h_km) * math.cos(p) * math.sin(l), (N * (1 - e2) + h_km) * math.sin(p),
            math.sin(p), math.cos(p), math.sin(l), math.cos(l))


def find_passes(orb: Orbit, lat: float, lon: float, t0: float, horizon: float = HORIZON, min_peak: float = MIN_PEAK) -> list:
    ox, oy, oz, sp, cp, sl, cl = observer(lat, lon)
    sin_dark = math.sin(-6 * RAD)
    out, cur, t, end = [], None, t0, t0 + horizon
    while t < end:
        X, Y, Z = orb.teme(t); th = gmst(t); c, s = math.cos(th), math.sin(th)
        xe, ye = X * c + Y * s, -X * s + Y * c
        rx, ry, rz = xe - ox, ye - oy, Z - oz
        E = -sl * rx + cl * ry; Nn = -sp * cl * rx - sp * sl * ry + cp * rz; U = cp * cl * rx + cp * sl * ry + sp * rz
        rng = math.sqrt(E * E + Nn * Nn + U * U); el = math.degrees(math.asin(max(-1.0, min(1.0, U / rng))))
        vis = False
        if el >= MIN_EL:
            sx, sy, sz = sun_dir(t); sxe, sye = sx * c + sy * s, -sx * s + sy * c
            dark = cp * cl * sxe + cp * sl * sye + sp * sz < sin_dark                  # Sonne unter −6° am Ort
            d = X * sx + Y * sy + Z * sz
            lit = d >= 0 or (X * X + Y * Y + Z * Z - d * d) > RE * RE                  # nicht im Erdschatten (Zylindermodell)
            vis = dark and lit
        if vis:
            az = math.degrees(math.atan2(E, Nn)) % 360.0
            if cur is None: cur = {"t0": t, "max": el, "pts": []}
            cur["pts"].append((t, az, el)); cur["max"] = max(cur["max"], el); cur["t1"] = t
        elif cur is not None:
            if cur["max"] >= min_peak and len(cur["pts"]) >= 3: out.append(cur)
            cur = None
        t += 30.0 if el < -12 else 10.0                                                  # weit unter dem Horizont genügt ein grober Takt
    if cur is not None and cur["max"] >= min_peak and len(cur["pts"]) >= 3: out.append(cur)
    return [{"t0": p["t0"], "t1": p["t1"], "max": round(p["max"], 1),
             "path": [[round(q[0] - p["t0"], 1), round(q[1], 1), round(q[2], 1)] for q in p["pts"]]} for p in out]


class IssWatch(threading.Thread):
    """Hält die Bahndaten aktuell und rechnet die nächsten Überflüge; `state` wie im Kopf der Datei."""

    def __init__(self, cfg: dict | None, loc: dict):
        super().__init__(daemon=True)
        cfg = cfg or {}
        self.enabled = bool(cfg.get("enabled", True)); self.min_peak = float(cfg.get("min_peak", MIN_PEAK))
        self.lat, self.lon = float(loc["lat"]), float(loc["lon"])
        self.stop_evt, self.state = threading.Event(), None
        self._orb, self._calc_at, self._passes, self._tle_mtime, self._fail_at = None, 0.0, [], 0.0, 0.0

    def stop(self): self.stop_evt.set()

    def _fetch(self) -> None:
        import sysmon_widget as sw
        text = sw.web_get(TLE_URL, 10.0).decode("ascii", "replace")
        if not parse_tle(text): raise ValueError("keine ISS-Bahndaten in der Antwort")
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = TLE_FILE.with_suffix(".tmp"); tmp.write_text(text, encoding="ascii"); os.replace(tmp, TLE_FILE)

    def _load(self, now: float) -> None:
        try: mt = TLE_FILE.stat().st_mtime
        except OSError: mt = 0.0
        if mt != self._tle_mtime and mt:
            try:
                tle = parse_tle(TLE_FILE.read_text(encoding="ascii", errors="replace"))
                if tle: self._orb, self._tle_mtime, self._calc_at = Orbit(*tle), mt, 0.0
            except Exception:
                pass

    def run(self):
        wait = 3.0
        while not self.stop_evt.wait(wait):
            wait = 60.0
            if not self.enabled: self.state = None; wait = 600.0; continue
            now = time.time()
            try:
                self._load(now)
                old = self._orb is None or now - self._tle_mtime > FETCH_EVERY
                if old and now - self._fail_at > RETRY_EVERY:
                    try: self._fetch(); self._load(now)
                    except Exception: self._fail_at = now                              # kein Netz oder Proxy: später wieder; bis dahin mit der alten Datei weiter
                orb = self._orb
                if orb is None or now - orb.epoch > MAX_TLE_AGE: self.state = None; continue
                if now - self._calc_at > RECALC_EVERY or (self._passes and self._passes[0]["t1"] < now - 60):
                    self._passes = find_passes(orb, self.lat, self.lon, now - 60, HORIZON, self.min_peak); self._calc_at = now
                self.state = {"ok": True, "at": now, "tle_age_h": round((now - orb.epoch) / 3600, 1),
                              "passes": [p for p in self._passes if p["t1"] > now - 60][:3]}
            except Exception:
                self.state = None
