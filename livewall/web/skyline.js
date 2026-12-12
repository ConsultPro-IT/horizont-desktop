/* Skyline von Frankfurt (stilisiert) in drei Tiefenebenen, mit Spiegelung im Main. Wird nur neu gezeichnet, wenn sich das Licht merklich ändert.
   Die Farben kommen aus der Himmelspalette, damit Silhouetten, Dunst und Fensterlicht immer zum Himmel passen. */
"use strict";
const Skyline = (() => {
  const cv = document.getElementById("skyline"), ctx = cv.getContext("2d");
  const rng = s => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const css = (c, a = 1) => `rgba(${Math.round(clamp(c[0], 0, 1) * 255)},${Math.round(clamp(c[1], 0, 1) * 255)},${Math.round(clamp(c[2], 0, 1) * 255)},${a})`;

  /* Umrisse als (x,y)-Punkte: x von -1 (links) bis 1 (rechts), y von 0 (Fuß) bis 1 (Spitze) */
  const SHAPE = {
    messeturm: [[-1, 0], [-1, .78], [0, .975], [1, .78], [1, 0]],
    commerz:   [[-1, 0], [-1, .935], [1, .935], [1, 0]],
    maintower: [[-1, 0], [-1, .88], [-.25, .975], [.55, .975], [1, .88], [1, 0]],
    westend1:  [[-1, 0], [-1, .80], [.15, 1], [1, .90], [1, 0]],
    tower185:  [[-1, 0], [-1, .955], [-.15, .955], [-.15, 1], [1, 1], [1, 0]],
    taunus:    [[-1, 0], [-1, .90], [1, 1], [1, 0]],
    skyper:    [[-1, 0], [-1, .93], [0, 1], [1, .95], [1, 0]],
    opern:     [[-1, 0], [-1, .95], [-.3, 1], [1, .9], [1, 0]],
    japan:     [[-1, 0], [-1, .80], [0, 1], [1, .80], [1, 0]],
    trianon:   [[-1, 0], [-1, 1], [-.2, 1], [-.2, .94], [.2, .94], [.2, 1], [1, 1], [1, 0]],
    slab:      [[-1, 0], [-1, 1], [1, 1], [1, 0]],
    twinL:     [[-1, 0], [-1, 1], [1, .96], [1, 0]],
    twinR:     [[-1, 0], [-1, .93], [1, .97], [1, 0]],
    ezbL:      [[-1, 0], [-1, 1], [1, .9], [1, 0]],
    ezbR:      [[-1, 0], [-1, .93], [1, 1], [1, 0]],
  };
  const MARKS = [                                   // Name, Lage (0..1 der Breite des Stadtbilds), Höhe m, Breite m
    ["messeturm", .09, 257, 44], ["westend1", .20, 208, 46], ["tower185", .27, 200, 50], ["taunus", .34, 170, 38], ["skyper", .395, 153, 34],
    ["opern", .455, 170, 40], ["commerz", .545, 259, 56, 1], ["maintower", .625, 200, 46, 1], ["japan", .685, 115, 34],
    ["twinL", .735, 155, 32], ["twinR", .77, 155, 32], ["trianon", .835, 186, 56], ["ezbL", .905, 185, 30], ["ezbR", .94, 185, 30],
  ];
  let last = "";

  function poly(c, shape, cx, base, hw, hh) {
    c.beginPath(); shape.forEach(([x, y], i) => c[i ? "lineTo" : "moveTo"](cx + x * hw, base - y * hh)); c.closePath();
  }
  const hash = (a, b) => { let h = Math.imul(Math.round(a * 7.13) ^ 0x9E3779B1, 0x85EBCA6B) ^ Math.imul(Math.round(b * 5.31) ^ 0xC2B2AE35, 0x27D4EB2F); h ^= h >>> 15; h = Math.imul(h, 0x2C1B3C6D); h ^= h >>> 12; return (h >>> 0) / 4294967296; };   // Zufall ohne Zustand: die Fensterreihenfolge der übrigen Teile bleibt unberührt
  function windows(c, rand, x0, x1, base, top, light, size, gl) {
    const gx = size * 1.9, gy = size * 2.4;
    for (let y = top + gy; y < base - gy * .4; y += gy) {
      const rowP = light * (rand() < .38 ? 1.7 : .35);                    // ganze Etagen sind hell oder dunkel (Büros), nicht jedes Fenster einzeln
      for (let x = x0 + gx * .5; x < x1; x += gx) {
        if (rand() < rowP) { c.fillStyle = rand() < .1 ? "rgba(190,225,255,.75)" : "rgba(255,206,128," + (0.30 + rand() * 0.50) + ")"; c.fillRect(x, y, size, size * 1.1); }
        if (gl) { const w = gl.g * Math.exp(-(((x - gl.sx) / gl.sw) ** 2)); if (w > .04 && hash(x, y) < w * .7) { c.fillStyle = `rgba(255,${176 + (hash(y, x) * 55 | 0)},${84 + (hash(x, x + y) * 60 | 0)},${.40 + .55 * w})`; c.fillRect(x, y, size, size * 1.1);
          if (hash(y + 3.7, x) < w * .11) { c.fillStyle = "rgba(255,238,180,.96)"; c.fillRect(x - size * .25, y - size * .15, size * 1.5, size * 1.5); } } }      // Spiegelung der tiefen Sonne in den Scheiben, dazwischen einzelne grelle Lichtblitze
      }
    }
  }

  function draw(W, H, pal, night) {
    const lights = Math.max(night, 0.10 + 0.14 * pal.w.cover);              // Büros sind tagsüber bei trübem Wetter nie ganz dunkel
    const key = [W, H, Math.round(pal.sun.alt * 2), Math.round(pal.w.cover * 10), Math.round(lights * 20), Math.round(pal.glint * 12), pal.glint > 0.02 ? Math.round(pal.sunScr.x * 40) : 0].join();
    if (key === last) return; last = key;
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    const hy = Math.round(H * (1 - HY)), S = H * 0.335 / 259;          // S = Pixel je Meter
    const off = document.createElement("canvas"); off.width = W; off.height = hy; const c = off.getContext("2d");
    const amb = mixv(pal.hor, pal.zen, .35), haze = pal.hor.map(v => v * .55 + .01);
    const veryFar = mixv(pal.hor, pal.zen, .12), far = mixv(pal.hor, amb.map(v => v * .55), .5), mid = amb.map(v => v * .30 + .004), near = amb.map(v => v * .115 + .003);
    const x0 = W * .13, span = W - x0;                                      // Stadtbild beginnt rechts der Symbole; links nur niedrige Bauten
    const rand = rng(20261210);
    const GL = pal.glint > 0.02 ? { g: pal.glint, sx: pal.sunScr.x * W, sw: W * .26 } : null;           // Aufglühen bei tiefer Sonne (Sonnenauf- und -untergang)
    // Füllung mit Dunst am Fuß (Wasserdampf) und etwas Himmelsspiegelung an der Spitze: gibt den Silhouetten Volumen
    const fill = (col, top, bot, a = 1, glass = .0) => { const g = c.createLinearGradient(0, top, 0, bot);
      g.addColorStop(0, css(mixv(col, pal.hor, glass), a)); g.addColorStop(.55, css(col, a)); g.addColorStop(1, css(mixv(col, haze, .55), a)); c.fillStyle = g; };

    // Ebene 0 und 1: ferne, dunstige Bauten (niedrig, dicht)
    fill(veryFar, hy - 150 * S, hy, .55); for (let x = -10; x < W; x += 5 + rand() * 16) { const h = (24 + rand() * 90) * S * (x < x0 ? .6 : 1); c.fillRect(x, hy - h, 6 + rand() * 16, h + 2); }
    fill(far, hy - 150 * S, hy, .85); for (let x = -10; x < W; x += 6 + rand() * 20) { const h = (22 + rand() * 80) * S * (x < x0 ? .6 : 1); c.fillRect(x, hy - h, 8 + rand() * 20, h + 2); }
    // Ebene 2: mittlere Bauten, einige hoch
    fill(mid, hy - 180 * S, hy, 1, .10);
    for (let x = -10; x < W; x += 12 + rand() * 26) { const w = 12 + rand() * 26, h = (30 + rand() * (x < x0 ? 40 : 125)) * S; c.fillRect(x, hy - h, w, h + 2);
      if (h > 60 * S) { c.save(); c.beginPath(); c.rect(x, hy - h, w, h); c.clip(); windows(c, rand, x + 1, x + w, hy, hy - h, .22 * lights, Math.max(1.2, S * 2.0), GL); c.restore(); fill(mid, hy - 180 * S, hy, 1, .10); } }
    // Ebene 3: die bekannten Türme (schlanker, mit Spiegelung des Himmels an der Spitze)
    for (const [name, px, hm, wm, ant] of MARKS) {
      const cx = x0 + px * span, hw = wm * S * .42, hh = hm * S;
      fill(near, hy - hh, hy, 1, .20); poly(c, SHAPE[name], cx, hy, hw, hh); c.fill();
      if (ant) c.fillRect(cx + hw * .1, hy - hh * 1.07, Math.max(1, S * 1.2), hh * .08);
      if (name === "messeturm") c.fillRect(cx - S * .45, hy - hh * 1.03, Math.max(1, S * .9), hh * .06);
      c.save(); poly(c, SHAPE[name], cx, hy, hw, hh); c.clip(); windows(c, rand, cx - hw, cx + hw, hy, hy - hh, (.30 + rand() * .25) * lights, Math.max(1.3, S * 1.7), GL);
      const gw = GL ? GL.g * Math.exp(-(((cx - GL.sx) / (W * .34)) ** 2)) : 0, ra = .10 + .12 * (1 - lights) + .62 * gw, rim = c.createLinearGradient(cx - hw, 0, cx + hw, 0);
      if (GL && gw > .05 && GL.sx < cx - hw * .2) { rim.addColorStop(0, css(pal.glow.map(v => v + .1), ra)); rim.addColorStop(.2, "rgba(255,255,255,0)"); rim.addColorStop(1, "rgba(255,255,255,0)"); }     // Sonne links vom Turm: die linke Kante leuchtet
      else { rim.addColorStop(0, "rgba(255,255,255,0)"); rim.addColorStop(.8, "rgba(255,255,255,0)"); rim.addColorStop(1, css(pal.glow.map(v => v + .1), ra)); }
      c.fillStyle = rim; c.fillRect(cx - hw, hy - hh * 1.1, 2 * hw, hh * 1.2); c.restore();
    }
    // niedrige Randbebauung am Ufer, Mainkai
    fill(near, hy - 60 * S, hy, 1);
    for (let x = -10; x < W; x += 10 + rand() * 24) { const h = (10 + rand() * 26) * S; c.fillRect(x, hy - h, 12 + rand() * 30, h + 2); }
    c.fillRect(0, hy - 3 * S, W, 3 * S + 2);
    // Straßenlampen am Ufer
    if (lights > .15) { c.fillStyle = "rgba(255,200,120," + (0.35 + .5 * lights) + ")"; for (let x = 6; x < W; x += 26 * (H / 1080)) c.fillRect(x, hy - 2.2 * S, Math.max(1, S * .9), Math.max(1, S * .9)); }
    // rote Flugwarnfeuer auf den höchsten Türmen
    for (const [name, px, hm, , ant] of MARKS) if (hm > 180) {
      const cx = x0 + px * span, ty = hy - hm * S * (ant ? 1.07 : 1.0); c.fillStyle = "rgba(255,70,60," + (.35 + .6 * lights) + ")"; c.beginPath(); c.arc(cx + (ant ? S * .8 : 0), ty, Math.max(1.4, S * 1.1), 0, 7); c.fill();
    }

    // Ausgabe: Skyline + Spiegelung im Wasser (Scheibe für Scheibe, mit leichter Wellenverschiebung, nach unten ausblendend)
    ctx.clearRect(0, 0, W, H); ctx.drawImage(off, 0, 0);
    const R = Math.min(H - hy, Math.round(H * HY * .95));
    for (let r = 0; r < R; r += 2) {
      const f = r / R, a = .34 * Math.pow(1 - f, 1.5); if (a < .01) break;
      const dx = Math.sin(r * .31 + 1.3) * (1 + f * 5) * (H / 1080);
      ctx.globalAlpha = a; ctx.drawImage(off, 0, hy - 1 - r * .9, W, 2, dx, hy + r, W, 2);
    }
    ctx.globalAlpha = 1;
    off.width = off.height = 0;                                           // Zwischenbild sofort freigeben (statt auf die Speicherbereinigung zu warten)
  }
  return { draw };
})();
