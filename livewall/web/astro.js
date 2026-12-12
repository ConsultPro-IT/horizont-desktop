/* Sonne, Mond, Himmelsfarben und Wetter → Szenenwerte. Alles hier ist reine Rechnung, keine Zeichnung. */
"use strict";
const RAD = Math.PI / 180;
const HY = 0.20;                                                              // Wasserlinie: Anteil der Bildhöhe von unten
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const mixv = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

/* Sonnen- und Mondstand nach den bekannten Näherungsformeln (Genauigkeit: Bruchteile eines Grades, reicht für ein Bild). */
function days(ms) { return ms / 86400000 - 0.5 + 2440588 - 2451545; }
function sidereal(d, lw) { return RAD * (280.16 + 360.9856235 * d) - lw; }
function altaz(H, phi, dec) {
  return { alt: Math.asin(Math.sin(phi) * Math.sin(dec) + Math.cos(phi) * Math.cos(dec) * Math.cos(H)),
           az: Math.atan2(Math.sin(H), Math.cos(H) * Math.sin(phi) - Math.tan(dec) * Math.cos(phi)) };
}
function sunPos(ms, lat, lon) {
  const d = days(ms), M = RAD * (357.5291 + 0.98560028 * d);
  const C = RAD * (1.9148 * Math.sin(M) + 0.02 * Math.sin(2 * M) + 0.0003 * Math.sin(3 * M));
  const L = M + C + RAD * 102.9372 + Math.PI, e = RAD * 23.4397;
  const dec = Math.asin(Math.sin(L) * Math.sin(e)), ra = Math.atan2(Math.sin(L) * Math.cos(e), Math.cos(L));
  const a = altaz(sidereal(d, RAD * -lon) - ra, RAD * lat, dec);
  return { alt: a.alt / RAD, az: (a.az / RAD + 180 + 360) % 360 };          // Azimut ab Norden im Uhrzeigersinn
}
function moonPos(ms, lat, lon) {
  const d = days(ms), L = RAD * (218.316 + 13.176396 * d), M = RAD * (134.963 + 13.064993 * d), F = RAD * (93.272 + 13.22935 * d);
  const l = L + RAD * 6.289 * Math.sin(M), b = RAD * 5.128 * Math.sin(F), e = RAD * 23.4397;
  const ra = Math.atan2(Math.sin(l) * Math.cos(e) - Math.tan(b) * Math.sin(e), Math.cos(l));
  const dec = Math.asin(Math.sin(b) * Math.cos(e) + Math.cos(b) * Math.sin(e) * Math.sin(l));
  const a = altaz(sidereal(d, RAD * -lon) - ra, RAD * lat, dec);
  return { alt: a.alt / RAD, az: (a.az / RAD + 180 + 360) % 360 };
}
function moonPhase(ms) {                                                      // 0 Neumond, 0,5 Vollmond
  const ref = Date.UTC(2000, 0, 6, 18, 14), syn = 29.530588853 * 86400000;
  return (((ms - ref) / syn) % 1 + 1) % 1;
}
/* Tagesverlauf der Sonne für eine Stunde-Reihe (Aufgang, Untergang) */
function sunTimes(day, lat, lon) {
  const t0 = new Date(day.getFullYear(), day.getMonth(), day.getDate()).getTime(); let rise = null, set = null, prev = sunPos(t0, lat, lon).alt;
  for (let m = 5; m <= 1440; m += 5) {
    const a = sunPos(t0 + m * 60000, lat, lon).alt;
    if (prev < -0.833 && a >= -0.833 && rise === null) rise = t0 + m * 60000;
    if (prev >= -0.833 && a < -0.833) set = t0 + m * 60000;
    prev = a;
  }
  return { rise, set };
}

/* Blickfeld: Wir schauen nach Süden. Waagerecht ±FOVX/2 um Süd, senkrecht ab Horizont bis FOVY. */
const FOVX = 150, FOVY = 46;
function toScreen(az, alt, hy) {                                              // weich gestaucht: Sonne und Mond bleiben immer im Bild (auch der hohe Wintermond)
  const da = ((az - 180 + 540) % 360) - 180;
  return { x: 0.5 + 0.5 * Math.tanh(da / (FOVX * 0.5)) * 0.98, y: hy + (1 - hy) * (1 - Math.exp(-Math.max(alt, -8) / 30)) * 0.96 };
}

/* Himmelsfarben nach Sonnenhöhe (Grad): Zenit, Horizont, Leuchten um die Sonne */
const KEYS = [
  { e: -18, z: [0.008, 0.012, 0.040], h: [0.020, 0.030, 0.085], g: [0.00, 0.00, 0.00] },
  { e: -12, z: [0.020, 0.036, 0.115], h: [0.070, 0.075, 0.220], g: [0.16, 0.09, 0.28] },
  { e:  -6, z: [0.050, 0.095, 0.270], h: [0.340, 0.215, 0.440], g: [0.85, 0.34, 0.34] },
  { e:  -1, z: [0.100, 0.215, 0.470], h: [0.950, 0.500, 0.320], g: [1.00, 0.55, 0.25] },
  { e:   6, z: [0.140, 0.350, 0.650], h: [0.980, 0.760, 0.520], g: [1.00, 0.75, 0.40] },
  { e:  15, z: [0.130, 0.400, 0.720], h: [0.700, 0.820, 0.950], g: [1.00, 0.90, 0.70] },
  { e:  40, z: [0.100, 0.380, 0.750], h: [0.620, 0.800, 0.960], g: [1.00, 1.00, 0.90] },
];
function keyAt(e) {
  if (e <= KEYS[0].e) return KEYS[0]; if (e >= KEYS[KEYS.length - 1].e) return KEYS[KEYS.length - 1];
  let i = 0; while (KEYS[i + 1].e < e) i++;
  const a = KEYS[i], b = KEYS[i + 1], t = (e - a.e) / (b.e - a.e);
  return { z: mixv(a.z, b.z, t), h: mixv(a.h, b.h, t), g: mixv(a.g, b.g, t) };
}

/* Wetter (WMO-Code) → Bewölkung, Regen, Schnee, Nebel, Gewitter */
function wxScene(code, over) {
  const s = { cover: 0.12, rain: 0, snow: 0, fog: 0, storm: 0 };
  if (code != null) wxCode(code, s);
  if (over) for (const k in over) s[k] = over[k];                             // zum Gestalten: ?cover=.5&rain=1 …
  return s;
}
function wxCode(code, s) {
  if (code === 0) s.cover = 0.04; else if (code === 1) s.cover = 0.22; else if (code === 2) s.cover = 0.55; else if (code === 3) s.cover = 0.95;
  else if (code === 45 || code === 48) { s.cover = 0.9; s.fog = 0.75; }
  else if (code >= 51 && code <= 57) { s.cover = 0.96; s.rain = code >= 55 ? 0.45 : 0.25; }
  else if (code >= 61 && code <= 67) { s.cover = 0.98; s.rain = code >= 65 ? 1.0 : code >= 63 ? 0.7 : 0.4; }
  else if (code >= 71 && code <= 77) { s.cover = 0.95; s.snow = code >= 75 ? 1.0 : code >= 73 ? 0.7 : 0.4; }
  else if (code >= 80 && code <= 82) { s.cover = 0.8; s.rain = code === 82 ? 1.0 : code === 81 ? 0.75 : 0.5; }
  else if (code === 85 || code === 86) { s.cover = 0.85; s.snow = 0.6; }
  else if (code >= 95) { s.cover = 1.0; s.rain = 1.0; s.storm = 1; }
  else s.cover = 0.6;
}

/* Sternschnuppenschauer: Name, Höhepunkt (Monat, Tag), Breite des Höhepunkts in Tagen, Stundenrate bei idealem Himmel (ZHR), Radiant (Rektaszension °, Deklination °) */
const SHOWERS = [["Quadrantiden", 1, 4, 0.7, 110, 230, 49], ["Lyriden", 4, 22.5, 1.5, 18, 271, 34], ["Perseiden", 8, 12.7, 2.5, 100, 48, 58], ["Orioniden", 10, 21.5, 3, 20, 95, 16],
                 ["Leoniden", 11, 17.5, 1.2, 15, 152, 22], ["Geminiden", 12, 14, 2, 150, 112, 33], ["Ursiden", 12, 22.5, 1.5, 10, 217, 76]];
function showerNow(ms, loc, sc) {                                             // der gerade stärkste Schauer: { name, zhr, act, alt, az, rate } mit rate = angezeigte Sternschnuppen pro Stunde (0 = keine)
  const yr = new Date(ms).getFullYear(), d = days(ms); let best = null;
  for (const [name, mo, dy, hw, zhr, ra, dec] of SHOWERS) {
    let dd = 1e9; for (const y of [yr - 1, yr, yr + 1]) dd = Math.min(dd, Math.abs(ms - (Date.UTC(y, mo - 1, 1) + (dy - 1) * 86400000)) / 86400000);
    const act = Math.exp(-((dd / hw) ** 2)); if (act < 0.05) continue;
    const a = altaz(sidereal(d, RAD * -loc.lon) - ra * RAD, RAD * loc.lat, dec * RAD), alt = a.alt / RAD, az = (a.az / RAD + 180 + 360) % 360;
    if (!best || zhr * act > best.zhr * best.act) best = { name, zhr, act, alt, az };
  }
  if (!best) return null;
  const illum = 0.5 - 0.5 * Math.cos(2 * Math.PI * sc.phase), dark = smooth(0.5, 0.95, sc.night), moon = 1 - 0.65 * illum * smooth(0, 12, sc.moon.alt), sky = Math.pow(1 - sc.w.cover, 1.6);
  best.rate = best.alt > 5 ? best.zhr * best.act * Math.sin(best.alt * RAD) * dark * moon * sky * 0.14 : 0;       // Stadthimmel und Bildausschnitt: gut ein Zehntel der Stundenrate wird gezeigt
  return best;
}

/* Alles, was die Szene pro Moment braucht */
function sceneAt(ms, loc, wx) {
  const sun = sunPos(ms, loc.lat, loc.lon), moon = moonPos(ms, loc.lat, loc.lon), phase = moonPhase(ms);
  const k = keyAt(sun.alt), w = wxScene(wx ? wx.code : null, wx && wx.over);
  const day = smooth(-4, 8, sun.alt), night = 1 - smooth(-14, -3, sun.alt);
  // Bedeckter Himmel: Farben zum Grau ziehen und abdunkeln
  const grey = (c, amt, dark) => { const l = c[0] * .3 + c[1] * .59 + c[2] * .11; return mixv(c, [l * .92, l * .98, l * 1.08], amt).map(v => v * dark); };
  const cov = w.cover * 0.82;
  const zen = grey(k.z, cov, 1 - 0.30 * w.cover * day);
  const hor = grey(k.h, cov * 0.9, 1 - 0.22 * w.cover * day);
  const glow = k.g.map(v => v * (1 - 0.85 * w.cover));
  // Wolkenfarben: hell = beleuchtete Seite, dunkel = Unterseite
  const lit = mixv([0.030, 0.040, 0.075], mixv([0.62, 0.66, 0.74], [1.0, 0.98, 0.95], 1 - w.cover), day);
  const tw = smooth(-8, 2, sun.alt) * (1 - smooth(2, 14, sun.alt));            // Dämmerung: Wolken färben sich
  const litT = mixv(lit, mixv(k.g, [1, 1, 1], .18), tw * (1 - 0.55 * w.cover));
  const dark = mixv(litT.map(v => v * 0.34), zen.map(v => v * 0.55), 0.35);
  const sunScr = toScreen(sun.az, sun.alt, HY), moonScr = toScreen(moon.az, moon.alt, HY);
  const glint = (1 - smooth(1, 4, sun.alt)) * smooth(-2, -0.3, sun.alt) * Math.pow(1 - w.cover, 1.3);       // Sonne knapp über oder unter der Skyline: die Fenster glühen auf
  return { sun, moon, phase, zen, hor, glow, lit: litT, dark, day, night, w, sunScr, moonScr, glint,
           sunVis: smooth(-2.5, 2.5, sun.alt) * (1 - 0.92 * w.cover), moonVis: smooth(-3, 3, moon.alt) * (1 - 0.88 * w.cover) * (1 - 0.75 * day) };
}
