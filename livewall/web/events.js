/* Seltene Momente: Sternschnuppen in Schauer-Nächten und ISS-Überflüge. Sie werden in eine kleine SVG-Ebene (#fx) hinter der Skyline gezeichnet.
   Ohne Ereignis bleibt die Ebene leer und kostet nichts; es gibt keine Dauer-Animation (eine Sternschnuppe blendet 2,4 s lang aus, dann ist wieder Ruhe). */
"use strict";
const Events = (() => {
  const svg = document.getElementById("fx"), NS = "http://www.w3.org/2000/svg";
  const gIss = document.createElementNS(NS, "g"); svg.appendChild(gIss);
  let held = [], seq = 0, issSig = "";
  const STEP_MS = 4000;                                                          // Abstand der Aktualisierungen (entspricht TICK_MS in app.js, das beim ersten Aufruf noch nicht angelegt ist)
  const scr = (az, alt, W, H) => { const s = toScreen(az, alt, HY); return [s.x * W, (1 - s.y) * H]; };    // toScreen: y von unten, hier in Bildpunkte von oben

  /* Sternschnuppe: ein heller Strich, der vom Radianten (dem Punkt, aus dem der Schauer zu kommen scheint) wegweist, und ausblendet */
  function meteor(W, H, u, rad, keep) {
    const R = scr(rad.az, rad.alt, W, H);
    let P, d, tries = 0;
    do { P = [W * (0.06 + 0.9 * Math.random()), H * (0.05 + 0.5 * Math.random())]; d = [P[0] - R[0], P[1] - R[1]]; } while (Math.hypot(d[0], d[1]) < 140 * u && ++tries < 10);
    const n = Math.hypot(d[0], d[1]) || 1, L = (70 + Math.random() * 150) * u, e = [P[0] + d[0] / n * L, P[1] + d[1] / n * L], id = "mt" + (++seq);
    const g = document.createElementNS(NS, "g");
    g.style.cssText = `opacity:1;transition:opacity ${keep ? 0 : 2.4}s ease-out`;
    g.innerHTML = `<defs><linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="${P[0].toFixed(1)}" y1="${P[1].toFixed(1)}" x2="${e[0].toFixed(1)}" y2="${e[1].toFixed(1)}"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff" stop-opacity=".95"/></linearGradient></defs>
      <line x1="${P[0].toFixed(1)}" y1="${P[1].toFixed(1)}" x2="${e[0].toFixed(1)}" y2="${e[1].toFixed(1)}" stroke="url(#${id})" stroke-width="${1.5 * u}" stroke-linecap="round"/>
      <circle cx="${e[0].toFixed(1)}" cy="${e[1].toFixed(1)}" r="${1.7 * u}" fill="#fff" opacity=".9"/>`;
    svg.appendChild(g);
    if (keep) held.push(g);
    else { requestAnimationFrame(() => requestAnimationFrame(() => { g.style.opacity = 0; })); setTimeout(() => g.remove(), 2800); }
  }

  /* ISS-Überflug: die Bahn als feine gestrichelte Linie vorab, während des Überflugs eine helle Spur mit Kopf */
  function mockPass(nowS) {                                                  // ?iss=12 → Überflug in 12 Minuten, ?iss=0 → gerade mittendrin
    const m = +Q.get("iss") || 0, t0 = m > 0 ? nowS + m * 60 : nowS - 110, path = [];
    for (let i = 0; i <= 24; i++) { const f = i / 24; path.push([i * 10, 250 - 140 * f, 8 + 54 * Math.sin(Math.PI * f)]); }
    return { t0, t1: t0 + 240, max: 62, path };
  }
  function posAt(p, nowS) {
    const t = nowS - p.t0, a = p.path;
    if (t <= a[0][0]) return { az: a[0][1], alt: a[0][2] };
    for (let i = 1; i < a.length; i++) if (t <= a[i][0]) { const f = (t - a[i - 1][0]) / (a[i][0] - a[i - 1][0] || 1); return { az: a[i - 1][1] + (a[i][1] - a[i - 1][1]) * f, alt: a[i - 1][2] + (a[i][2] - a[i - 1][2]) * f }; }
    return { az: a[a.length - 1][1], alt: a[a.length - 1][2] };
  }
  function iss(now, st, W, H, u) {
    const nowS = now.getTime() / 1000, list = Q.has("iss") ? [mockPass(nowS)] : (st.iss && st.iss.passes) || [];
    const p = list.find(q => q.path && q.path.length > 1 && nowS <= q.t1 + 25 && nowS >= q.t0 - 1800);
    let html = "";
    if (p) {
      const live = nowS >= p.t0 && nowS <= p.t1 + 25, pts = p.path.map(([dt, az, alt]) => scr(az, alt, W, H));
      const line = a => a.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + " " + q[1].toFixed(1)).join("");
      html += `<path d="${line(pts)}" fill="none" stroke="#fff" stroke-opacity="${live ? .16 : .24}" stroke-width="${u}" stroke-dasharray="${2 * u} ${7 * u}" stroke-linecap="round"/>`;
      let capt, sub;
      const g = arcGeom(W, H), a0 = p.path[0][1], a1 = p.path[p.path.length - 1][1], mins = Math.round((p.t0 - nowS) / 60), dur = Math.max(1, Math.round((p.t1 - p.t0) / 60));
      if (live) {
        const tr = [], cur = posAt(p, Math.min(nowS, p.t1));
        for (let i = 0; i < p.path.length; i++) if (p.t0 + p.path[i][0] <= nowS) tr.push(pts[i]);
        const head = scr(cur.az, cur.alt, W, H); tr.push(head);
        html += `<path d="${line(tr)}" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="${1.8 * u}" stroke-linecap="round"/>
          <circle cx="${head[0].toFixed(1)}" cy="${head[1].toFixed(1)}" r="${11 * u}" fill="#fff" opacity=".13"/><circle cx="${head[0].toFixed(1)}" cy="${head[1].toFixed(1)}" r="${3 * u}" fill="#fff"/>
          <text x="${(head[0] + 14 * u).toFixed(1)}" y="${(head[1] - 9 * u).toFixed(1)}" class="cap">ISS</text>`;
        capt = "ISS-ÜBERFLUG · JETZT"; sub = `noch ${Math.max(0, Math.round(p.t1 - nowS))} s · höchster Punkt ${Math.round(p.max)}°`;
      } else {
        capt = `ISS-ÜBERFLUG · ${hhmm(new Date(p.t0 * 1000))}`; sub = `in ${mins < 1 ? "weniger als 1" : mins} Min. · ${dur} Min. sichtbar · bis ${Math.round(p.max)}° · ${compass(a0)} → ${compass(a1)}`;
      }
      html += `<text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 262 * u).toFixed(1)}" text-anchor="middle" class="cap" style="fill:#cfd8ff">${capt}</text>
        <text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 284 * u).toFixed(1)}" text-anchor="middle" class="ev-sub">${sub}</text>`;
    }
    return html;
  }

  function update(now, st, loc, sc, W, H, u) {
    for (const g of held) g.remove(); held = [];                               // Vorführbilder (?meteor): nur das neueste Bild bleibt stehen
    const forced = Q.has("meteor") ? Math.max(1, +Q.get("meteor") || 1) : 0;
    const sh = forced ? { name: "Geminiden", rate: 0, zhr: 150, act: 1, az: 100, alt: 48 } : showerNow(now.getTime(), loc, sc);
    if (forced) for (let i = 0; i < forced * 3; i++) meteor(W, H, u, sh, true);
    else if (sh && sh.rate > 0 && Math.random() < sh.rate * STEP_MS / 3600000) meteor(W, H, u, sh, false);
    let html = iss(now, st, W, H, u);
    if (!html && sh && sh.act > 0.3 && sh.rate >= 0.5) {          // kein Überflug: in Schauer-Nächten ein leiser Hinweis in der Mitte
      const g = arcGeom(W, H);
      html = `<text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 262 * u).toFixed(1)}" text-anchor="middle" class="cap" style="fill:#cfd8ff">STERNSCHNUPPEN · ${sh.name.toUpperCase()}</text>
        <text x="${g.cx.toFixed(1)}" y="${(g.cy - g.ry + 284 * u).toFixed(1)}" text-anchor="middle" class="ev-sub">bis zu ${Math.round(sh.zhr * sh.act)} je Stunde unter dunklem Himmel · Radiant im ${compass(sh.az)}</text>`;
    }
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    if (html !== issSig) { issSig = html; gIss.innerHTML = html; }
  }
  return { update };
})();
