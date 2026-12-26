/* OriginKit Backdrops ("Wire Terrain 4" + "ASCII Rain" + "Lattice Flight" + "Particle Drift")
 * Pure offline vanilla Canvas2D / WebGL ports for Professeur IA.
 * Sources:
 *   - https://www.originkit.dev/components/wire-terrain
 *   - https://www.originkit.dev/components/ascii-rain
 *   - https://www.originkit.dev/components/lattice-flight
 *   - https://www.originkit.dev/components/particle-drift
 */
(function initOriginKitBackdrops() {
  "use strict";

  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  // Preserve user selection; only initialize once if unset
  if (!localStorage.getItem("studyBgMigrated")) {
    localStorage.setItem("studyBgMigrated", "wire-terrain-v1");
    localStorage.setItem("studyBgEffect", reducedMotion ? "off" : "wire-terrain");
  }
  const VALID_MODES = new Set(["wire-terrain", "ascii-rain", "lattice", "particles", "clouds", "paper-grain", "hills", "sunset", "off"]);
  // Reading themes: each has its matching calm background, and its own saved choice, so the
  // background chosen for the other themes is never changed.
  const CALM_MODES = new Set(["clouds", "paper-grain", "hills", "sunset"]);
  const READING_MATCH = { sky: "clouds", cream: "paper-grain", sage: "hills", dusk: "sunset" };
  let readingTheme = "";
  let currentMode = VALID_MODES.has(localStorage.getItem("studyBgEffect"))
    ? localStorage.getItem("studyBgEffect")
    : (reducedMotion ? "off" : "wire-terrain");
  let savedMode = currentMode;
  let currentTheme = document.documentElement.dataset.theme || "originkit";

  function parseColor(input, fb) {
    if (!input) return fb;
    const str = String(input).trim();
    const fn = str.match(/rgba?\(([^)]+)\)/i);
    if (fn) {
      const p = fn[1].split(",").map(v => parseFloat(v.trim()));
      if (p.length >= 3) return [(p[0] || 0) / 255, (p[1] || 0) / 255, (p[2] || 0) / 255];
    }
    if (str.charAt(0) === "#") {
      let hex = str.slice(1);
      if (hex.length === 3 || hex.length === 4) {
        hex = hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2];
      }
      if (hex.length >= 6) {
        const r = parseInt(hex.slice(0, 2), 16);
        const g = parseInt(hex.slice(2, 4), 16);
        const b = parseInt(hex.slice(4, 6), 16);
        if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) {
          return [r / 255, g / 255, b / 255];
        }
      }
    }
    return fb;
  }

  function compileShader(gl, type, src) {
    const sh = gl.createShader(type);
    if (!sh) return null;
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      gl.deleteShader(sh);
      return null;
    }
    return sh;
  }

  function linkProgram(gl, vsSrc, fsSrc) {
    const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return null;
    const prog = gl.createProgram();
    if (!prog) return null;
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
    return prog;
  }

  const pointer = { x: -10000, y: -10000, nx: 0, ny: 0 };
  window.addEventListener("pointermove", e => {
    pointer.x = e.clientX;
    pointer.y = e.clientY;
    const w = window.innerWidth || 1200;
    const h = window.innerHeight || 800;
    pointer.nx = (e.clientX / w - 0.5) * 2;
    pointer.ny = (e.clientY / h - 0.5) * 2;
  }, { passive: true });
  document.addEventListener("pointerleave", () => {
    pointer.x = -10000;
    pointer.y = -10000;
  });

  /* ═════════════════════════ 1. LATTICE FLIGHT (OriginKit 3D Raymarched WebGL) ═════════════════════════ */
  function createLatticeFlightRenderer(canvas) {
    if (!canvas) return { start() {}, stop() {}, canvas: null };
    let gl = null;
    try {
      gl = canvas.getContext("webgl", { alpha: true, antialias: false, premultipliedAlpha: true, depth: false });
    } catch { gl = null; }
    if (!gl) return { start() {}, stop() {}, canvas };

    const VERT = `
precision highp float;
attribute vec2 aPos;
void main() { gl_Position = vec4(aPos, 0.0, 1.0); }
`;
    const FRAG = `
precision highp float;
#define MAX_STEPS 56
#define ESCAPE_STEPS 12
uniform vec2  uBuf;
uniform vec2  uRes;
uniform vec2  uAngles;
uniform float uFlow;
uniform float uScale;
uniform float uThick;
uniform float uDist;
uniform float uFog;
uniform vec3  uBase;

mat2 rot2D(float a) {
  return mat2(cos(a), -sin(a), sin(a), cos(a));
}
float sdBoxFrame(vec3 p, vec3 b, float e) {
  p = abs(p) - b;
  vec3 q = abs(p + e) - e;
  return min(min(
    length(max(vec3(p.x, q.y, q.z), 0.0)) + min(max(p.x, max(q.y, q.z)), 0.0),
    length(max(vec3(q.x, p.y, q.z), 0.0)) + min(max(q.x, max(p.y, q.z)), 0.0)),
    length(max(vec3(q.x, q.y, p.z), 0.0)) + min(max(q.x, max(q.y, p.z)), 0.0));
}
float map(vec3 p) {
  vec3 c = p * uScale;
  c.z += uFlow;
  vec3 q = fract(c) - 0.5;
  return sdBoxFrame(q, vec3(0.500), uThick) / uScale;
}
void main() {
  vec2 coord = vec2(gl_FragCoord.x / uBuf.x, 1.0 - gl_FragCoord.y / uBuf.y);
  vec2 uv = (coord * 2.0 - 1.0) * vec2(uRes.x / uRes.y, 1.0);
  vec3 ro = vec3(0.0, 0.0, -uDist);
  vec3 rd = normalize(vec3(uv, 1.0));
  ro.yz *= rot2D(-uAngles.y);
  rd.yz *= rot2D(-uAngles.y);
  ro.xz *= rot2D(-uAngles.x);
  rd.xz *= rot2D(-uAngles.x);

  float t = 0.0;
  for (int i = 0; i < ESCAPE_STEPS; i++) {
    float d = map(ro + rd * t);
    if (d > 0.0) break;
    t += -d + 0.0020;
  }
  for (int i = 0; i < MAX_STEPS; i++) {
    vec3 p = ro + rd * t;
    float d = map(p);
    t += d;
    if (d < 0.0014 || t > 90.0) break;
  }
  float a = clamp(t * uFog, 0.0, 1.0);
  gl_FragColor = vec4(uBase * a, a);
}
`;
    const prog = linkProgram(gl, VERT, FRAG);
    if (!prog) return { start() {}, stop() {}, canvas };
    gl.useProgram(prog);

    const aPos = gl.getAttribLocation(prog, "aPos");
    const U = n => gl.getUniformLocation(prog, n);
    const u = {
      buf: U("uBuf"), res: U("uRes"), angles: U("uAngles"),
      flow: U("uFlow"), scale: U("uScale"), thick: U("uThick"),
      dist: U("uDist"), fog: U("uFog"), base: U("uBase"),
    };
    const tri = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, tri);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);
    gl.disable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);

    const THEME_COLORS = {
      originkit: { base: "#38e8ff", speed: 19, density: 280, thickness: 4.2, fog: 92, dist: 3.1 },
      emerald:   { base: "#5eead4", speed: 17, density: 265, thickness: 4.0, fog: 88, dist: 3.2 },
      midnight:  { base: "#60a5fa", speed: 18, density: 270, thickness: 4.0, fog: 90, dist: 3.1 },
      night:     { base: "#38bdf8", speed: 14, density: 250, thickness: 3.6, fog: 72, dist: 3.4 },
    };

    let flow = 0;
    let raf = 0;
    let last = performance.now();
    let smoothYaw = (-43 * Math.PI) / 180;
    let smoothPitch = (65 * Math.PI) / 180;

    const render = now => {
      raf = 0;
      if (canvas.hidden || document.hidden) return;
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;

      const dpr = Math.min(Math.max(window.devicePixelRatio || 1, 1), 1.05);
      const cssW = window.innerWidth || 1200;
      const cssH = window.innerHeight || 800;
      const wpx = Math.max(1, Math.round(cssW * dpr));
      const hpx = Math.max(1, Math.round(cssH * dpr));
      if (canvas.width !== wpx || canvas.height !== hpx) {
        canvas.width = wpx;
        canvas.height = hpx;
      }
      gl.viewport(0, 0, wpx, hpx);

      const cfg = THEME_COLORS[currentTheme] || THEME_COLORS.originkit;
      const scale = cfg.density / 100;
      flow += dt * 0.3 * (cfg.speed / 50) * scale;
      flow -= Math.floor(flow);

      // Gentle cursor parallax around OriginKit's default (-43 deg yaw, 65 deg pitch)
      const targetYaw = ((-43 + pointer.nx * 10) * Math.PI) / 180;
      const targetPitch = ((65 + pointer.ny * 7) * Math.PI) / 180;
      smoothYaw += (targetYaw - smoothYaw) * Math.min(1, dt * 3.2);
      smoothPitch += (targetPitch - smoothPitch) * Math.min(1, dt * 3.2);

      const col = parseColor(cfg.base, [0.22, 0.91, 1.0]);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(u.buf, wpx, hpx);
      gl.uniform2f(u.res, cssW, cssH);
      gl.uniform2f(u.angles, smoothYaw, smoothPitch);
      gl.uniform1f(u.flow, flow);
      gl.uniform1f(u.scale, scale);
      gl.uniform1f(u.thick, (cfg.thickness / 100) * 0.5);
      gl.uniform1f(u.dist, cfg.dist);
      gl.uniform1f(u.fog, 0.09 * (cfg.fog / 100));
      gl.uniform3f(u.base, col[0], col[1], col[2]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      raf = requestAnimationFrame(render);
    };

    return {
      canvas,
      start() {
        if (raf) return;
        last = performance.now();
        raf = requestAnimationFrame(render);
      },
      stop() {
        if (!raf) return;
        cancelAnimationFrame(raf);
        raf = 0;
      },
    };
  }

  /* ═════════════════════════ 2. PARTICLE DRIFT (OriginKit WebGL Constellation) ═════════════════════════ */
  function createParticleDriftRenderer(canvas) {
    if (!canvas) return { start() {}, stop() {}, canvas: null };
    let gl = null;
    try {
      gl = canvas.getContext("webgl", { alpha: true, antialias: false, depth: false, premultipliedAlpha: true });
    } catch { gl = null; }
    if (!gl) return { start() {}, stop() {}, canvas };

    const MAX_DPR = 2;
    const MAX_LINES = 6000;
    const EDGE = 20;

    const LINE_VERT = `
precision highp float;
attribute vec2 a_p0, a_p1, a_corner;
attribute vec3 a_shade;
uniform vec2 uSize;
varying float v_alpha, v_mix, v_off, v_half;
void main(){
  vec2 d = a_p1 - a_p0;
  float len = max(length(d), 1e-5);
  vec2 nrm = vec2(-d.y, d.x) / len;
  float half_ = max(a_shade.z * 0.5, 0.35);
  float ext = half_ + 0.75;
  vec2 p = mix(a_p0, a_p1, a_corner.x) + nrm * a_corner.y * ext;
  v_alpha = a_shade.x; v_mix = a_shade.y; v_off = a_corner.y * ext; v_half = half_;
  gl_Position = vec4(p.x / uSize.x * 2.0 - 1.0, 1.0 - p.y / uSize.y * 2.0, 0.0, 1.0);
}
`;
    const LINE_FRAG = `
precision mediump float;
uniform vec3 uBase, uAccent;
varying float v_alpha, v_mix, v_off, v_half;
void main(){
  float cov = clamp((v_half - abs(v_off)) / 0.75 + 0.5, 0.0, 1.0);
  float a = v_alpha * cov;
  vec3 col = mix(uBase, uAccent, v_mix);
  gl_FragColor = vec4(col * a, a);
}
`;
    const DOT_VERT = `
precision highp float;
attribute vec2 a_pos;
attribute float a_lit;
uniform vec2 uSize;
uniform float uDpr, uDot;
varying float v_lit;
void main(){
  gl_PointSize = max(1.0, uDot * uDpr);
  v_lit = a_lit;
  gl_Position = vec4(a_pos.x / uSize.x * 2.0 - 1.0, 1.0 - a_pos.y / uSize.y * 2.0, 0.0, 1.0);
}
`;
    const DOT_FRAG = `
precision mediump float;
uniform vec3 uBase, uAccent;
uniform float uRestAlpha;
varying float v_lit;
void main(){
  float d = length(gl_PointCoord - 0.5) * 2.0;
  float disc = 1.0 - smoothstep(0.72, 1.0, d);
  vec3 col = mix(uBase, uAccent, v_lit);
  float a = disc * mix(uRestAlpha, 1.0, v_lit);
  if (a <= 0.004) discard;
  gl_FragColor = vec4(col * a, a);
}
`;

    const lineProg = linkProgram(gl, LINE_VERT, LINE_FRAG);
    const dotProg = linkProgram(gl, DOT_VERT, DOT_FRAG);
    if (!lineProg || !dotProg) return { start() {}, stop() {}, canvas };

    const locs = new Map();
    const u = (prog, name) => {
      const key = (prog === lineProg ? "L:" : "D:") + name;
      if (!locs.has(key)) locs.set(key, gl.getUniformLocation(prog, name));
      return locs.get(key);
    };

    const CORNERS = [[0, -1], [1, -1], [1, 1], [0, -1], [1, 1], [0, 1]];
    const lP0 = new Float32Array(MAX_LINES * 12);
    const lP1 = new Float32Array(MAX_LINES * 12);
    const lCorner = new Float32Array(MAX_LINES * 12);
    const lShade = new Float32Array(MAX_LINES * 18);
    for (let e = 0; e < MAX_LINES; e++) {
      for (let c = 0; c < 6; c++) {
        const k = (e * 6 + c) * 2;
        lCorner[k] = CORNERS[c][0];
        lCorner[k + 1] = CORNERS[c][1];
      }
    }
    const bP0 = gl.createBuffer(), bP1 = gl.createBuffer(), bCorner = gl.createBuffer(), bShade = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, bP0); gl.bufferData(gl.ARRAY_BUFFER, lP0.byteLength, gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bP1); gl.bufferData(gl.ARRAY_BUFFER, lP1.byteLength, gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bCorner); gl.bufferData(gl.ARRAY_BUFFER, lCorner, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, bShade); gl.bufferData(gl.ARRAY_BUFFER, lShade.byteLength, gl.DYNAMIC_DRAW);

    const rng = seed => {
      let a = seed >>> 0;
      return () => {
        a += 0x6d2b79f5;
        let t = a;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
      };
    };
    const R = rng(20260824);
    let nCount = 0, nx = new Float32Array(0), ny = new Float32Array(0), nSpd = new Float32Array(0);
    let gPos = new Float32Array(0), gLit = new Float32Array(0);
    const bGPos = gl.createBuffer(), bGLit = gl.createBuffer();

    const buildNodes = (n, w, h) => {
      nCount = n;
      nx = new Float32Array(n); ny = new Float32Array(n); nSpd = new Float32Array(n);
      gPos = new Float32Array(n * 2); gLit = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        nx[i] = R() * w; ny[i] = R() * h; nSpd[i] = (R() * 0.4 + 0.1) * 60;
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, bGPos); gl.bufferData(gl.ARRAY_BUFFER, gPos.byteLength, gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, bGLit); gl.bufferData(gl.ARRAY_BUFFER, gLit.byteLength, gl.DYNAMIC_DRAW);
    };

    const PRESETS = {
      originkit: { base: "#a5b4fc", accent: "#2dd4bf", density: 160, dotSize: 5.0, speed: 28, direction: 16, hover: 150, linkDistance: 160, linkThickness: 1.1, restAlpha: 0.55 },
      emerald:   { base: "#5eead4", accent: "#c8f77e", density: 125, dotSize: 4.4, speed: 24, direction: 0, hover: 130, linkDistance: 145, linkThickness: 1.0, restAlpha: 0.42 },
      midnight:  { base: "#93c5fd", accent: "#38bdf8", density: 130, dotSize: 4.5, speed: 24, direction: 10, hover: 135, linkDistance: 150, linkThickness: 1.0, restAlpha: 0.44 },
      night:     { base: "#64748b", accent: "#38bdf8", density: 85, dotSize: 3.6, speed: 18, direction: 0, hover: 95, linkDistance: 120, linkThickness: 0.9, restAlpha: 0.28 },
    };

    let raf = 0, last = performance.now(), builtN = -1, builtW = 0, builtH = 0;
    const render = now => {
      raf = 0;
      if (canvas.hidden || document.hidden) return;
      const preset = PRESETS[currentTheme] || PRESETS.originkit;
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const sp = preset.speed / 50;
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      const cw = window.innerWidth || 1200;
      const ch = window.innerHeight || 800;
      const bw = Math.max(1, Math.round(cw * dpr));
      const bh = Math.max(1, Math.round(ch * dpr));
      if (canvas.width !== bw || canvas.height !== bh) { canvas.width = bw; canvas.height = bh; }
      gl.viewport(0, 0, bw, bh);

      if (preset.density !== builtN) { buildNodes(preset.density, cw, ch); builtN = preset.density; }
      if (cw !== builtW || ch !== builtH) {
        const sx = cw / Math.max(builtW || cw, 1), sy = ch / Math.max(builtH || ch, 1);
        for (let i = 0; i < nCount; i++) { nx[i] *= sx; ny[i] *= sy; }
        builtW = cw; builtH = ch;
      }

      const hv = preset.hover / 100, reach = hv > 0 ? 195 : 0;
      const LINKD = preset.linkDistance, LINKW = preset.linkThickness;
      const th = (preset.direction * Math.PI) / 180;
      const dirX = Math.sin(th), dirY = Math.cos(th);

      let lines = 0;
      const pushLine = (x0, y0, x1, y1, a0, a1, mix, wpx) => {
        if (lines >= MAX_LINES) return;
        for (let c = 0; c < 6; c++) {
          const k = (lines * 6 + c) * 2, s3 = (lines * 6 + c) * 3;
          lP0[k] = x0; lP0[k + 1] = y0; lP1[k] = x1; lP1[k + 1] = y1;
          lShade[s3] = CORNERS[c][0] === 0 ? a0 : a1; lShade[s3 + 1] = mix; lShade[s3 + 2] = wpx;
        }
        lines++;
      };

      for (let i = 0; i < nCount; i++) {
        nx[i] += nSpd[i] * dirX * dt * sp;
        ny[i] += nSpd[i] * dirY * dt * sp;
        if (nx[i] < -EDGE) { nx[i] = cw + EDGE; ny[i] = R() * ch; }
        else if (nx[i] > cw + EDGE) { nx[i] = -EDGE; ny[i] = R() * ch; }
        if (ny[i] < -EDGE) { ny[i] = ch + EDGE; nx[i] = R() * cw; }
        else if (ny[i] > ch + EDGE) { ny[i] = -EDGE; nx[i] = R() * cw; }
        const dx = pointer.x - nx[i], dy = pointer.y - ny[i], d = Math.sqrt(dx * dx + dy * dy);
        const lit = reach > 0 && d < reach ? 1 : 0;
        if (lit === 1) pushLine(nx[i], ny[i], pointer.x, pointer.y, 0.55 * (1 - d / reach) * hv, 0.55 * (1 - d / reach) * hv, 1, LINKW);
        gPos[i * 2] = nx[i]; gPos[i * 2 + 1] = ny[i]; gLit[i] = lit;
      }

      if (LINKD > 0) {
        const l2 = LINKD * LINKD;
        for (let i = 0; i < nCount && lines < MAX_LINES; i++) {
          for (let j = i + 1; j < nCount && lines < MAX_LINES; j++) {
            const dx = nx[i] - nx[j], dy = ny[i] - ny[j], dd = dx * dx + dy * dy;
            if (dd >= l2) continue;
            const a = 0.22 * (1 - Math.sqrt(dd) / LINKD);
            pushLine(nx[i], ny[i], nx[j], ny[j], a, a, 0, LINKW);
          }
        }
      }

      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.disable(gl.DEPTH_TEST);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

      const cb = parseColor(preset.base, [0.647, 0.706, 0.988]);
      const ca = parseColor(preset.accent, [0.176, 0.831, 0.749]);

      if (lines > 0) {
        gl.useProgram(lineProg);
        const verts = lines * 6;
        gl.bindBuffer(gl.ARRAY_BUFFER, bP0); gl.bufferSubData(gl.ARRAY_BUFFER, 0, lP0.subarray(0, verts * 2));
        const aP0 = gl.getAttribLocation(lineProg, "a_p0"); gl.enableVertexAttribArray(aP0); gl.vertexAttribPointer(aP0, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, bP1); gl.bufferSubData(gl.ARRAY_BUFFER, 0, lP1.subarray(0, verts * 2));
        const aP1 = gl.getAttribLocation(lineProg, "a_p1"); gl.enableVertexAttribArray(aP1); gl.vertexAttribPointer(aP1, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, bCorner);
        const aCorner = gl.getAttribLocation(lineProg, "a_corner"); gl.enableVertexAttribArray(aCorner); gl.vertexAttribPointer(aCorner, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, bShade); gl.bufferSubData(gl.ARRAY_BUFFER, 0, lShade.subarray(0, verts * 3));
        const aShade = gl.getAttribLocation(lineProg, "a_shade"); gl.enableVertexAttribArray(aShade); gl.vertexAttribPointer(aShade, 3, gl.FLOAT, false, 0, 0);
        gl.uniform2f(u(lineProg, "uSize"), cw, ch);
        gl.uniform3f(u(lineProg, "uBase"), cb[0], cb[1], cb[2]);
        gl.uniform3f(u(lineProg, "uAccent"), ca[0], ca[1], ca[2]);
        gl.drawArrays(gl.TRIANGLES, 0, verts);
        gl.disableVertexAttribArray(aP0); gl.disableVertexAttribArray(aP1);
        gl.disableVertexAttribArray(aCorner); gl.disableVertexAttribArray(aShade);
      }

      if (nCount > 0) {
        gl.useProgram(dotProg);
        gl.bindBuffer(gl.ARRAY_BUFFER, bGPos); gl.bufferSubData(gl.ARRAY_BUFFER, 0, gPos);
        const aPos = gl.getAttribLocation(dotProg, "a_pos"); gl.enableVertexAttribArray(aPos); gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, bGLit); gl.bufferSubData(gl.ARRAY_BUFFER, 0, gLit);
        const aLit = gl.getAttribLocation(dotProg, "a_lit"); gl.enableVertexAttribArray(aLit); gl.vertexAttribPointer(aLit, 1, gl.FLOAT, false, 0, 0);
        gl.uniform2f(u(dotProg, "uSize"), cw, ch);
        gl.uniform1f(u(dotProg, "uDpr"), dpr);
        gl.uniform1f(u(dotProg, "uDot"), preset.dotSize);
        gl.uniform1f(u(dotProg, "uRestAlpha"), preset.restAlpha);
        gl.uniform3f(u(dotProg, "uBase"), cb[0], cb[1], cb[2]);
        gl.uniform3f(u(dotProg, "uAccent"), ca[0], ca[1], ca[2]);
        gl.drawArrays(gl.POINTS, 0, nCount);
        gl.disableVertexAttribArray(aPos); gl.disableVertexAttribArray(aLit);
      }

      raf = requestAnimationFrame(render);
    };

    return {
      canvas,
      start() {
        if (raf) return;
        last = performance.now();
        raf = requestAnimationFrame(render);
      },
      stop() {
        if (!raf) return;
        cancelAnimationFrame(raf);
        raf = 0;
      },
    };
  }

  /* ═════════════════════════ 3. ASCII RAIN (OriginKit Digital Glyph Cascade) ═════════════════════════ */
  function createAsciiRainRenderer(canvas) {
    if (!canvas) return { start() {}, stop() {}, canvas: null };
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return { start() {}, stop() {}, canvas };

    const GLYPHS = "01{}[]<>/\\|=+*~^:;.·#$%@&!?λ∑ΔπΩαβ0123456789ABCDEF";
    const PRESETS = {
      originkit: { head: "#e0f2fe", mid: "#38bdf8", tail: "#6366f1", glow: "rgba(56,189,248,0.65)", fade: "rgba(6,11,24,0.16)", maxAlpha: 0.62 },
      emerald:   { head: "#ecfdf5", mid: "#34d399", tail: "#0d9488", glow: "rgba(52,211,153,0.62)", fade: "rgba(4,16,14,0.17)", maxAlpha: 0.60 },
      night:     { head: "#dcfce7", mid: "#4ade80", tail: "#15803d", glow: "rgba(74,222,128,0.65)", fade: "rgba(4,8,12,0.18)", maxAlpha: 0.58 },
      midnight:  { head: "#f0f9ff", mid: "#7dd3fc", tail: "#3b82f6", glow: "rgba(125,211,252,0.62)", fade: "rgba(7,12,28,0.17)", maxAlpha: 0.58 },
    };

    const CELL = 16;
    let dpr = 1, cw = 1, ch = 1, cols = 0, rows = 0;
    let drops = [];
    let raf = 0;
    let last = 0;

    function initColumns() {
      cols = Math.max(12, Math.ceil(cw / CELL));
      rows = Math.max(12, Math.ceil(ch / CELL));
      drops = Array.from({ length: cols }, (_, i) => ({
        y: Math.random() * rows - rows * 0.4,
        speed: 4.5 + Math.random() * 8.5,
        len: 8 + Math.floor(Math.random() * 14),
        seed: (i * 17 + Math.floor(Math.random() * GLYPHS.length)) % GLYPHS.length,
        phase: Math.random() * 10,
      }));
    }

    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      cw = Math.max(1, Math.round(window.innerWidth));
      ch = Math.max(1, Math.round(window.innerHeight));
      canvas.width = Math.round(cw * dpr);
      canvas.height = Math.round(ch * dpr);
      canvas.style.width = cw + "px";
      canvas.style.height = ch + "px";
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cw, ch);
      initColumns();
    }
    window.addEventListener("resize", resize);
    resize();

    const render = now => {
      raf = 0;
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;

      const preset = PRESETS[currentTheme] || PRESETS.originkit;
      ctx.clearRect(0, 0, cw, ch);
      ctx.font = "600 13px 'Cascadia Code', 'Fira Code', 'JetBrains Mono', Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      const t = now * 0.001;
      for (let c = 0; c < drops.length; c++) {
        const drop = drops[c];
        drop.y += drop.speed * dt;
        if (drop.y - drop.len > rows + 2) {
          drop.y = -Math.random() * 12;
          drop.speed = 4.5 + Math.random() * 8.5;
          drop.len = 8 + Math.floor(Math.random() * 14);
        }

        const x = c * CELL + CELL * 0.5;
        const headRow = Math.floor(drop.y);
        for (let k = 0; k < drop.len; k++) {
          const r = headRow - k;
          if (r < -1 || r > rows + 1) continue;
          const y = r * CELL + CELL * 0.5;
          const ratio = 1 - k / drop.len;
          const dx = x - pointer.x;
          const dy = y - pointer.y;
          const dist = Math.hypot(dx, dy);
          const near = dist < 150 ? (1 - dist / 150) : 0;

          const glyphIdx = Math.abs(Math.floor(drop.seed + r * 3 + Math.floor(t * (k === 0 ? 9 : 2.2) + drop.phase))) % GLYPHS.length;
          const chChar = GLYPHS[glyphIdx];

          if (k === 0) {
            ctx.fillStyle = preset.head;
            ctx.globalAlpha = Math.min(0.95, preset.maxAlpha + 0.28 + near * 0.3);
          } else if (k < 4 || near > 0.35) {
            ctx.fillStyle = preset.mid;
            ctx.globalAlpha = Math.min(0.88, ratio * preset.maxAlpha + near * 0.35);
          } else {
            ctx.fillStyle = preset.tail;
            ctx.globalAlpha = Math.max(0.05, ratio * ratio * (preset.maxAlpha * 0.85) + near * 0.25);
          }
          ctx.fillText(chChar, x, y);
        }
      }
      ctx.globalAlpha = 1;
      raf = requestAnimationFrame(render);
    };

    return {
      canvas,
      start() {
        if (raf) return;
        last = performance.now();
        raf = requestAnimationFrame(render);
      },
      stop() {
        if (!raf) return;
        cancelAnimationFrame(raf);
        raf = 0;
        ctx.clearRect(0, 0, cw, ch);
      },
    };
  }

  /* ═════════════════════════ 4. WIRE TERRAIN 4 (OriginKit 3D Wireframe Mountain Flyover) ═════════════════════════ */
  function createWireTerrainRenderer(canvas) {
    if (!canvas) return { start() {}, stop() {}, canvas: null };
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return { start() {}, stop() {}, canvas };

    const PRESETS = {
      originkit: { ridge: "56,189,248", valley: "129,140,248", peak: "45,212,191", horizon: "rgba(56,189,248,0.16)", alpha: 0.78 },
      emerald:   { ridge: "52,211,153", valley: "13,148,136",  peak: "167,243,208", horizon: "rgba(52,211,153,0.16)", alpha: 0.76 },
      night:     { ridge: "34,211,238", valley: "74,222,128",  peak: "186,230,253", horizon: "rgba(34,211,238,0.14)", alpha: 0.72 },
      midnight:  { ridge: "96,165,250", valley: "167,139,250", peak: "224,242,254", horizon: "rgba(96,165,250,0.16)", alpha: 0.76 },
      paper:     { ridge: "30,64,175",  valley: "71,85,105",   peak: "15,118,110",  horizon: "rgba(30,64,175,0.06)",  alpha: 0.24 },
    };

    let dpr = 1, cw = 1, ch = 1, raf = 0, last = 0, travel = 0;
    let camX = 0, camTilt = 0;

    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      cw = Math.max(1, Math.round(window.innerWidth));
      ch = Math.max(1, Math.round(window.innerHeight));
      canvas.width = Math.round(cw * dpr);
      canvas.height = Math.round(ch * dpr);
      canvas.style.width = cw + "px";
      canvas.style.height = ch + "px";
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener("resize", resize);
    resize();

    function terrainHeight(gx, gz) {
      // Multi-octave ridge noise forming dramatic valleys in center & peaks on flanks
      const canyon = Math.min(1, Math.abs(gx) / 9.5);
      const ridge1 = Math.sin(gx * 0.42 + gz * 0.24) * Math.cos(gx * 0.19 - gz * 0.31);
      const ridge2 = Math.sin(gx * 0.95 - gz * 0.62) * 0.48;
      const ridge3 = Math.cos(gx * 1.7 + gz * 1.15) * 0.22;
      const mountain = Math.abs(ridge1 + ridge2 + ridge3);
      return (0.25 + canyon * canyon * 2.4) * (1.2 + mountain * 2.1);
    }

    const COLS = 44;
    const ROWS = 34;

    const render = now => {
      raf = 0;
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      travel += dt * 3.1;

      const preset = PRESETS[currentTheme] || PRESETS.originkit;
      camX += (pointer.nx * 2.2 - camX) * Math.min(1, dt * 3.2);
      camTilt += (pointer.ny * 26 - camTilt) * Math.min(1, dt * 3.2);

      ctx.clearRect(0, 0, cw, ch);

      const horizonY = ch * 0.41 + camTilt;
      const fov = Math.min(cw, ch) * 0.88;
      const camH = 4.6;
      const zSpacing = 1.15;
      const xSpacing = 0.92;
      const zFrac = travel % zSpacing;
      const zBase = Math.floor(travel / zSpacing);

      // Soft horizon atmospheric glow
      const glow = ctx.createLinearGradient(0, horizonY - ch * 0.22, 0, horizonY + ch * 0.32);
      glow.addColorStop(0, "rgba(0,0,0,0)");
      glow.addColorStop(0.5, preset.horizon);
      glow.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = glow;
      ctx.fillRect(0, horizonY - ch * 0.22, cw, ch * 0.54);

      // Project grid vertices back-to-front
      const grid = new Array(ROWS);
      for (let r = 0; r < ROWS; r++) {
        const zWorldIndex = zBase + (ROWS - 1 - r);
        const z = (ROWS - 1 - r) * zSpacing - zFrac + 1.4;
        const depth = Math.max(0.4, z);
        const fade = Math.max(0, Math.min(1, 1 - (depth / (ROWS * zSpacing))));
        const rowPts = new Array(COLS);
        for (let c = 0; c < COLS; c++) {
          const gx = (c - (COLS - 1) * 0.5) * xSpacing;
          const h = terrainHeight(gx, zWorldIndex * 0.45);
          const wx = gx - camX;
          const wy = camH - h;
          const sx = cw * 0.5 + (wx * fov) / depth;
          const sy = horizonY + (wy * fov) / depth;
          rowPts[c] = { sx, sy, h, fade };
        }
        grid[r] = rowPts;
      }

      ctx.lineJoin = "round";
      // Draw horizontal ridge contours (back-to-front) + longitudinal ribs
      for (let r = 0; r < ROWS; r++) {
        const row = grid[r];
        const rowFade = row[0].fade;
        if (rowFade <= 0.02) continue;
        const a = (rowFade * rowFade * preset.alpha).toFixed(3);
        ctx.strokeStyle = r % 3 === 0 ? `rgba(${preset.ridge},${a})` : `rgba(${preset.valley},${a})`;
        ctx.lineWidth = 0.75 + rowFade * 0.85;
        ctx.beginPath();
        for (let c = 0; c < COLS; c++) {
          const pt = row[c];
          if (c === 0) ctx.moveTo(pt.sx, pt.sy);
          else ctx.lineTo(pt.sx, pt.sy);
        }
        ctx.stroke();

        // Subtle longitudinal wireframe connectors
        if (r > 0) {
          const prev = grid[r - 1];
          const la = (rowFade * rowFade * preset.alpha * 0.52).toFixed(3);
          ctx.strokeStyle = `rgba(${preset.peak},${la})`;
          ctx.lineWidth = 0.6 + rowFade * 0.4;
          ctx.beginPath();
          for (let c = 0; c < COLS; c += 2) {
            ctx.moveTo(prev[c].sx, prev[c].sy);
            ctx.lineTo(row[c].sx, row[c].sy);
          }
          ctx.stroke();
        }
      }

      raf = requestAnimationFrame(render);
    };

    return {
      canvas,
      start() {
        if (raf) return;
        last = performance.now();
        raf = requestAnimationFrame(render);
      },
      stop() {
        if (!raf) return;
        cancelAnimationFrame(raf);
        raf = 0;
        ctx.clearRect(0, 0, cw, ch);
      },
    };
  }

  const latticeCanvas = document.getElementById("latticeFlightCanvas");
  const particleCanvas = document.getElementById("particleDriftCanvas");
  const asciiCanvas = document.getElementById("asciiRainCanvas");
  const wireCanvas = document.getElementById("wireTerrainCanvas");
  const lattice = createLatticeFlightRenderer(latticeCanvas);
  const particles = createParticleDriftRenderer(particleCanvas);
  const asciiRain = createAsciiRainRenderer(asciiCanvas);
  const wireTerrain = createWireTerrainRenderer(wireCanvas);

  function effectiveMode() {
    if (!readingTheme) return savedMode;
    const own = localStorage.getItem("studyReadingBg-" + readingTheme);
    return VALID_MODES.has(own) ? own : READING_MATCH[readingTheme];
  }

  function sync() {
    currentMode = effectiveMode();
    const calm = CALM_MODES.has(currentMode);
    const allowBg = currentMode !== "off" && !calm && (currentTheme !== "paper" || currentMode === "wire-terrain");
    const showLattice = allowBg && currentMode === "lattice" && !document.hidden;
    const showParticles = allowBg && currentMode === "particles" && !document.hidden;
    const showAscii = allowBg && currentMode === "ascii-rain" && !document.hidden;
    const showWire = allowBg && currentMode === "wire-terrain" && !document.hidden;

    document.documentElement.classList.toggle("has-live-bg", allowBg);
    document.documentElement.dataset.bgEffect = allowBg || calm ? currentMode : "off";
    const calmBackdrop = document.getElementById("calmBackdrop");
    if (calmBackdrop) calmBackdrop.hidden = !calm;

    if (latticeCanvas) latticeCanvas.hidden = !showLattice;
    if (particleCanvas) particleCanvas.hidden = !showParticles;
    if (asciiCanvas) asciiCanvas.hidden = !showAscii;
    if (wireCanvas) wireCanvas.hidden = !showWire;

    if (showLattice) lattice.start(); else lattice.stop();
    if (showParticles) particles.start(); else particles.stop();
    if (showAscii) asciiRain.start(); else asciiRain.stop();
    if (showWire) wireTerrain.start(); else wireTerrain.stop();
  }

  const api = {
    getMode: () => currentMode,
    isEnabled: () => currentMode !== "off",
    setMode(mode) {
      const next = VALID_MODES.has(mode) ? mode : "wire-terrain";
      if (readingTheme) localStorage.setItem("studyReadingBg-" + readingTheme, next);
      else {
        savedMode = next;
        localStorage.setItem("studyBgEffect", next);
      }
      sync();
    },
    setEnabled(next) {
      api.setMode(next ? "wire-terrain" : "off");
    },
    setTheme(theme) {
      readingTheme = READING_MATCH[theme] ? theme : "";
      currentTheme = readingTheme ? (theme === "dusk" ? "night" : "paper") : theme || "originkit";
      sync();
    },
  };
  window.OriginKitBackdrop = api;
  window.OriginKitParticleDrift = api;

  document.addEventListener("visibilitychange", sync);
  sync();
})();
