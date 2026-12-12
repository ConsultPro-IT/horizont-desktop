"""Zusatzwerte der KI-Rechner (nur lesend, aus einem Prometheus, z. B. auf einem NAS): Speicher, Temperatur, Tempo je Anfrage, Anfragen.

Die Live-Werte (Tokens/s, läuft/wartet, KV-Cache) kommen bereits direkt von vLLM (AiCollector). Hier kommt hinzu, was nur der Verlauf zeigt
oder der Rechner selbst meldet (node_exporter): ob der Spark gesund ist (Temperatur, Speicher) und wie er genutzt wird (Anfragen, Tempo).
Abfrage alle 60 s und nur für Rechner, die gerade antworten und einen Prometheus eingetragen haben; ohne Zugangsdaten, ohne Schreibzugriff.
"""
from __future__ import annotations
import math
import threading
import time
import urllib.parse

import sysmon_widget as sw


class AiExtra(threading.Thread):
    REFRESH_S = 60.0

    def __init__(self, ai):
        super().__init__(daemon=True)
        self.ai, self.stop_evt, self.data, self._next = ai, threading.Event(), {}, {}

    def stop(self): self.stop_evt.set()

    def run(self):
        while not self.stop_evt.wait(5.0):
            now = time.monotonic()
            for i, srv in enumerate(self.ai.servers):
                name = srv.get("name", str(i))
                if not (self.ai.state[i] and srv.get("prometheus") and srv.get("kind", "vllm") == "vllm"):
                    self.data.pop(name, None); continue                       # nicht erreichbar oder ohne Prometheus: nichts anzeigen
                if now < self._next.get(name, 0.0): continue
                self._next[name] = now + self.REFRESH_S
                try: self.data[name] = self.fetch(srv)
                except Exception: pass                                        # alte Werte bleiben stehen, bis neue kommen

    @staticmethod
    def _val(base: str, expr: str):
        try: v = sw.prom_value(base, expr)
        except Exception: return None
        return None if (v is None or isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else v

    def fetch(self, srv: dict) -> dict:
        prom = srv["prometheus"]; u = urllib.parse.urlparse(srv["url"]); host = u.hostname
        node = f'{{instance="{host}:{srv.get("node_port", 9100)}"}}'
        vl = f'{{instance="{u.netloc}"}}'
        g = lambda e: self._val(prom, e)
        mem_total, mem_avail = g("node_memory_MemTotal_bytes" + node), g("node_memory_MemAvailable_bytes" + node)
        temp = g("max(node_thermal_zone_temp" + node + ")")
        req24 = g(f"sum(increase(vllm:request_success_total{vl}[24h]))")
        tps = ttft = None
        for w in ("3h", "24h"):                                               # Tempo je Anfrage und Zeit bis zum ersten Token: zuletzt gemessen (3 h, sonst 24 h)
            if tps is None:
                s = g(f"sum(increase(vllm:inter_token_latency_seconds_sum{vl}[{w}]))/sum(increase(vllm:inter_token_latency_seconds_count{vl}[{w}]))")
                tps = 1.0 / s if s and s > 0 else None
            if ttft is None:
                ttft = g(f"sum(increase(vllm:time_to_first_token_seconds_sum{vl}[{w}]))/sum(increase(vllm:time_to_first_token_seconds_count{vl}[{w}]))")
        return {"mem_total": mem_total, "mem_used": (mem_total - mem_avail) if (mem_total and mem_avail is not None) else None,
                "temp": temp, "req24": req24, "tps": tps, "ttft": ttft, "at": time.time()}
