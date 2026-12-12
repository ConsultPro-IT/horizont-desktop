/* Horizont – Daten → Szene und Informationsebene.
   Zustand kommt per livewall.push(...) (Fenster im Desktop) oder, im Entwicklungsserver, per Abruf von /state.json.
   Zum Gestalten ohne Live-Daten: ?mock  ·  Uhrzeit: ?h=16.5  ·  Wetter: ?code=61  ·  KI-Last: ?ai=35  ·  Auflösung: ?q=0.5 */
"use strict";
const $ = id => document.getElementById(id);
const Q = new URLSearchParams(location.search);
const WD = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"], WDS = ["So.", "Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa."];
const MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const MONS = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."];
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const de = (x, n = 1) => Number(x).toFixed(n).replace(".", ",");
const two = n => String(n).padStart(2, "0");
const hhmm = d => two(d.getHours()) + ":" + two(d.getMinutes());
const fmtRate = b => b < 1e3 ? `${Math.round(b)}<small>B/s</small>` : b < 1e6 ? `${de(b / 1e3)}<small>KB/s</small>` : `${de(b / 1e6)}<small>MB/s</small>`;
const fmtDur = s => { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h >= 24 ? `${Math.floor(h / 24)} T. ${h % 24} Std.` : h ? `${h} Std. ${m} Min.` : `${m} Min.`; };
const isoWeek = d => { const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())); const n = t.getUTCDay() || 7; t.setUTCDate(t.getUTCDate() + 4 - n); return Math.ceil(((t - Date.UTC(t.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7); };
const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

/* ── Daten ──────────────────────────────────────────────────────────────────────────────────── */
const LIVE = { state: null, at: 0, hist: { cpu: [], ram: [] } };
window.livewall = {
  push(d) {
    LIVE.state = Object.assign(LIVE.state || {}, d); LIVE.at = Date.now();
    const s = d.sys; if (s && s.ready) { for (const k of ["cpu", "ram"]) { const h = LIVE.hist[k]; h.push(k === "cpu" ? s.cpu : s.ram_pct); if (h.length > 90) h.shift(); } }
  },
};
if (/^https?:/.test(location.protocol) && !Q.has("mock")) {
  const poll = () => fetch("/state.json", { cache: "no-store" }).then(r => r.json()).then(livewall.push).catch(() => {});
  poll(); setInterval(poll, 1000);
}
function mockAi() {                                            // ?office: nur die beiden Büro-Sparks (ohne Prometheus); ?both: Zuhause und Büro gleichzeitig (z. B. per VPN)
  const hist = Array.from({ length: 60 }, (_, i) => Math.max(0, +(Q.get("ai") || 0) * Math.abs(Math.sin(i / 6))));
  const home = [{ name: "DGX Spark · Zuhause", up: true, kind: "vllm", model: "nvidia/Qwen3.6-35B-A3B-NVFP4", gen: +(Q.get("ai") || 0), pro: 0, run: +(Q.get("ai") ? 1 : 0), wait: 0, kv: Q.get("ai") ? 3 : 0, day: [640400, 2.4e6],
      extra: { mem_total: 130.7e9, mem_used: 72.8e9, temp: Q.has("hot") ? 82 : 54.6, req24: 1097, tps: 41, ttft: 0.38 }, hist },
    { name: "Jetson AGX Orin · Zuhause", up: true, kind: "health", version: "0.2.0", label: "Sprachdienst läuft" }];
  const office = [1, 2].map(n => ({ name: `Spark ${n} · Büro`, up: true, kind: "vllm", model: "nvidia/Qwen3.6-35B-A3B-NVFP4", gen: 0, pro: 0, run: 0, wait: 0, kv: 0, hist: [] }));
  return Q.has("both") ? [...home, ...office] : Q.has("office") ? office : home;
}
const MOCK_T0 = Date.now() / 1000;                              // feste Bezugszeit, damit die Dauern im Demo-Modus wirklich weiterlaufen
function mockLlm(t) {                                          // ?llm=1…4: so viele erfundene Läufe (Langfuse); ?llm=0 oder ohne: nichts; ?llmidle: nur eben fertige; ?llmbad: Langfuse nicht erreichbar
  if (Q.has("llmbad")) return { ok: false, msg: "nicht erreichbar", bad_s: 300, runs: [], more: 0 };
  const n = Q.has("llm") ? (+Q.get("llm") || 2) : 0; if (!n) return null;
  const R0 = [{ id: "a1", state: "run", type: "TOOL", title: "report-agent", step: "search_web", model: "/models/gemma-4-26b-a4b-it-fp8", tok: 18340, t0: MOCK_T0 - 142, t1: null, n: 9 },
    { id: "b2", state: "run", type: "GENERATION", title: "chat-completion", step: "Antwort wird erzeugt", model: "nvidia/Qwen3.6-35B-A3B-NVFP4", tok: 912, t0: MOCK_T0 - 11, t1: null, n: 2 },
    { id: "c3", state: "done", type: "RETRIEVER", title: "doc-qa", step: "vector_search", model: "gemma-4-26b-a4b-it-fp8", tok: 4120, t0: MOCK_T0 - 31, t1: MOCK_T0 - 9, n: 5 },
    { id: "d4", state: "run", type: "AGENT", title: "nightly-eval", step: "judge", model: "Qwen3.6-35B", tok: 250, t0: MOCK_T0 - 5, t1: null, n: 3, err: true }];
  const R = [R0[0], R0[1], R0[3], R0[2]], runs = Q.has("llmidle") ? [R0[2]] : R.slice(0, Math.min(n, 4));            // laufende zuerst (so liefert es der Sammler)
  return { ok: true, msg: "", bad_s: 0, at: t, more: 0, runs };
}
function mockState() {                                         // nur zum Gestalten (?mock): erfundene, aber realistische Werte
  const now = new Date(), day = (o, h, m, dur, title, extra = {}) => { const s = new Date(now.getFullYear(), now.getMonth(), now.getDate() + o, h, m), e = new Date(s.getTime() + dur * 60000);
    const iso = d => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${hhmm(d)}:00`; return Object.assign({ s: iso(s), e: iso(e), allday: false, busy: 2, private: false, title }, extra); };
  const t = Date.now() / 1000;
  return { t, host: "DEMO", loc: { name: "Frankfurt am Main", lat: 50.1109, lon: 8.6821 }, boot: t - 77000,
    sys: { ready: true, cpu: 18 + 14 * Math.sin(t / 7), freq: 2300, cores: 12, threads: 16, ram_pct: 61 + 2 * Math.sin(t / 30), ram_used: 19.5e9, ram_total: 31.6e9,
      rx: 650e3 + 400e3 * Math.sin(t / 3), tx: 80e3, rx_hist: Array.from({ length: 60 }, (_, i) => 3e5 + 5e5 * Math.abs(Math.sin(i / 5)) * Math.random()), tx_hist: [],
      battery: { pct: 100, plugged: true, left: -1 }, disks: [{ dev: "C:", pct: 68, free: 617.6e9, total: 1903e9 }], iface: "WLAN · 192.0.2.49" },
    ai: mockAi(), llm: mockLlm(t),
    ramtop: [["Edge WebView", 2.52e9, 39], ["Claude", 1.34e9, 17], ["SQL Server", 0.46e9, 1], ["Chrome", 0.40e9, 14], ["Windows-Dienste", 0.29e9, 98]].map(([name, mem, n]) => ({ name, mem, n })),
    ramsplit: { used: 21.4e9, prog: 7.32e9, comp: 4.99e9, gpu: 1.89e9, kern: 1.77e9, rest: 5.43e9, nprog: 135 },
    wx: { cur: { t: 9, feel: 6, code: 3, day: true, rh: 86, wind: 11, wdir: 225, gust: 29, hpa: 1006, uv: 0, rain: 0 }, alerts: 1, sev: "warn", at: t,
      alert_list: [{ event: "WINDBÖEN", sev: "minor", onset: "", expires: new Date(now.getTime() + 3 * 3600000 - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16) }],
      days: [0, 1, 2, 3, 4].map(i => ({ date: new Date(now.getTime() + i * 864e5).toISOString().slice(0, 10), max: [10, 9, 5, 9, 9][i], min: [4, 3, 2, 3, 6][i], code: [3, 61, 61, 63, 80][i],
        mm: [1.2, 0.2, 5, 6.9, 2.1][i], pop: [63, 28, 97, 54, 40][i], wind: [18, 12, 14, 14, 20][i], uv: [1.4, 0.6, 0.3, 0.8, 0.5][i], rise: "08:13", set: "16:22" })),
      hours: Array.from({ length: 25 }, (_, i) => { const d = new Date(now.getTime() + i * 3600000), hr = d.getHours(), wet = i >= 5 && i <= 13;
        return { t: `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(hr)}:00`, temp: 6 + 3 * Math.sin((hr - 9) / 24 * 2 * Math.PI), code: wet ? 61 : hr >= 8 && hr < 17 ? 3 : 2, day: hr >= 8 && hr < 16,
          pop: wet ? 60 + i * 2 : 20, mm: wet ? [0.2, 0.6, 1.1, 0.8, 0.4, 0.3, 0.1, 0.5, 0.9][i - 5] : 0 }; }) },
    cal: { ok: true, stale: Q.has("stale"), msg: "", at: t - 2700, events: [day(0, 9, 0, 30, "Daily Standup"), day(0, 10, 30, 60, "Design-Review"), day(0, 13, 0, 45, "Mittagessen", { busy: 0 }), day(0, 14, 30, 90, "Workshop KI-Hardware"), day(0, 16, 30, 30, "1:1 Abstimmung", { busy: 1 }),
      day(1, 8, 30, 30, "Daily Standup"), day(1, 11, 0, 60, "Forecast-Runde"), day(1, 15, 0, 45, "Retrospektive")] } };
}
if (Q.has("mock")) { const f = () => livewall.push(mockState()); f(); setInterval(f, 1000); }

function nowDate() {                                           // ?h=16.5 setzt die Uhrzeit, ?d=14 verschiebt um Tage (zum Gestalten)
  if (Q.has("h") || Q.has("d")) { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() + (+Q.get("d") || 0)); return Q.has("h") ? new Date(d.getTime() + (+Q.get("h")) * 3600000) : new Date(d.getTime() + (Date.now() - new Date().setHours(0, 0, 0, 0))); }
  return new Date();
}

/* ── Wetter-Symbole (Linien, 24er Raster) ───────────────────────────────────────────────────── */
function wmo(code, day) {
  if (code === 0) return day ? ["sun", "Klar"] : ["moon", "Klare Nacht"];
  if (code === 1 || code === 2) return [day ? "partly" : "partly-n", code === 1 ? "Überwiegend klar" : "Teilweise bewölkt"];
  if (code === 3) return ["cloud", "Bedeckt"];
  if (code === 45 || code === 48) return ["fog", code === 45 ? "Nebel" : "Reifnebel"];
  if (code >= 51 && code <= 57) return ["rain", code >= 55 ? "Starker Nieselregen" : "Nieselregen"];
  if (code >= 61 && code <= 67) return ["rain", code >= 65 ? "Starker Regen" : code >= 63 ? "Regen" : "Leichter Regen"];
  if (code >= 71 && code <= 77) return ["snow", code >= 75 ? "Starker Schneefall" : code >= 73 ? "Schneefall" : "Leichter Schnee"];
  if (code >= 80 && code <= 82) return ["rain", code === 82 ? "Heftige Schauer" : "Schauer"];
  if (code === 85 || code === 86) return ["snow", "Schneeschauer"];
  if (code >= 95) return ["storm", code >= 96 ? "Gewitter mit Hagel" : "Gewitter"];
  return ["cloud", "Wechselhaft"];
}
const CLOUD = "M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z";
const icon = kind => `<svg viewBox="0 0 24 24">${iconBody(kind)}</svg>`;
function iconBody(kind) {
  const st = 'fill="none" stroke="#dfe6ff" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"', sun = '#fbbf24', rain = '#7cb2ff';
  const rays = (cx, cy, r1, r2) => [0, 45, 90, 135, 180, 225, 270, 315].map(a => { const t = a * Math.PI / 180; return `M${(cx + r1 * Math.cos(t)).toFixed(2)} ${(cy + r1 * Math.sin(t)).toFixed(2)}L${(cx + r2 * Math.cos(t)).toFixed(2)} ${(cy + r2 * Math.sin(t)).toFixed(2)}`; }).join("");
  let b = "";
  switch (kind) {
    case "sun": b = `<circle cx="12" cy="12" r="4.2" fill="none" stroke="${sun}" stroke-width="1.5"/><path d="${rays(12, 12, 7.2, 9.6)}" stroke="${sun}" stroke-width="1.5" stroke-linecap="round"/>`; break;
    case "moon": b = `<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" ${st}/>`; break;
    case "partly": b = `<circle cx="8" cy="8" r="3" fill="none" stroke="${sun}" stroke-width="1.4"/><path d="${rays(8, 8, 5, 6.6)}" stroke="${sun}" stroke-width="1.3" stroke-linecap="round"/><path d="${CLOUD}" transform="translate(3.2 3.4) scale(.78)" ${st}/>`; break;
    case "partly-n": b = `<path d="M10 4.5A4.6 4.6 0 0 1 4.5 10 4.6 4.6 0 1 0 10 4.5z" ${st}/><path d="${CLOUD}" transform="translate(3.2 3.4) scale(.78)" ${st}/>`; break;
    case "fog": b = `<path d="M4 9h16M3 13h18M6 17h12" ${st}/>`; break;
    case "rain": b = `<path d="M20 16.6A5 5 0 0 0 18 7h-1.26A8 8 0 1 0 4 15.3" ${st}/><path d="M8 13v6M12 15v6M16 13v6" stroke="${rain}" stroke-width="1.5" stroke-linecap="round"/>`; break;
    case "snow": b = `<path d="M20 16.6A5 5 0 0 0 18 7h-1.26A8 8 0 1 0 4 15.3" ${st}/><path d="M8 16h.01M8 20h.01M12 18h.01M12 22h.01M16 16h.01M16 20h.01" stroke="#bfe3ff" stroke-width="2.2" stroke-linecap="round"/>`; break;
    case "storm": b = `<path d="M19 15.9A5 5 0 0 0 18 7h-1.26a8 8 0 1 0-11.62 9" ${st}/><path d="M13 11l-4 6h6l-4 6" stroke="${sun}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`; break;
    default: b = `<path d="${CLOUD}" ${st}/>`;
  }
  return b;
}

/* ── Kopf (Datum, Temperatur, Lage) und Vorschau ────────────────────────────────────────────── */
const RAINY = c => (c >= 51 && c <= 67) || (c >= 80 && c <= 82) || c >= 95, SNOWY = c => (c >= 71 && c <= 77) || c === 85 || c === 86;
function dayWord(i, d) { return i === 0 ? "heute" : i === 1 ? "morgen" : "am " + WDS[new Date(d.date + "T12:00:00").getDay()]; }
function compass(deg) { return ["N", "NO", "O", "SO", "S", "SW", "W", "NW"][Math.round(deg / 45) % 8]; }
const DROP = `<svg viewBox="0 0 12 12"><path d="M6 1.2C4.2 4 2.6 5.6 2.6 7.6a3.4 3.4 0 0 0 6.8 0C9.4 5.6 7.8 4 6 1.2z" fill="#7cb2ff"/></svg>`;
const WINDI = `<svg viewBox="0 0 12 12"><path d="M1 4h6.2a1.6 1.6 0 1 0-1.6-1.6M1 6.4h8a1.6 1.6 0 1 1-1.6 1.6M1 8.8h4.4" fill="none" stroke="#aeb8e6" stroke-width="1" stroke-linecap="round"/></svg>`;
const capital = s => s ? s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() : s;
function until(iso, now) { if (!iso) return ""; const d = new Date(iso); return sameDay(d, now) ? `bis ${hhmm(d)}` : `bis ${WDS[d.getDay()]} ${hhmm(d)}`; }
function renderHero(now, st, over) {
  setText("h-date", `${WD[now.getDay()]} · ${now.getDate()}. ${MON[now.getMonth()]} · KW ${isoWeek(now)}`);
  const w = st.wx, cur = w && w.cur;
  if (!cur) { setText("h-temp", "–"); setText("h-cond", "Wetter wird geladen …"); setText("h-lage", ""); setHTML("h-detail", ""); setHTML("forecast", ""); setHTML("hours", ""); return; }
  const code = over.code != null ? over.code : cur.code, [, txt] = wmo(code, cur.day);
  setText("h-temp", Math.round(cur.t)); setText("h-cond", `${txt} · gefühlt ${Math.round(cur.feel)}°`);
  const parts = [];
  const al = (w.alert_list || []).filter(a => !a.expires || new Date(a.expires) > now);                       // abgelaufene Warnungen nicht mehr anzeigen
  if (al.length) parts.push(`<span class="warn">${al.map(a => esc(capital(a.event))).join(", ")} · ${until(al[0].expires, now)}</span>`);
  else if (w.alerts && !(w.alert_list || []).length) parts.push(`<span class="warn">${w.alerts} DWD-Warnung${w.alerts > 1 ? "en" : ""}</span>`);
  const dd = w.days || [], ri = dd.findIndex(d => RAINY(d.code)), si = dd.findIndex(d => SNOWY(d.code));
  if (si >= 0 && (ri < 0 || si <= ri)) parts.push(`<b>Schnee</b> ${dayWord(si, dd[si])}`);
  else if (ri >= 0) parts.push(`<b>Regen</b> ${ri === 0 && RAINY(code) ? "jetzt" : dayWord(ri, dd[ri])}`);
  else if (dd.length) parts.push(`<b>Trocken</b> bis ${WDS[new Date(dd[dd.length - 1].date + "T12:00:00").getDay()]}`);
  setHTML("h-lage", parts.join(" · "));
  // Einzelheiten zum Jetzt: Wind (mit Böen), Luft (Feuchte, Druck), Sonne (Auf- und Untergang, UV-Spitze des Tages)
  const d0 = dd[0] || {}, rows = [["Wind", `${Math.round(cur.wind)} km/h ${compass(cur.wdir)}${cur.gust ? ` · Böen ${Math.round(cur.gust)}` : ""}`],
    ["Luft", `${Math.round(cur.rh)} % Feuchte${cur.hpa ? ` · ${Math.round(cur.hpa).toLocaleString("de-DE")} hPa` : ""}`]];
  if (d0.rise) rows.push(["Sonne", `${d0.rise} – ${d0.set}${d0.uv != null ? ` · UV max. ${de(d0.uv)}` : ""}`]);
  setHTML("h-detail", rows.map(([k, v]) => `<div class="k">${k}</div><div class="v">${v}</div>`).join(""));
  setHTML("forecast", dd.slice(0, 5).map((d, i) => { const dt = new Date(d.date + "T12:00:00");
    return `<div class="fday${i === 0 ? " today" : ""}"><div class="dn">${i === 0 ? "Heute" : WDS[dt.getDay()].replace(".", "")}</div>${icon(wmo(d.code, true)[0])}<div><span class="hi">${Math.round(d.max)}°</span><span class="lo">${Math.round(d.min)}°</span></div>`
      + (d.pop != null ? `<div class="fx">${DROP}<b>${Math.round(d.pop)} %</b>${d.mm >= 0.1 ? ` · ${de(d.mm)} mm` : ""}</div>` : "") + `</div>`; }).join(""));
  renderHours(w, now);
}
/* 24-Stunden-Verlauf: Temperaturkurve, Niederschlagsmenge je Stunde (Balken), Wetterzeichen alle 4 Stunden, Nacht abgedunkelt */
function renderHours(w, now) {
  const hs = (w.hours || []).filter(h => h.t); if (hs.length < 6) { setHTML("hours", ""); return; }
  const Wd = 430, n = hs.length, bw = (Wd - 24) / (n - 1), X = i => 12 + i * bw;                                      // Zeichenfläche 430 × 76 (1 Einheit = 1 u)
  const temps = hs.map(h => h.temp), lo = Math.min(...temps), hi = Math.max(...temps), span = Math.max(hi - lo, 4), Y = t => 46 - (t - lo) / span * 22;
  const mm = hs.map(h => h.mm || 0), mmax = Math.max(2, ...mm), total = mm.reduce((a, b) => a + b, 0), pmax = Math.max(...hs.map(h => h.pop || 0));
  let s = "";
  hs.forEach((h, i) => { if (!h.day) s += `<rect x="${(X(i) - bw / 2).toFixed(1)}" y="18" width="${bw.toFixed(1)}" height="42" fill="#050a24" fill-opacity=".22"/>`; });          // Nacht
  hs.forEach((h, i) => { if (mm[i] >= 0.05) { const bh = Math.max(2, mm[i] / mmax * 12); s += `<rect x="${(X(i) - bw * 0.32).toFixed(1)}" y="${(60 - bh).toFixed(1)}" width="${(bw * 0.64).toFixed(1)}" height="${bh.toFixed(1)}" rx="1.5" fill="#6ea8ff" fill-opacity=".8"/>`; } });
  const pts = hs.map((h, i) => [X(i), Y(h.temp)]);
  let d = `M${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;                                                                                              // weiche Kurve (Catmull-Rom → Bézier)
  for (let i = 0; i < pts.length - 1; i++) { const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
    d += `C${(p1[0] + (p2[0] - p0[0]) / 6).toFixed(1)} ${(p1[1] + (p2[1] - p0[1]) / 6).toFixed(1)} ${(p2[0] - (p3[0] - p1[0]) / 6).toFixed(1)} ${(p2[1] - (p3[1] - p1[1]) / 6).toFixed(1)} ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`; }
  s += `<path d="${d}" fill="none" stroke="#e4e9ff" stroke-width="1.6" stroke-linecap="round"/>`;
  const iMax = temps.indexOf(hi), iMin = temps.indexOf(lo);
  for (const [i, lab] of [[0, "start"], [iMax, "max"], [iMin, "min"]]) { if (lab !== "start" && (i < 3 || (lab === "min" && lo === hi) || (lab === "max" && iMax === iMin))) continue;       // nicht doppelt beschriften
    s += `<circle cx="${pts[i][0].toFixed(1)}" cy="${pts[i][1].toFixed(1)}" r="${lab === "start" ? 3 : 2}" fill="${lab === "start" ? "#fff" : "#8b9cff"}"/>`
      + `<text x="${pts[i][0].toFixed(1)}" y="${(pts[i][1] + (lab === "min" ? 12 : -6)).toFixed(1)}" text-anchor="${i === 0 ? "start" : "middle"}" class="tv">${Math.round(hs[i].temp)}°</text>`; }
  hs.forEach((h, i) => { const hr = +h.t.slice(11, 13); if (i === 0 || hr % 4 === 0 && i < n - 1) s += `<g transform="translate(${(X(i) - 8).toFixed(1)} 0) scale(.67)" opacity="${h.day ? 1 : .8}">${iconBody(wmo(h.code, h.day)[0])}</g>`; });  // Wetterzeichen
  hs.forEach((h, i) => { const hr = +h.t.slice(11, 13); if (i === 0 || (hr % 6 === 0 && i >= 3)) s += `<text x="${X(i).toFixed(1)}" y="73" text-anchor="${i === 0 ? "start" : "middle"}" class="tx">${i === 0 ? "JETZT" : two(hr)}</text>`; });
  const rain = total >= 0.1 ? `${de(total)} mm Regen${pmax >= 30 ? " · bis " + Math.round(pmax) + " %" : ""}` : "trocken";
  setHTML("hours", `<div class="hh"><span>Nächste 24 Stunden</span><span>${Math.round(lo)}° bis ${Math.round(hi)}° · ${rain}</span></div><svg viewBox="0 0 ${Wd} 76">${s}</svg>`);
}

/* ── Tagesbogen ─────────────────────────────────────────────────────────────────────────────── */
const H0 = 6, H1 = 22;                                              // der Bogen zeigt 06:00 bis 22:00
function arcGeom(W, H) { return { cx: W * 0.60, cy: H * 0.66, rx: W * 0.33, ry: H * 0.44 }; }
function arcPt(g, h, off = 0) {
  const a = Math.PI * (1 - (clamp(h, H0, H1) - H0) / (H1 - H0)), x = Math.cos(a), y = Math.sin(a);
  const nx = x / g.rx, ny = y / g.ry, nl = Math.hypot(nx, ny) || 1;
  return [g.cx + g.rx * x + (nx / nl) * off, g.cy - g.ry * y - (ny / nl) * off, a];
}
function arcPath(g, h0, h1, off = 0) {
  let d = "";
  for (let h = h0; h <= h1 + 1e-6; h += Math.max(0.05, (h1 - h0) / 120)) { const p = arcPt(g, h, off); d += (d ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }
  const p = arcPt(g, h1, off); return d + "L" + p[0].toFixed(1) + " " + p[1].toFixed(1);
}
function dayEvents(st, base) {
  const ev = (st.cal && st.cal.events) || [], out = [];
  for (const e of ev) { const s = new Date(e.s), t = new Date(e.e); if (e.allday || !sameDay(s, base)) continue; out.push({ s, e: t, busy: e.busy, title: e.title, priv: e.private }); }
  out.sort((a, b) => a.s - b.s);
  const tracks = [];                                                // überlappende Termine auf eigene Spuren legen
  for (const e of out) { let k = tracks.findIndex(end => end <= e.s); if (k < 0) { k = tracks.length; tracks.push(0); } tracks[k] = e.e; e.track = k; }
  return out;
}
function renderArc(now, st, W, H, u) {
  const g = arcGeom(W, H), hour = now.getHours() + now.getMinutes() / 60;                  // minutengenau: die Marke wandert nur einmal pro Minute
  const nextDay = Q.has("arcday") ? Q.get("arcday") === "1" : hour >= 19;
  const base = new Date(now.getFullYear(), now.getMonth(), now.getDate() + (nextDay ? 1 : 0));
  const evs = dayEvents(st, base), cal = st.cal;
  const col = e => e.busy === 3 ? "#f87171" : e.busy === 1 ? "#fbbf24" : e.busy === 0 ? "rgba(206,216,255,.5)" : "#8b9cff";
  let s = `<defs>
    <linearGradient id="fade" gradientUnits="userSpaceOnUse" x1="${g.cx - g.rx}" y1="0" x2="${g.cx + g.rx}" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".12" stop-color="#fff" stop-opacity=".5"/><stop offset=".88" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
    <radialGradient id="orb"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset=".25" stop-color="#cfd6ff" stop-opacity=".55"/><stop offset="1" stop-color="#8b9cff" stop-opacity="0"/></radialGradient>
    </defs>`;
  s += `<path d="${arcPath(g, H0, H1)}" fill="none" stroke="url(#fade)" stroke-width="${1.3 * u}"/>`;
  for (let h = H0; h <= H1; h++) {                                  // Stundenmarken
    const major = h % 2 === 0, p = arcPt(g, h, 0), q = arcPt(g, h, -(major ? 11 : 6) * u);
    s += `<path d="M${p[0].toFixed(1)} ${p[1].toFixed(1)}L${q[0].toFixed(1)} ${q[1].toFixed(1)}" stroke="#fff" stroke-opacity="${major ? .34 : .2}" stroke-width="${u}"/>`;
    if (major && h > H0 && h < H1) { const l = arcPt(g, h, -26 * u); s += `<text x="${l[0].toFixed(1)}" y="${(l[1] + 4 * u).toFixed(1)}" text-anchor="middle">${two(h)}</text>`; }
  }
  const isToday = !nextDay;
  if (isToday && hour > H0) s += `<path d="${arcPath(g, H0, Math.min(hour, H1))}" fill="none" stroke="#8b9cff" stroke-opacity=".55" stroke-width="${2.6 * u}" stroke-linecap="round"/>`;
  // Termine
  let cur = null, nxt = null;
  for (const e of evs) {
    const h0 = e.s.getHours() + e.s.getMinutes() / 60, h1 = Math.max(h0 + .12, e.e.getHours() + e.e.getMinutes() / 60), off = (13 + e.track * 11) * u;
    const past = isToday && e.e <= now, live = isToday && e.s <= now && e.e > now;
    if (live) cur = e; else if (!past && !nxt) nxt = e;
    const c = live ? "#5eead4" : col(e), op = past ? .28 : 1, dash = e.busy === 1 ? ` stroke-dasharray="${1 * u} ${9 * u}"` : "";
    if (live) s += `<path d="${arcPath(g, h0, h1, off)}" fill="none" stroke="${c}" stroke-width="${15 * u}" stroke-linecap="round" opacity=".16"/><path d="${arcPath(g, h0, h1, off)}" fill="none" stroke="${c}" stroke-width="${10.5 * u}" stroke-linecap="round" opacity=".22"/>`;   // statisches Leuchten (Weichzeichner und Animation würden die Seite ständig neu zeichnen lassen)
    s += `<path d="${arcPath(g, h0, h1, off)}" fill="none" stroke="${c}" stroke-opacity="${op}" stroke-width="${6.5 * u}" stroke-linecap="round"${dash}/>`;
    e.col = c; e.off = off; e.h0 = h0; e.h1 = h1;
  }
  // Jetzt-Marke
  const hp = clamp(isToday ? hour : H0, H0, H1), np = arcPt(g, hp, 0), parked = !isToday || hour < H0 || hour > H1;
  if (!parked) s += `<g><circle cx="${np[0].toFixed(1)}" cy="${np[1].toFixed(1)}" r="${15 * u}" fill="url(#orb)" opacity=".55"/><circle cx="${np[0].toFixed(1)}" cy="${np[1].toFixed(1)}" r="${9 * u}" fill="none" stroke="#fff" stroke-opacity=".75" stroke-width="${1.2 * u}"/><circle cx="${np[0].toFixed(1)}" cy="${np[1].toFixed(1)}" r="${3.2 * u}" fill="#fff"/></g>
    <text x="${np[0].toFixed(1)}" y="${(np[1] + 30 * u).toFixed(1)}" text-anchor="middle" class="ev-time">${hhmm(now)}</text>`;
  // Beschriftung: aktueller und nächster Termin
  // Beschriftungen weichen aus: Würden sie die Tageskarten, den 24-Stunden-Verlauf oder die Zusammenfassung in der Mitte überdecken, wandern sie auf die Innenseite des Bogens
  const resv = ["forecast", "hours", "ram", "llm"].map(id => id === "llm" ? $(id).firstElementChild : $(id)).filter(Boolean).map(el => el.getBoundingClientRect()).filter(r => r.width > 0).map(r => ({ x1: r.left, x2: r.right, y1: r.top, y2: r.bottom }));
  resv.push({ x1: g.cx - 150 * u, x2: g.cx + 150 * u, y1: g.cy - g.ry + 108 * u, y2: g.cy - g.ry + 238 * u });             // Zusammenfassung in der Mitte (sitzt etwas tiefer, damit der Scheitel für Beschriftungen frei bleibt)
  if (!parked) resv.push({ x1: np[0] - 30 * u, x2: np[0] + 30 * u, y1: np[1] - 16 * u, y2: np[1] + 40 * u });             // Jetzt-Marke samt Uhrzeit
  const overlap = b => resv.reduce((a, r) => a + Math.max(0, Math.min(b.x2, r.x2 + 8 * u) - Math.max(b.x1, r.x1 - 8 * u)) * Math.max(0, Math.min(b.y2, r.y2 + 8 * u) - Math.max(b.y1, r.y1 - 8 * u)), 0);
  const call = (e, tag) => {
    const mid = (e.h0 + e.h1) / 2, p = arcPt(g, mid, e.off), mins = Math.round((e.s - now) / 60000), dur = Math.round((e.e - e.s) / 60000);
    const sub = tag === "jetzt" ? `bis ${hhmm(e.e)}` : `${mins < 60 ? `in ${mins} Min.` : `in ${fmtDur(mins * 60)}`} · ${dur} Min.`, ttl = e.title || (e.priv ? "Privater Termin" : "Termin"), tm = `${hhmm(e.s)}${tag ? " · " + tag.toUpperCase() : ""}`;
    const wTxt = Math.max(ttl.length * 10.4, tm.length * 9.6, sub.length * 6.6) * u;                  // geschätzte Textbreite
    const cand = (off, inward) => { const q = arcPt(g, mid, off), side = q[0] < g.cx ? -1 : 1, dir = inward ? -side : side, tx = q[0] + dir * 12 * u, x1 = dir < 0 ? tx - wTxt : tx, b = { x1, x2: x1 + wTxt, y1: q[1] - 34 * u, y2: q[1] + 30 * u };
      return { q, dir, tx, b, ov: overlap(b) }; };                                                        // innen läuft der Text zur Bogenmitte hin (nicht in den Bogen hinein)
    const c = [cand(e.off + 34 * u, false), cand(-30 * u, true), cand(-72 * u, true), cand(e.off + 34 * u, true)].reduce((best, k) => k.ov < best.ov ? k : best), { q, dir, tx } = c, anc = dir < 0 ? "end" : "start";   // außen, innen, tief innen, zuletzt außen angesetzt und über den Bogen hinweg nach innen laufend: die mit der geringsten Überdeckung (bei Gleichstand die frühere)
    resv.push({ x1: c.b.x1, x2: c.b.x2, y1: c.b.y1, y2: c.b.y2 });                                      // gesetzte Beschriftung zählt für die nächste als belegt
    return `<path d="M${p[0].toFixed(1)} ${p[1].toFixed(1)}L${q[0].toFixed(1)} ${q[1].toFixed(1)}L${(q[0] + dir * 8 * u).toFixed(1)} ${q[1].toFixed(1)}" fill="none" stroke="${e.col}" stroke-opacity=".7" stroke-width="${u}"/>
      <text x="${tx.toFixed(1)}" y="${(q[1] - 18 * u).toFixed(1)}" text-anchor="${anc}" class="ev-time" fill="${e.col}">${tm}</text>
      <text x="${tx.toFixed(1)}" y="${(q[1] + 4 * u).toFixed(1)}" text-anchor="${anc}" class="ev-title">${esc(ttl)}</text>
      <text x="${tx.toFixed(1)}" y="${(q[1] + 24 * u).toFixed(1)}" text-anchor="${anc}" class="ev-sub">${sub}</text>`;
  };
  if (cur) s += call(cur, "jetzt");
  if (nxt) s += call(nxt, cur ? "danach" : "");
  // Mitte: Zusammenfassung des Tages
  const label = nextDay ? `MORGEN · ${WDS[base.getDay()].replace(".", "").toUpperCase()} ${base.getDate()}. ${MONS[base.getMonth()].toUpperCase()}` : "HEUTE";
  const left = isToday ? evs.filter(e => e.e > now).length : evs.length;
  let big, small;
  const cov = cal && cal.stale && cal.at ? new Date(cal.at * 1000) : null;                  // Zwischenstand deckt nur heute bis übermorgen ab (ab dem Tag des Standes)
  const unknown = cov && base > new Date(cov.getFullYear(), cov.getMonth(), cov.getDate() + 2);
  if (unknown) { big = "–"; small = "Termine unbekannt"; }
  else if (!cal) { big = "–"; small = "Kalender wird geladen …"; }
  else if (!cal.ok) { big = "Outlook"; small = cal.msg || "nicht verfügbar"; }
  else if (!evs.length) { big = "frei"; small = "keine Termine"; }
  else { big = isToday ? (left ? `${left} Termin${left > 1 ? "e" : ""}` : "Feierabend") : `${evs.length} Termin${evs.length > 1 ? "e" : ""}`;
         const f = evs.find(e => !isToday || e.e > now);
         small = cur ? `läuft bis ${hhmm(cur.e)} · danach ${left > 1 ? left - 1 + " weitere" : "frei"}` : left || !isToday ? `${isToday ? "noch " : ""}ab ${hhmm(f.s)} · bis ${hhmm(evs[evs.length - 1].e)}` : `${evs.length} heute erledigt`; }
  s += `<text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 124 * u).toFixed(1)}" text-anchor="middle" class="cap">${label}</text>
        <text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 168 * u).toFixed(1)}" text-anchor="middle" style="font-size:${40 * u}px;font-weight:200;fill:#f1f4ff;letter-spacing:-.01em">${esc(big)}</text>
        <text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 192 * u).toFixed(1)}" text-anchor="middle" class="ev-sub">${esc(small)}</text>`;
  if (cal && cal.stale && cal.at) {                                // Outlook ist weg: letzte bekannte Termine bleiben sichtbar, mit Stand
    const d = new Date(cal.at * 1000), when = sameDay(d, now) ? hhmm(d) : `${two(d.getDate())}.${two(d.getMonth() + 1)}. ${hhmm(d)}`;
    s += `<text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 218 * u).toFixed(1)}" text-anchor="middle" class="cap" style="fill:#fbbf24;opacity:.8">${cal.msg ? "OUTLOOK AUS · " : ""}STAND ${when}</text>`;
  }
  if (CACHE.arc !== s) { CACHE.arc = s; $("arc").setAttribute("viewBox", `0 0 ${W} ${H}`); $("arc").innerHTML = s; }
}
const CACHE = {};                                                // nur neu bauen, wenn sich der Inhalt wirklich ändert (spart Layout und Zeichnen)
function setHTML(id, html) { if (CACHE[id] !== html) { CACHE[id] = html; $(id).innerHTML = html; } }
function setText(id, t) { if (CACHE[id] !== t) { CACHE[id] = t; $(id).textContent = t; } }

/* ── Instrumentenband ───────────────────────────────────────────────────────────────────────── */
function spark(arr, lo, hi, color) {
  if (!arr || arr.length < 2) return `<svg viewBox="0 0 112 26"></svg>`;
  const mx = hi != null ? hi : Math.max(1e-9, ...arr), mn = lo != null ? lo : 0, n = arr.length;
  const pts = arr.map((v, i) => [i / (n - 1) * 112, 24 - clamp((v - mn) / (mx - mn || 1), 0, 1) * 22]);
  const d = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join("");
  const l = pts[n - 1];
  return `<svg viewBox="0 0 112 26" preserveAspectRatio="none"><path d="${d}L112 26L0 26Z" fill="${color}" fill-opacity=".12"/><path d="${d}" fill="none" stroke="${color}" stroke-width="1.3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/><circle cx="${l[0]}" cy="${l[1].toFixed(1)}" r="2" fill="${color}"/></svg>`;
}
const sev = (v, w, c) => v >= c ? "crit" : v >= w ? "warn" : "";
function inst(lab, val, sub, sp, cls = "") {                      // sub: eine Zeile oder eine Liste von Zeilen; ohne Verlauf bleibt der Platz frei, damit alle Werte auf einer Linie stehen
  const lines = (Array.isArray(sub) ? sub : [sub]).map(t => `<div class="sub">${t}</div>`).join("");
  return `<div class="inst ${cls}"><div class="lab">${lab}</div><div class="val">${val}</div>${lines}${sp || '<svg viewBox="0 0 112 26"></svg>'}</div>`;
}
/* Modellname fürs Etikett: letzter Pfadteil (auch bei „/models/…“), ohne Quantisierungs-/Formatkürzel (fp8, NVFP4, it, A3B …), höchstens drei Teile: „gemma-4-26b“, „Qwen3.6-35B“ */
const modelName = m => String(m || "").split("/").filter(Boolean).pop().split("-").filter(p => !/^(fp\d+|nvfp\d+|int\d+|awq|gptq|it|instruct|chat|a\d+b)$/i.test(p)).slice(0, 3).join("-");
const fmtTok = n => n < 1e3 ? `${Math.round(n)}` : n < 1e5 ? `${de(n / 1e3)} Tsd.` : n < 1e6 ? `${Math.round(n / 1e3)} Tsd.` : n < 1e9 ? `${de(n / 1e6)} Mio.` : `${de(n / 1e9)} Mrd.`;
/* KI-Rechner: nur Angaben, die etwas aussagen – Auslastung jetzt, Tempo, Nutzung in 24 h, Gesundheit der Hardware (alles nur, soweit der Rechner es meldet) */
function aiLines(a) {
  const x = a.extra || {}, L = [], hot = (t, w, c) => t >= c ? `<span style="color:var(--bad)">${Math.round(t)} °C</span>` : t >= w ? `<span style="color:var(--warn)">${Math.round(t)} °C</span>` : `${Math.round(t)} °C`;
  const busy = (a.run || 0) + (a.wait || 0);
  L.push((busy ? `${Math.round(a.run || 0)} läuft${a.wait ? ` · ${Math.round(a.wait)} wartet` : ""}` : "Leerlauf") + (a.kv != null ? ` · KV ${Math.round(a.kv)} %` : ""));
  const sp = []; if (x.tps) sp.push(`Ø ${Math.round(x.tps)} Tok/s je Anfrage`); if (x.ttft) sp.push(`1. Token ${de(x.ttft)} s`); if (sp.length) L.push(sp.join(" · "));
  const use = []; if (x.req24 != null) use.push(`${Math.round(x.req24).toLocaleString("de-DE")} Anfragen`); if (a.day && a.day[0] != null) use.push(`${fmtTok(a.day[0])} Tokens`); if (use.length) L.push("24 h: " + use.join(" · "));
  const hw = []; if (x.mem_used != null && x.mem_total) hw.push(`${Math.round(x.mem_used / 1e9)} von ${Math.round(x.mem_total / 1e9)} GB`); if (x.temp != null) hw.push(hot(x.temp, 75, 85)); if (hw.length) L.push(hw.join(" · "));
  return L;
}
function renderBand(now, st) {
  const s = st.sys || {}, h = LIVE.hist, out = [];
  if (s.ready) {
    out.push(inst("CPU", `${Math.round(s.cpu)}<small>%</small>`, `${s.freq ? de(s.freq / 1000) + " GHz · " : ""}${s.cores || "?"} Kerne`, spark(h.cpu, 0, 100, "#8b9cff"), sev(s.cpu, 70, 90)));
    out.push(inst("Arbeitsspeicher", `${Math.round(s.ram_pct)}<small>%</small>`, `${de(s.ram_used / 1e9)} von ${de(s.ram_total / 1e9)} GB`, spark(h.ram, 0, 100, "#5eead4"), sev(s.ram_pct, 80, 92)));
    out.push(inst("Netzwerk", `↓ ${fmtRate(s.rx)}`, `↑ ${fmtRate(s.tx).replace(/<[^>]+>/g, " ")} · ${esc((s.iface || "offline").replace(/ · .*/, ""))}`, spark(s.rx_hist, 0, null, "#5eead4"), "wide"));
    const dk = (s.disks || [])[0]; if (dk) out.push(inst(`Datenträger ${esc(dk.dev)}`, `${Math.round(dk.pct)}<small>%</small>`, `${de(dk.free / 1e9)} GB frei`, "", sev(dk.pct, 85, 95)));
    const b = s.battery, up = st.boot ? `Laufzeit ${fmtDur(now.getTime() / 1000 - st.boot)}` : "";          // Akku und Laufzeit teilen sich ein Feld (spart Breite)
    if (b) out.push(inst("Akku", `${Math.round(b.pct)}<small>%</small>`, [b.plugged ? "Netzbetrieb" : (b.left > 0 ? fmtDur(b.left) + " Rest" : "Akkubetrieb"), up].filter(Boolean), "", !b.plugged && b.pct <= 20 ? "crit" : ""));
    else if (st.boot) out.push(inst("Laufzeit", fmtDur(now.getTime() / 1000 - st.boot).replace(" Min.", "<small>Min.</small>").replace(" Std. ", "<small>Std.</small> "), `seit ${hhmm(new Date(st.boot * 1000))} Uhr`, ""));
  }
  for (const a of st.ai || []) {
    const nm = esc((a.name || "KI").replace(/ · .*/, ""));
    if (a.kind === "health") out.push(inst(nm, "läuft", esc(a.label || "erreichbar") + (a.version ? ` · v${esc(a.version)}` : ""), "", "ai"));
    else out.push(inst(`${nm}${a.model ? " · " + esc(modelName(a.model)) : ""}`, `${de(a.gen || 0)}<small>Tok/s</small>`, aiLines(a), spark(a.hist, 0, Math.max(10, ...(a.hist || [0])), "#5eead4"), "ai wide"));
  }
  if (!(st.ai || []).length && st.ai_searching === false && st.sys) out.push(inst("KI-Rechner", "–", "keiner in diesem Netz", "", "off"));
  if (CACHE.band !== out.join("")) { setHTML("band", out.join("")); fitBand(); }
}
/* ── Speicher: wohin der belegte Arbeitsspeicher geht ───────────────────────────────────────── */
const fmtMem = b => b >= 1e9 ? `${de(b / 1e9)} GB` : `${Math.round(b / 1e6)} MB`;
/* Die Teile ergeben zusammen genau die belegte Menge (gesamt − verfügbar, wie im Task-Manager). „Geteilt & Cache“ ist der Rest: gemeinsam genutzte Seiten
   (Programmbibliotheken, Dateien), Dateicache u. Ä., das sich keinem Programm allein zuordnen lässt. */
const RAMPARTS = [["prog", "Programme", "#8b9cff"], ["comp", "Komprimiert", "#5eead4"], ["gpu", "Grafik", "#fbbf24"], ["kern", "Windows", "#f0abfc"], ["rest", "Geteilt & Cache", "rgba(206,216,255,.42)"]];
function renderRam(st) {
  const r = st.ramtop || [], sp = st.ramsplit, total = (st.sys || {}).ram_total;
  if (!r.length || !sp) { setHTML("ram", ""); return; }
  const parts = RAMPARTS.map(([k, lab, col]) => ({ lab, col, v: sp[k] || 0 })).filter(p => p.v > 0);
  const rows = r.map(x => ({ ...x })), shown = r.reduce((a, x) => a + x.mem, 0), more = (sp.prog || 0) - shown, nmore = (sp.nprog || 0) - r.length;
  if (nmore > 0 && more > 0.02e9) rows.push({ name: `+ ${nmore} weitere`, mem: more, n: 0, rest: true });
  const mx = Math.max(1, ...rows.map(x => x.mem));
  setHTML("ram", `<div class="rh"><span>Speicher · belegt</span><span>${fmtMem(sp.used)}${total ? ` · ${Math.round(sp.used / total * 100)} %` : ""}</span></div>`
    + `<div class="sb">${parts.map(p => `<i style="flex:${p.v.toFixed(0)};background:${p.col}"></i>`).join("")}</div>`
    + `<div class="sl">${parts.map(p => `<span><b style="background:${p.col}"></b>${p.lab} ${de(p.v / 1e9)}</span>`).join("")}</div>`
    + `<div class="rows">${rows.map((x, i) => `<div class="r${i === 0 ? " first" : ""}${x.rest ? " more" : ""}"><div class="nm">${esc(x.name)}${x.n > 1 ? `<small>× ${x.n}</small>` : ""}</div><div class="bar"><i style="width:${Math.max(3, x.mem / mx * 100).toFixed(1)}%"></i></div><div class="v">${fmtMem(x.mem)}</div></div>`).join("")}</div>`);
}

/* ── KI-Aktivität (Langfuse): erscheint nur, wenn ein Lauf arbeitet oder eben fertig wurde ───────── */
const STEP = { GENERATION: ["Generierung", "gen"], TOOL: ["Werkzeug", "tool"], RETRIEVER: ["Abruf", "ret"], AGENT: ["Agent", "agent"], CHAIN: ["Kette", "chain"], EMBEDDING: ["Einbettung", "emb"],
  EVALUATOR: ["Bewertung", "eval"], GUARDRAIL: ["Prüfung", "eval"], SPAN: ["Schritt", "span"], EVENT: ["Ereignis", "span"] };
const STEPICON = {                                                           // Linienzeichen im 24er Raster
  gen: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8Z"/><path d="M19 15v4M17 17h4"/>',
  tool: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  ret: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
  agent: '<circle cx="6" cy="6" r="2.2"/><circle cx="18" cy="12" r="2.2"/><circle cx="6" cy="18" r="2.2"/><path d="M8.2 6H12a4 4 0 0 1 4 4M8.2 18H12a4 4 0 0 0 4-4"/>',
  chain: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  emb: '<path d="M5 5h.01M12 5h.01M19 5h.01M5 12h.01M12 12h.01M19 12h.01M5 19h.01M12 19h.01M19 19h.01" stroke-width="2.6"/>',
  eval: '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
  span: '<path d="M5 12h14M13 6l6 6-6 6"/>', done: '<path d="M5 12.5l4.5 4.5L19 7.5"/>' };
const fmtSpan = s => s < 60 ? `${Math.max(0, Math.round(s))} s` : fmtClock(s);
const fmtClock = s => { s = Math.max(0, Math.floor(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return (h ? `${h}:${two(m)}` : `${m}`) + `:${two(s % 60)}`; };
const BUSY = {};                                                             // seit wann ein KI-Rechner Arbeit hat (Zeit des ersten Bildes mit Last)
/* Live-Zeilen aus den KI-Rechnern selbst: vLLM meldet laufende und wartende Anfragen und das Tempo, ganz ohne Langfuse und für jede Anwendung. Langfuse liefert das
   „Was“ (Name des Laufs, Schritt, Modell), aber bei vielen Pipelines erst nach dem Ende des Laufs – darum zeigt der Rechner das „Jetzt“. */
function serverRuns(st, nowS) {
  const out = [];
  for (const a of st.ai || []) {
    if (a.kind === "health" || a.up === false) continue;
    const busy = (a.run || 0) + (a.wait || 0) > 0 || (a.gen || 0) > 0.5;
    if (!busy) { delete BUSY[a.name]; continue; }
    BUSY[a.name] = BUSY[a.name] || nowS;
    out.push({ srv: true, state: "run", type: "GENERATION", title: (a.name || "KI").replace(/ · .*/, ""), model: a.model || "", t0: BUSY[a.name], run: a.run || 0, wait: a.wait || 0, gen: a.gen || 0 });
  }
  return out;
}
function renderLlm(st) {
  const L = st.llm, nowS = Date.now() / 1000, all = [...serverRuns(st, nowS), ...(L && L.runs ? L.runs : [])];
  if (!all.length) { setHTML("llm", ""); return; }
  const live = all.filter(r => r.state === "run").length, rows = all.slice(0, 3), more = Math.max(0, all.length - 3) + ((L && L.more) || 0);
  const row = r => {
    if (r.srv) {                                                              // Rechner mit Last: Anfragen und Tempo, Modell als Zusatz
      const l2 = [`${Math.round(r.run)} läuft`, r.wait ? `${Math.round(r.wait)} wartet` : "", r.gen ? `${de(r.gen, 0)} Tok/s` : ""].filter(Boolean).join(" · ");
      return `<div class="lr run"><div class="li"><svg viewBox="0 0 24 24">${STEPICON.gen}</svg></div><div><div class="l1">${esc(r.title)}${r.model ? `<span class="md">${esc(modelName(r.model))}</span>` : ""}</div>`
        + `<div class="l2"><em>Generierung</em>${l2}</div></div><div class="lt">${fmtClock(nowS - r.t0)}<small>läuft</small></div></div>`;
    }
    const [label, ic] = STEP[r.type] || STEP.SPAN, done = r.state === "done", title = r.title || r.step || "KI-Lauf", sub = r.step && r.step !== title ? r.step : "";
    const meta = [r.n > 1 ? `${r.n} Schritte` : "", r.tok ? `${fmtTok(r.tok)} Tokens` : ""].filter(Boolean).join(" · ");
    return `<div class="lr ${done ? "done" : "run"}${r.err ? " err" : ""}"><div class="li"><svg viewBox="0 0 24 24">${STEPICON[done ? "done" : ic]}</svg></div>`
      + `<div><div class="l1">${esc(title)}${r.model ? `<span class="md">${esc(modelName(r.model))}</span>` : ""}</div>`
      + `<div class="l2"><em>${done ? "Fertig" : label}</em>${esc(sub)}${sub && meta ? " · " : ""}${meta}</div></div>`
      + `<div class="lt">${done ? `vor ${fmtSpan(nowS - r.t1)}` : fmtClock(nowS - r.t0)}<small>${done ? `Dauer ${fmtSpan(r.t1 - r.t0)}` : "läuft"}</small></div></div>`;
  };
  setHTML("llm", `<div class="lcard"><div class="lh${live ? "" : " idle"}"><i class="dot"></i><span>${live ? "KI arbeitet" : "KI fertig"}</span><span class="lc">${live ? `${live} aktiv` : ""}${more ? `${live ? " · " : ""}+${more} weitere` : ""}</span></div>${rows.map(row).join("")}</div>`);
}
/* Werden es zu viele Felder (z. B. mehrere KI-Rechner zu Hause plus die im Büro per VPN), schrumpft das Band auf die verfügbare Breite, statt rechts abgeschnitten zu werden */
function fitBand() {
  const b = $("band"); b.style.transform = ""; b.style.width = "";
  const kids = [...b.children], gap = 24 * U, avail = b.clientWidth;
  const need = kids.reduce((a, c) => a + c.offsetWidth, 0) + gap * Math.max(0, kids.length - 1);
  if (need > avail && avail > 0) { const s = Math.max(0.55, avail / need); b.style.transformOrigin = "0 0"; b.style.width = (avail / s) + "px"; b.style.transform = `scale(${s})`; }
}

/* ── Szene ──────────────────────────────────────────────────────────────────────────────────── */
let W = 0, Hh = 0, DPR = 1, U = 1, SKYSIG = "";
const SDPR = () => Math.min(DPR, 1.5);                         // die Skyline ist eine ruhige Fläche: 1,5-fache Auflösung genügt und spart Speicher
function resize() {
  W = innerWidth; Hh = innerHeight; DPR = Math.min(devicePixelRatio || 1, 2.5); U = Hh / 1080;
  document.documentElement.style.setProperty("--u", U + "px");
  Sky.resize(Math.round(W * DPR), Math.round(Hh * DPR), Q.has("q") ? +Q.get("q") : 0.4);
  Skyline.draw(Math.round(W * SDPR()), Math.round(Hh * SDPR()), LAST.scene, LAST.scene.night);
  SKYSIG = "";                                                  // Zeichenfläche wurde neu angelegt: Himmel sofort neu zeichnen
  update();
}
const LAST = { scene: sceneAt(Date.now(), { lat: 50.1109, lon: 8.6821 }, { code: 3 }) };

function update() {
  const now = nowDate(), st = LIVE.state || {}, loc = st.loc || { lat: 50.1109, lon: 8.6821, name: "Frankfurt am Main" };
  const cur = st.wx && st.wx.cur, over = {};
  if (Q.has("code")) over.code = +Q.get("code");
  const ov = {}; for (const k of ["cover", "rain", "snow", "fog", "storm"]) if (Q.has(k)) ov[k] = +Q.get(k);
  const sc = sceneAt(now.getTime(), loc, { code: over.code != null ? over.code : (cur ? cur.code : 3), over: ov });
  LAST.scene = sc;
  const wind = cur ? Math.sin(cur.wdir * RAD) * clamp(cur.wind / 15, 0.2, 2.5) * 0.008 : 0.004;
  // Der Himmel ist ein Standbild (keine Animation, kein Dauerbetrieb der Grafikkarte): neu gezeichnet wird nur, wenn die Minute wechselt
  // (Sonne, Mond und Farben wandern, die Wolken rücken ein kleines Stück) oder sich das Wetter ändert.
  const sig = [Math.floor(now.getTime() / 60000), sc.w.cover, sc.w.rain, sc.w.snow, sc.w.fog].join();
  if (sig !== SKYSIG) {
    SKYSIG = sig;
    Sky.set({ zen: sc.zen, hor: sc.hor, glow: sc.glow, lit: sc.lit, dark: sc.dark, sun: [sc.sunScr.x, sc.sunScr.y, sc.sunVis, 0], moon: [sc.moonScr.x, sc.moonScr.y, sc.phase, sc.moonVis],
      cover: sc.w.cover, rain: sc.w.rain, snow: sc.w.snow, fog: sc.w.fog, wind, stars: sc.night, city: sc.night, day: sc.day });
    Sky.frame((now.getTime() / 1000 % 86400) * 0.1);            // kleine Zahl, damit die Genauigkeit im Shader reicht
  }
  Skyline.draw(Math.round(W * SDPR()), Math.round(Hh * SDPR()), sc, sc.night);
  renderHero(now, st, over); renderRam(st); renderLlm(st); renderArc(now, st, W, Hh, U); renderBand(now, st);
  Events.update(now, st, loc, sc, W, Hh, U);
  const age = (Date.now() - LIVE.at) / 1000;
  const lfBad = st.llm && st.llm.ok === false && st.llm.bad_s > 90 ? `Langfuse: ${st.llm.msg || "nicht erreichbar"}` : "";          // erst nach anderthalb Minuten Störung, kurze Aussetzer (Netzwechsel) bleiben unsichtbar
  setText("status", [LIVE.at ? (age > 12 ? "Daten fehlen" : "") : (Q.has("mock") ? "Demo" : ""), lfBad].filter(Boolean).join(" · "));
}

addEventListener("resize", resize);
resize();
const DBG = Q.has("dbg"); let UT = 0, UN = 0, PAUSED = false, updTimer = 0;
const TICK_MS = 4000;                                            // Werte und Uhr alle 4 s: für ein Hintergrundbild reicht das, und jede Aktualisierung kostet einen Bildaufbau
const tickFn = () => { const t0 = performance.now(); update(); if (DBG) { UT += performance.now() - t0; if (++UN === 10) { console.log(`[lw] update(): ${(UT / UN).toFixed(1)} ms im Mittel`); UT = UN = 0; } } };
updTimer = setInterval(tickFn, TICK_MS);
/* Pause, solange der Desktop verdeckt ist: die Aktualisierung steht still, das letzte Bild bleibt stehen (kein Flackern beim Aufdecken) */
window.livewall.setPaused = function (p) {
  if (p === PAUSED) return; PAUSED = p;
  if (p) clearInterval(updTimer);
  else { update(); updTimer = setInterval(tickFn, TICK_MS); }
};
