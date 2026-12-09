import React, { useEffect, useRef } from 'react';
import { TIER_PARAMS, downgrade } from './perf';

// The living background: a GPU shader paints flowing aurora/nebula light in the current theme's colours, and a layer of
// glowing particles drifts above it. Both follow the cursor, speed up while Chotuu is working or replying, and fade
// smoothly when the theme changes. Falls back to a plain gradient without WebGL; stops under "reduce motion".

const STYLE = { // per theme: flow speed, pattern scale, how strongly the pattern folds into itself
  jarvis: { speed: 0.10, scale: 1.7, warp: 3.2 },
  truck: { speed: 0.16, scale: 1.25, warp: 2.6 },
  chai: { speed: 0.08, scale: 1.1, warp: 2.0 },
  margalla: { speed: 0.07, scale: 1.4, warp: 2.8 },
  monsoon: { speed: 0.13, scale: 2.0, warp: 3.4 },
  lapis: { speed: 0.06, scale: 1.2, warp: 2.2 },
};

const VERT = 'attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }';
const FRAG = `
precision mediump float;
uniform vec2 uRes; uniform float uTime; uniform vec2 uMouse;
uniform vec3 uA; uniform vec3 uB; uniform vec3 uBase;
uniform float uEnergy; uniform float uDark; uniform vec3 uStyle;

float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p){
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 4; i++) { v += a * noise(p); p = p * 2.03 + vec2(1.7, 9.2); a *= 0.5; }
  return v;
}

void main(){
  vec2 uv = gl_FragCoord.xy / uRes;
  float aspect = uRes.x / uRes.y;
  vec2 p = (uv - 0.5) * vec2(aspect, 1.0);
  float t = uTime * uStyle.x * (1.0 + uEnergy * 1.4);

  // domain-warped noise: slow rivers of light
  vec2 q = vec2(fbm(p * uStyle.y + vec2(0.0, t)), fbm(p * uStyle.y + vec2(5.2, 1.3) - t * 0.8));
  vec2 r = vec2(fbm(p * uStyle.y + uStyle.z * q + vec2(1.7, 9.2) + t * 1.2), fbm(p * uStyle.y + uStyle.z * q + vec2(8.3, 2.8) - t));
  float f = fbm(p * uStyle.y + uStyle.z * r);

  float gain = mix(0.55, 1.0, uDark) * (1.0 + uEnergy * 0.55);
  vec3 col = uBase;
  col = mix(col, uA, smoothstep(0.30, 0.90, f) * 0.50 * gain);
  col = mix(col, uB, smoothstep(0.25, 1.05, length(q)) * 0.38 * gain);

  // bright aurora ridges where the noise folds
  float ridge = 1.0 - abs(f * 2.0 - 1.0);
  col += uA * pow(ridge, 6.0) * 0.20 * gain;
  col += uB * pow(max(0.0, 1.0 - abs(length(r) - 0.9)), 8.0) * 0.14 * gain;

  // light that follows the cursor
  vec2 m = (uMouse - 0.5) * vec2(aspect, 1.0);
  float md = distance(p, m);
  col += mix(uA, uB, 0.35) * exp(-md * md * 7.0) * (0.16 + uEnergy * 0.12) * mix(0.8, 1.0, uDark);

  // soft vignette and a whisper of film grain
  col *= 1.0 - 0.30 * dot(uv - 0.5, uv - 0.5) * 2.0;
  col += (hash(gl_FragCoord.xy + fract(uTime)) - 0.5) * 0.022;
  gl_FragColor = vec4(col, 1.0);
}`;

const triplet = (name, fallback) => {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(`--c-${name}`).trim();
  const n = raw.split(/[\s,]+/).map(Number);
  return n.length === 3 && n.every(Number.isFinite) ? n.map(v => v / 255) : fallback;
};

function makeSprite(rgb) {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  const grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  const col = rgb.map(v => Math.round(v * 255)).join(',');
  grad.addColorStop(0, `rgba(${col},1)`);
  grad.addColorStop(0.25, `rgba(${col},0.55)`);
  grad.addColorStop(1, `rgba(${col},0)`);
  g.fillStyle = grad;
  g.fillRect(0, 0, 64, 64);
  return c;
}

export default function LiveBackground({ themeId, dark, busy, tier = 'high' }) {
  const wrap = useRef(null);
  const glRef = useRef(null);
  const partRef = useRef(null);
  const live = useRef({ themeId, dark, busy });
  live.current = { themeId, dark, busy };

  useEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const small = window.innerWidth < 768;
    const T = TIER_PARAMS[tier] || TIER_PARAMS.high;
    const glCanvas = glRef.current;
    const pCanvas = partRef.current;
    const pctx = pCanvas.getContext('2d');
    let gl = null;
    // "minimal" tier: no shader at all (a still gradient shows instead): the page stays light on weak or CPU-only graphics
    if (T.shader) { try { gl = glCanvas.getContext('webgl', { antialias: false, alpha: false, powerPreference: 'low-power' }); } catch { gl = null; } }

    let prog = null, uni = {};
    if (gl) {
      const compile = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null; };
      const vs = compile(gl.VERTEX_SHADER, VERT), fs = compile(gl.FRAGMENT_SHADER, FRAG);
      if (vs && fs) {
        prog = gl.createProgram();
        gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
        if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) prog = null;
      }
      if (prog) {
        gl.useProgram(prog);
        const buf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, buf);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); // one big triangle
        const loc = gl.getAttribLocation(prog, 'p');
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
        ['uRes', 'uTime', 'uMouse', 'uA', 'uB', 'uBase', 'uEnergy', 'uDark', 'uStyle'].forEach(n => { uni[n] = gl.getUniformLocation(prog, n); });
      }
    }
    glCanvas.style.display = prog ? 'block' : 'none';

    const S = { mouse: [0.5, 0.45], mouseT: [0.5, 0.45], energy: 0, pulse: 0, t: Math.random() * 100,
      a: [0.3, 0.6, 0.9], b: [0.8, 0.4, 0.7], base: [0.05, 0.07, 0.1], aT: null, bT: null, baseT: null, style: [0.1, 1.5, 3] };
    const sprites = {};
    const particles = [];
    let stars = [], nextStar = 4, w = 1, h = 1, raf = 0, last = 0, frame = 0;
    let quality = small ? Math.min(T.scale, 0.35) : T.scale, slow = 0; // shader resolution; lowered automatically on slow machines
    let lastActive = performance.now();

    const resize = () => {
      const cw = wrap.current.clientWidth || window.innerWidth, ch = wrap.current.clientHeight || window.innerHeight;
      const scale = quality; // the shader is soft, so it renders at low resolution and is scaled up
      glCanvas.width = Math.max(2, Math.floor(cw * scale)); glCanvas.height = Math.max(2, Math.floor(ch * scale));
      pCanvas.width = w = cw; pCanvas.height = h = ch;
      if (gl && prog) gl.viewport(0, 0, glCanvas.width, glCanvas.height);
      const count = reduced ? 0 : small ? Math.min(T.particles, 26) : T.particles;
      while (particles.length < count) particles.push({ x: Math.random() * w, y: Math.random() * h, z: 0.25 + Math.random() * 0.75,
        s: 2 + Math.random() * 5, ph: Math.random() * 6.28, c: Math.floor(Math.random() * 3) });
      particles.length = count;
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(wrap.current);

    const onMove = (e) => { lastActive = performance.now(); const p = e.touches ? e.touches[0] : e; S.mouseT = [p.clientX / window.innerWidth, 1 - p.clientY / window.innerHeight]; S.mouseP = [p.clientX / window.innerWidth, p.clientY / window.innerHeight]; };
    const onPulse = () => { lastActive = performance.now(); S.pulse = Math.min(1, S.pulse + 0.4); };
    const onKey = () => { lastActive = performance.now(); };
    window.addEventListener('keydown', onKey);
    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('touchmove', onMove, { passive: true });
    window.addEventListener('chotuu-pulse', onPulse);

    const readColors = () => {
      S.aT = triplet('accent', S.a); S.bT = triplet('accent2', S.b); S.baseT = triplet('bg', S.base);
      S.style = Object.values(STYLE[live.current.themeId] || STYLE.lapis);
      ['a', 'b', 'c'].forEach((k, i) => { const col = [S.aT, S.bT, live.current.dark ? [1, 1, 1] : S.aT][i]; sprites[i] = makeSprite(col); });
    };
    let lastKey = '';
    const lerp = (a, b, k) => a + (b - a) * k;

    const draw = (now, dt) => {
      const { themeId: tid, dark: dk, busy: bz } = live.current;
      const key = `${tid}|${dk}`;
      if (key !== lastKey || frame % 90 === 0) { // theme vars are set by the app after mount, so keep re-reading them
        const before = `${S.aT}|${S.bT}`;
        S.aT = triplet('accent', S.a); S.bT = triplet('accent2', S.b); S.baseT = triplet('bg', S.base);
        S.style = Object.values(STYLE[tid] || STYLE.lapis);
        if (key !== lastKey || before !== `${S.aT}|${S.bT}`) { [S.aT, S.bT, dk ? [1, 1, 1] : S.aT].forEach((c, i) => { sprites[i] = makeSprite(c); }); }
        lastKey = key;
      }
      const k = Math.min(1, dt * 3);
      for (let i = 0; i < 3; i++) { S.a[i] = lerp(S.a[i], S.aT[i], k * 0.6); S.b[i] = lerp(S.b[i], S.bT[i], k * 0.6); S.base[i] = lerp(S.base[i], S.baseT[i], k * 0.6); }
      S.mouse[0] = lerp(S.mouse[0], S.mouseT[0], Math.min(1, dt * 2.2)); S.mouse[1] = lerp(S.mouse[1], S.mouseT[1], Math.min(1, dt * 2.2));
      S.pulse = Math.max(0, S.pulse - dt * 0.9);
      S.energy = lerp(S.energy, Math.max(bz ? 0.75 : 0, S.pulse), Math.min(1, dt * 2.5));
      S.t += dt;

      if (prog) {
        gl.uniform2f(uni.uRes, glCanvas.width, glCanvas.height); gl.uniform1f(uni.uTime, S.t);
        gl.uniform2f(uni.uMouse, S.mouse[0], S.mouse[1]);
        gl.uniform3fv(uni.uA, S.a); gl.uniform3fv(uni.uB, S.b); gl.uniform3fv(uni.uBase, S.base);
        gl.uniform1f(uni.uEnergy, S.energy); gl.uniform1f(uni.uDark, dk ? 1 : 0); gl.uniform3fv(uni.uStyle, S.style);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }

      // particles: soft glowing motes with depth (parallax), twinkle, and a rare shooting star in dark mode
      pctx.clearRect(0, 0, w, h);
      if (!reduced) {
        const speed = 1 + S.energy * 2.2;
        const px = (S.mouse[0] - 0.5) * -46, py = (0.5 - S.mouse[1]) * -30;
        pctx.globalCompositeOperation = dk ? 'lighter' : 'source-over';
        for (const p of particles) {
          p.y -= (6 + 26 * p.z) * dt * speed;
          p.x += Math.sin(S.t * 0.35 + p.ph) * 9 * dt;
          if (p.y < -20) { p.y = h + 20; p.x = Math.random() * w; }
          const tw = 0.55 + 0.45 * Math.sin(S.t * 1.3 + p.ph * 3);
          pctx.globalAlpha = (dk ? 0.5 : 0.32) * tw * p.z;
          const size = p.s * (0.6 + p.z) * (1 + S.energy * 0.5) * 4.5;
          pctx.drawImage(sprites[p.c] || sprites[0], p.x + px * p.z - size / 2, p.y + py * p.z - size / 2, size, size);
        }
        if (dk) {
          nextStar -= dt;
          if (nextStar <= 0) { nextStar = 6 + Math.random() * 9; stars.push({ x: Math.random() * w * 0.8, y: Math.random() * h * 0.4, vx: 520 + Math.random() * 240, vy: 200 + Math.random() * 120, life: 1 }); }
          stars = stars.filter(s => s.life > 0);
          for (const s of stars) {
            s.x += s.vx * dt; s.y += s.vy * dt; s.life -= dt * 1.6;
            const g = pctx.createLinearGradient(s.x, s.y, s.x - s.vx * 0.12, s.y - s.vy * 0.12);
            const c = S.a.map(v => Math.round(v * 255 + 80 > 255 ? 255 : v * 255 + 80)).join(',');
            g.addColorStop(0, `rgba(${c},${0.9 * s.life})`); g.addColorStop(1, `rgba(${c},0)`);
            pctx.globalAlpha = 1; pctx.strokeStyle = g; pctx.lineWidth = 2; pctx.beginPath();
            pctx.moveTo(s.x, s.y); pctx.lineTo(s.x - s.vx * 0.12, s.y - s.vy * 0.12); pctx.stroke();
          }
        }
        pctx.globalAlpha = 1; pctx.globalCompositeOperation = 'source-over';
      }
    };

    readColors();
    for (let i = 0; i < 3; i++) { S.a[i] = S.aT[i]; S.b[i] = S.bT[i]; S.base[i] = S.baseT[i]; }
    const FRAME_MS = 1000 / (small ? Math.min(T.fps, 30) : T.fps);
    const loop = (now) => {
      raf = requestAnimationFrame(loop);
      // nobody around and nothing happening for a while: drop to a trickle of frames (saves battery and fan noise)
      const idle = !live.current.busy && now - lastActive > 45000;
      const want = idle ? Math.max(FRAME_MS, 100) : FRAME_MS; // the frame time we're aiming for right now
      if (document.hidden || now - last < want) return;
      const gap = now - last;
      const dt = Math.min(0.1, gap / 1000 || 0.016);
      last = now; frame += 1;
      // can't keep up (older / integrated graphics)? shrink the shader's resolution a step; it's soft anyway
      slow = slow * 0.9 + (gap > want * 1.8 ? 1 : 0) * 0.1;
      if (slow > 0.35 && frame > 20) {
        if (quality > 0.2) { quality = Math.max(0.2, quality * 0.8); slow = 0; resize(); }
        else if (frame > 120) { slow = 0; downgrade(); } // smallest size and still struggling: use a lighter tier from now on
      }
      draw(now, dt);
    };
    if (reduced || !T.shader) { draw(0, 0.016); } else { raf = requestAnimationFrame(loop); } // minimal tier: one still frame, no loop

    const onLost = (e) => e.preventDefault();
    glCanvas.addEventListener('webglcontextlost', onLost);
    return () => {
      cancelAnimationFrame(raf); ro.disconnect();
      window.removeEventListener('pointermove', onMove); window.removeEventListener('touchmove', onMove);
      window.removeEventListener('chotuu-pulse', onPulse); window.removeEventListener('keydown', onKey);
      glCanvas.removeEventListener('webglcontextlost', onLost);
      if (gl) gl.getExtension('WEBGL_lose_context')?.loseContext();
    };
  }, [tier]);

  return (
    <div ref={wrap} className="absolute inset-0 overflow-hidden" aria-hidden="true">
      <div className="absolute inset-0 live-fallback" />
      <canvas ref={glRef} className="absolute inset-0 h-full w-full" />
      <canvas ref={partRef} className="absolute inset-0 h-full w-full" />
    </div>
  );
}
