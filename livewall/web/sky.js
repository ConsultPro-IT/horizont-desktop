/* Himmel, Wolken, Sterne, Mond, Regen/Schnee, Nordlicht und Wasser: ein einziger Fragment-Shader, in verkleinerter Auflösung gerechnet
   (der Himmel ist weich, das spart GPU) und vom Browser hochskaliert. Skyline und Texte liegen scharf darüber. */
"use strict";
const SKY_FS = `
precision highp float;
uniform vec2 uRes; uniform float uTime;
uniform vec3 uZen, uHor, uGlow, uLit, uDark;
uniform vec4 uSun, uMoon;               // x,y Bildlage; z Sichtbarkeit (Moon: z Phase, w Sichtbarkeit)
uniform float uHY, uCover, uRain, uSnow, uFog, uWind, uStars, uCity, uDay, uSlow;

float hash(vec2 p){ p = fract(p*vec2(123.34, 456.21)); p += dot(p, p+45.32); return fract(p.x*p.y); }
float vn(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f);
  return mix(mix(hash(i),hash(i+vec2(1.,0.)),f.x), mix(hash(i+vec2(0.,1.)),hash(i+vec2(1.,1.)),f.x), f.y); }
float fbm(vec2 p){ float v=0.0, a=0.5; for(int i=0;i<4;i++){ v+=a*vn(p); p=p*2.03+vec2(13.7,7.1); a*=0.5; } return v; }

vec3 stars(vec2 p, float asp){
  vec2 g = vec2(p.x*asp, p.y)*150.0; vec2 id = floor(g), f = fract(g)-0.5;
  float r = hash(id); vec2 o = (vec2(hash(id+3.1), hash(id+7.7))-0.5)*0.6;
  float tw = 0.6+0.4*sin(uTime*(0.8+r*2.5)+r*50.0);
  float s = step(0.972, r) * smoothstep(0.34, 0.0, length(f-o)) * tw * (0.35+0.65*hash(id+1.3));
  return mix(vec3(0.75,0.85,1.0), vec3(1.0,0.9,0.75), hash(id+5.5)) * s;
}

vec3 moonDisc(vec2 p, float asp, vec3 col){
  vec2 q = (p-uMoon.xy)*vec2(asp,1.0)/0.026; float r = length(q);
  float ph = uMoon.z, rr = sqrt(max(1.0-q.y*q.y, 0.0)), xt = rr*cos(6.2831853*ph);
  float side = ph < 0.5 ? q.x - xt : -xt - q.x;
  float lit = smoothstep(-0.06, 0.06, side);
  float tex = 0.86 + 0.14*vn(q*2.6);
  vec3 m = mix(vec3(0.07,0.085,0.12), vec3(0.93,0.94,0.90)*tex, lit);
  col += vec3(0.55,0.65,0.9) * exp(-r*0.9) * 0.10 * uMoon.w * (0.3+0.7*ph*2.0*(1.0-ph));
  return mix(col, m, smoothstep(1.0, 0.92, r) * uMoon.w);
}

vec3 clouds(vec3 col, vec2 p, float asp, float t){
  float h = max(p.y-uHY, 0.0);
  float per = 1.0/(h*1.7+0.26);
  vec2 cp = vec2((p.x-0.5)*asp*per*0.9 + uWind*t, per*1.2 + t*0.004);
  float n = fbm(cp*1.25);
  float th = 1.02 - uCover*0.95;
  float dens = smoothstep(th, th+0.30, n*1.07);
  vec2 off = vec2(clamp((uSun.x-p.x)*4.0,-1.0,1.0)*0.12, 0.09);
  float n2 = fbm(cp*1.25 + off);
  float lit = clamp(0.55 + (n-n2)*3.2, 0.0, 1.0);
  vec3 cc = mix(uDark, uLit, lit);
  cc += vec3(0.17,0.095,0.045)*uCity*(0.45+0.55*(1.0-lit))*smoothstep(0.38, 0.0, h);     // Stadtlicht von unten
  float fade = smoothstep(0.0, 0.10, h);
  return mix(col, cc, dens*fade*0.97);
}

vec3 skyAt(vec2 p, float asp, float t){
  float h = p.y-uHY, e = clamp(h/(1.0-uHY), 0.0, 1.0);
  vec3 col = mix(uHor, uZen, pow(e, 0.5));
  vec2 ds = (p-uSun.xy)*vec2(asp,1.0); float d = length(ds);
  col += uGlow*(0.55*exp(-d*3.2) + 0.55*exp(-d*11.0));
  col += uHor*0.22*exp(-h*10.0);
  // Sterne (nur bei dunklem, klarem Himmel)
  col += stars(p, asp) * uStars * smoothstep(0.0, 0.08, h) * (1.0-uCover);
  col = moonDisc(p, asp, col);
  // Sonne
  col = mix(col, vec3(1.0,0.96,0.86)*1.7, smoothstep(0.026, 0.017, d)*uSun.z);
  col += vec3(1.0,0.82,0.55)*exp(-d*32.0)*uSun.z*0.55;
  col += vec3(0.105,0.058,0.026) * uCity * exp(-h*6.5);                 // Lichtglocke der Stadt am Nachthimmel
  col = clouds(col, p, asp, uSlow);                                     // Wolken: langsame Zeit, wandert nur bei den (seltenen) Neuberechnungen ein Stück
  col = mix(col, uHor*0.92 + 0.04, uFog * (1.0 - smoothstep(0.0, 0.55, e)) * 0.9);
  return col;
}

float rainL(vec2 uv, float asp, float t, float sc, float spd, float slant, float dens){
  vec2 q = vec2(uv.x*asp + uv.y*slant, uv.y);
  q = vec2(q.x*sc, q.y*sc*0.07 + t*spd);
  vec2 id = floor(q), f = fract(q);
  float r = hash(id), pres = step(hash(id+9.1), dens);
  float x = abs(f.x - (0.15+0.7*r)), len = 0.3+0.5*hash(id+4.3);
  return smoothstep(0.05, 0.0, x) * smoothstep(0.0, 0.06, f.y) * smoothstep(len, len-0.35, f.y) * pres;
}
float snowL(vec2 uv, float asp, float t, float sc, float spd){
  vec2 q = vec2(uv.x*asp, uv.y)*sc; q.y += t*spd; q.x += sin(q.y*0.8 + t*0.5 + sc)*0.45;
  vec2 id = floor(q), f = fract(q)-0.5; float r = hash(id);
  vec2 o = (vec2(hash(id+1.7), hash(id+8.2))-0.5)*0.5;
  return smoothstep(0.13*(0.4+r), 0.0, length(f-o)) * step(0.5, r);
}

void main(){
  vec2 uv = gl_FragCoord.xy/uRes; float asp = uRes.x/uRes.y, t = uTime; vec3 col;
  if (uv.y >= uHY) col = skyAt(uv, asp, t);
  else {
    float dy = uHY-uv.y;
    vec2 p = vec2(uv.x, uHY + dy*1.15);
    p.x += (sin(dy*220.0 - t*1.1 + uv.x*17.0)*0.0016 + sin(dy*95.0 + t*0.7 - uv.x*9.0)*0.0013) * (0.3+dy*9.0);
    vec3 s = skyAt(p, asp, t);
    float depth = smoothstep(0.0, uHY, dy);
    vec3 deep = uZen*0.16 + uHor*0.05 + vec3(0.0, 0.004, 0.010);
    col = mix(s*0.62, deep, 0.30 + 0.55*depth);
    float gl = pow(max(0.0, 1.0 - abs(uv.x-uSun.x)*asp*3.0), 3.0) * uSun.z;
    col += vec3(1.0,0.86,0.62) * gl * step(0.78, vn(vec2(uv.x*asp*240.0, dy*420.0 - t*1.6))) * 0.55;
    col += vec3(0.8,0.88,1.0) * pow(max(0.0, 1.0 - abs(uv.x-uMoon.x)*asp*4.0), 3.0) * uMoon.w * step(0.8, vn(vec2(uv.x*asp*240.0, dy*420.0 - t*1.2))) * 0.35;
  }
  // Niederschlag
  if (uRain > 0.01) {
    float sl = 0.22 + uWind*8.0;
    float r = rainL(uv, asp, t, 120.0, 5.0, sl, uRain*0.9) * 0.45 + rainL(uv, asp, t, 70.0, 3.4, sl, uRain*0.8) * 0.30 + rainL(uv, asp, t, 38.0, 2.2, sl, uRain*0.7) * 0.22;
    col += mix(vec3(0.55,0.66,0.85), vec3(0.8,0.88,1.0), uDay) * r * (0.5+0.5*uDay);
  }
  if (uSnow > 0.01) {
    float s = snowL(uv, asp, t, 46.0, 0.55) + 0.7*snowL(uv, asp, t, 26.0, 0.36) + 0.5*snowL(uv, asp, t, 14.0, 0.22);
    col += vec3(0.9,0.95,1.0) * s * uSnow * 0.75;
  }
  col *= 1.0 - 0.22*pow(length((uv-0.5)*vec2(1.0,1.15)), 2.0);            // leichte Vignette
  col += (hash(gl_FragCoord.xy + fract(t)) - 0.5) * (1.6/255.0);          // Rauschen gegen Farbstufen
  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}`;

const Sky = (() => {
  const cv = document.getElementById("sky");
  const gl = cv.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power", preserveDrawingBuffer: false });
  if (!gl) return { ok: false, resize() {}, set() {}, frame() {} };
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; };
  const pr = gl.createProgram();
  gl.attachShader(pr, sh(gl.VERTEX_SHADER, "attribute vec2 a; void main(){ gl_Position = vec4(a,0.0,1.0); }"));
  gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, SKY_FS)); gl.linkProgram(pr); gl.useProgram(pr);
  const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(pr, "a"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const U = {}; const un = n => (U[n] = U[n] || gl.getUniformLocation(pr, n));
  let scale = 0.4;
  try { const x = gl.getExtension("WEBGL_debug_renderer_info"); console.log("[lw] WebGL: " + (x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER))); } catch (e) {}
  const S = { zen: [0, 0, 0], hor: [0, 0, 0], glow: [0, 0, 0], lit: [0, 0, 0], dark: [0, 0, 0], sun: [0, 0, 0, 0], moon: [0, 0, 0, 0],
              cover: 0, rain: 0, snow: 0, fog: 0, wind: 0, stars: 0, city: 0, day: 1 };
  function resize(w, h, q) {
    scale = q || scale; cv.width = Math.max(2, Math.round(w * scale)); cv.height = Math.max(2, Math.round(h * scale)); gl.viewport(0, 0, cv.width, cv.height);
  }
  function set(o) { Object.assign(S, o); }
  /* Standbild: Regen, Schnee, Sterne und Wasser sind auf einen festen Zeitpunkt eingefroren (nichts bewegt sich, nichts flackert beim Neuzeichnen);
     nur die Wolken bekommen die langsame Zeit slow und rücken dadurch bei jeder Neuberechnung ein kleines Stück weiter. */
  function frame(slow) {
    gl.uniform2f(un("uRes"), cv.width, cv.height); gl.uniform1f(un("uTime"), 41.7); gl.uniform1f(un("uSlow"), slow);
    gl.uniform3fv(un("uZen"), S.zen); gl.uniform3fv(un("uHor"), S.hor); gl.uniform3fv(un("uGlow"), S.glow);
    gl.uniform3fv(un("uLit"), S.lit); gl.uniform3fv(un("uDark"), S.dark);
    gl.uniform4fv(un("uSun"), S.sun); gl.uniform4fv(un("uMoon"), S.moon);
    gl.uniform1f(un("uHY"), HY); gl.uniform1f(un("uCover"), S.cover); gl.uniform1f(un("uRain"), S.rain); gl.uniform1f(un("uSnow"), S.snow);
    gl.uniform1f(un("uFog"), S.fog); gl.uniform1f(un("uWind"), S.wind); gl.uniform1f(un("uStars"), S.stars);
    gl.uniform1f(un("uCity"), S.city); gl.uniform1f(un("uDay"), S.day);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function finish() { gl.finish(); }
  return { ok: true, resize, set, frame, finish, size: () => cv.width + "x" + cv.height };
})();
