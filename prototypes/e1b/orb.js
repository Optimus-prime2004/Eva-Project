// Eva's kolam in three dimensions. WebGL 2, no libraries. One thread, five dots, three treatments.
// The thread is the exact figure from Eva's logo: loops of three quarters of a circle around the
// outer dots, joined by straight runs that cross over and under in turn.
'use strict';
const R = Math.SQRT2 / 4, TAU = Math.PI * 2;
const DOTS = [[0, 0], [1, 0], [0, 1], [-1, 0], [0, -1]];
const LENS = 0.383, WAVE = 3.44, STEP = Math.PI / WAVE; // the border that continues the thread

function sample(open) {
  const pts = [], line = (a, b, s1, s2) => {
    for (let i = 0; i < 60; i++) {
      const u = i / 60, x = a[0] + (b[0] - a[0]) * u, y = a[1] + (b[1] - a[1]) * u;
      const bump = c => Math.exp(-(((u - c) / 0.13) ** 2));
      pts.push([x, y, s1 * bump(0.25) + s2 * bump(0.75)]);
    }
  };
  const around = (cx, cy, degrees) => { // three quarters of a circle, clockwise
    for (let i = 0; i < 110; i++) { const a = degrees * Math.PI / 180 - 1.5 * Math.PI * i / 110; pts.push([cx + R * Math.cos(a), cy + R * Math.sin(a), 0]); }
  };
  if (open) for (let x = 1 + STEP * 22; x > 0.75; x -= 0.012) pts.push([x, -LENS * Math.cos(WAVE * (x - 1)), 0.9 * Math.sin(WAVE * (x - 1)), 1]);
  line([.75, -.25], [-.25, .75], 1, -1); around(0, 1, 225);
  line([.25, .75], [-.75, -.25], 1, -1); around(-1, 0, 315);
  line([-.75, .25], [.25, -.75], 1, -1); around(0, -1, 45);
  line([-.25, -.75], [.75, .25], 1, -1);
  if (open) for (let x = 0.75; x < 1 + STEP * 22; x += 0.012) pts.push([x, LENS * Math.cos(WAVE * (x - 1)), -0.9 * Math.sin(WAVE * (x - 1)), 1]);
  else around(1, 0, 135);
  if (!open) pts.push(pts[0], pts[1]);
  return pts;
}

const COMMON = `#version 300 es
precision highp float;
uniform vec2 uView, uCenter; uniform float uScale, uWrap, uSquash, uTime, uLevel, uAmp, uPhase; uniform mat3 uRot; uniform float uHist[24];
vec3 place(vec4 k) {               // k: x, y, over/under, 1 on the border
  float rho = length(k.xy) + 1e-5, a = rho * 0.70;
  float ripple = k.w > 0.5 ? 0.0 : uAmp * uLevel * 0.085 * sin(rho * 4.0 - uTime * 7.0) * smoothstep(0.1, 0.8, rho) * (1.0 - uWrap * 0.3);
  vec3 ball = vec3(sin(a) * k.xy / rho, cos(a)) * (1.0 + k.z * 0.05 + ripple);
  vec3 flat_ = vec3(k.xy * (1.0 + ripple * 0.6), k.z * 0.10);
  if (k.w > 0.5) {
    float n = clamp((k.x - 1.0) / ${STEP.toFixed(5)}, 0.0, 22.0), m = clamp(n + 1.0 - uPhase, 0.0, 22.9); int i = int(m);
    float h = mix(uHist[i], uHist[min(i + 1, 23)], smoothstep(0.0, 1.0, fract(m)));
    flat_.y *= mix(1.0, h, smoothstep(0.0, 1.0, n));
  }
  return mix(flat_, ball, uWrap) * uSquash;
}
vec4 proj(vec3 p) { p = uRot * p; float f = 4.6 / (4.6 - p.z); return vec4((p.xy * f * uScale + uCenter) / uView, -p.z * 0.12, 1.0); }
`;
const THREAD_V = COMMON + `
layout(location=0) in vec4 aP; layout(location=1) in vec4 aQ; layout(location=2) in vec2 aTS;
uniform float uWidth; out float vT, vS, vZ, vX; out vec3 vN;
void main() {
  vec3 p = place(aP), q = place(aQ); vec4 a = proj(p), b = proj(q);
  vec2 d = normalize((b.xy - a.xy) * uView + vec2(1e-6, 0)), n = vec2(-d.y, d.x);
  a.xy += n * aTS.y * uWidth / uView; gl_Position = a;
  vT = aTS.x; vS = aTS.y; vZ = (uRot * p).z; vX = aP.w > 0.5 ? aP.x : 0.0; vN = vec3(n, 0);
}`;
const THREAD_F = `#version 300 es
precision highp float;
in float vT, vS, vZ, vX; in vec3 vN; out vec4 o;
uniform vec3 uA, uB, uCase; uniform float uDraw, uGap, uBead, uBeadOn, uAlpha, uSide, uGapAt, uRough, uTubes, uReach; uniform float uTime;
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
  if (vT > uDraw || uDraw < 0.004 || (uSide > 0.5 && vZ < 0.0) || (uSide < -0.5 && vZ >= 0.0)) discard;
  float g = abs(vT - uGapAt); g = min(g, 1.0 - g); if (g < uGap) discard;
  float s = abs(vS), aa = fwidth(vS) * 1.4;
  float core = 1.0 - smoothstep(0.58 - aa, 0.58, s), edge = 1.0 - smoothstep(1.0 - aa * 1.5, 1.0, s);
  float k = clamp(vS / 0.58, -1.0, 1.0); vec3 n = normalize(vN * k + vec3(0, 0, sqrt(1.0 - k * k) + 0.05));
  vec3 L = normalize(vec3(-0.45, 0.75, 0.7)); float dif = max(dot(n, L), 0.0), sp = pow(max(dot(reflect(-L, n), vec3(0, 0, 1)), 0.0), 26.0);
  vec3 c = mix(uA, uB, 0.5 + 0.5 * sin(vT * 6.2832 + 0.7));
  float tail = clamp((vX - 0.75) / uReach, 0.0, 1.0);
  c = mix(c, uB, tail);
  vec3 lit = mix(c, c * (0.32 + 0.85 * dif) + vec3(0.9, 0.95, 1.0) * sp * 0.55, uTubes);
  float bd = abs(fract(vT - uBead + 0.5) - 0.5); lit += uBeadOn * (exp(-bd * bd * 2600.0) * vec3(1.0) + exp(-bd * bd * 260.0) * c * 0.8);
  if (uRough > 0.0) { float r = hash(floor(gl_FragCoord.xy * 0.6)); core *= mix(1.0, step(0.34, r) * (0.55 + 0.45 * r), uRough); }
  float depth = mix(1.0, 0.35 + 0.65 * smoothstep(-1.0, 0.4, vZ), uTubes);
  float al = mix(edge * 0.75 * uTubes, 1.0, core) * uAlpha * depth * (1.0 - smoothstep(0.55, 1.0, tail)) ;
  o = vec4(mix(uCase, lit, core) * al, al);
}`;
const DOT_V = COMMON + `
layout(location=0) in vec2 aC; uniform vec4 uDot; uniform float uSize; out vec2 vC; out float vZ;
void main() { vec3 p = place(uDot); vec4 a = proj(p); vZ = (uRot * p).z; a.xy += aC * uSize / uView; gl_Position = a; vC = aC; }`;
const DOT_F = `#version 300 es
precision highp float; in vec2 vC; in float vZ; out vec4 o; uniform vec3 uA; uniform float uAlpha, uLit;
void main() { float r = length(vC), aa = fwidth(r); float d = 1.0 - smoothstep(0.42 - aa, 0.42, r); float halo = exp(-r * r * 5.0) * uLit * 0.28 * (1.0 - smoothstep(0.7, 1.0, r));
  float sp = exp(-dot(vC - vec2(-0.13, 0.15), vC - vec2(-0.13, 0.15)) * 60.0);
  vec3 c = mix(vec3(0.36, 0.41, 0.54), mix(uA, vec3(0.95, 0.97, 1.0), 0.45) * (0.98 - 1.1 * dot(vC, vC)), uLit) + sp * 0.35; float al = max(d, halo) * uAlpha * (0.4 + 0.6 * smoothstep(-1.0, 0.3, vZ)); o = vec4(mix(uA * halo, c, d) * uAlpha, al); }`;
const BALL_V = `#version 300 es
layout(location=0) in vec2 aC; uniform vec2 uView, uCenter; uniform float uScale; out vec2 vC; void main() { vC = aC * 2.4; gl_Position = vec4((aC * 2.4 * uScale + uCenter) / uView, 0.9, 1); }`;
const BALL_F = `#version 300 es
precision highp float; in vec2 vC; out vec4 o; uniform vec3 uA, uB; uniform float uGlow, uFront, uGlass, uLevel;
void main() { float r = length(vC) / 1.09, aa = fwidth(r) * 1.5, in_ = 1.0 - smoothstep(1.0 - aa, 1.0, r); vec3 c = vec3(0); float a = 0.0;
  if (uFront < 0.5) {
    float halo = pow(max(0.0, 1.0 - (r - 1.0) / 1.15), 3.2) * uGlow * (0.55 + 0.45 * uLevel) * step(1.0 - aa, r); c = mix(uA, uB, 0.5 + 0.4 * vC.y) * halo * 0.42; a = halo * 0.25;
    float low = exp(-dot(vC - vec2(0.1, -0.62), vC - vec2(0.1, -0.62)) * 2.2), up = exp(-dot(vC - vec2(-0.35, 0.5), vC - vec2(-0.35, 0.5)) * 1.7);
    vec3 body = vec3(0.045, 0.06, 0.125) + uB * low * (0.30 + 0.2 * uLevel) + uA * up * 0.26; body *= 1.0 - 0.35 * r * r;
    c = mix(c, body, in_ * uGlass); a = mix(a, 1.0, in_ * uGlass);
  } else {
    float z = sqrt(max(0.0, 1.0 - r * r)), fres = pow(1.0 - z, 3.0); vec2 h = (vC - vec2(-0.36, 0.56)) * mat2(0.86, -0.5, 0.5, 0.86);
    float win = exp(-pow(h.x / 0.34, 4.0) - pow(h.y / 0.13, 4.0)) * 0.20, rim = fres * (0.35 + 0.5 * smoothstep(-0.2, 1.0, vC.y - vC.x * 0.4));
    float under = fres * smoothstep(0.2, 1.0, -vC.y); c = (vec3(0.86, 0.92, 1.0) * (win + rim * 0.55) + uB * under * 0.6) * in_ * uGlass; a = (win * 0.6 + rim * 0.3) * in_ * uGlass;
  }
  o = vec4(c, a); }`;
const GRAIN_V = COMMON + `
layout(location=0) in vec4 aK; layout(location=1) in vec4 aS; layout(location=2) in vec4 aL;   // on the thread; on a shell; in the grid
uniform float uW[4], uDraw, uPx, uGap; uniform vec2 uGrid; out float vT, vB; out float vK;
void main() {
  float r = aS.w, t = uTime * (0.25 + 0.5 * r);
  vec3 k = place(vec4(aK.xy, 0.0, 0.0)) + (aS.xyz * (0.025 + 0.02 * r));
  vec3 shell = aS.xyz * (1.12 + 0.10 * uLevel * sin(uTime * 6.0 + r * 40.0) + 0.02 * sin(t * 3.0 + r * 30.0));
  float a = fract(aK.w + r * 17.0) * 6.2832 + uTime * (0.35 + 0.5 * r) , rr = 1.18 + 0.24 * (r - 0.5) + uLevel * 0.30 * sin(a * 5.0 + uTime * 3.0) * r;
  vec3 ring = vec3(cos(a) * rr, sin(a) * rr, 0.14 * (r - 0.5));
  float sw = uTime * 1.4 + r * 6.0; vec3 swirl = vec3(aS.x * cos(sw) - aS.z * sin(sw), aS.y * 0.8 + 0.12 * sin(sw * 2.0), aS.x * sin(sw) + aS.z * cos(sw)) * (0.55 + 0.6 * r);
  float pick = fract(r * 7.31 + aS.y * 3.7), c0 = uW[0], c1 = c0 + uW[1], c2 = c1 + uW[2];   // each grain goes to one place
  float s0 = smoothstep(pick - 0.06, pick + 0.06, c0 * 1.12 - 0.06), s1 = smoothstep(pick - 0.06, pick + 0.06, c1 * 1.12 - 0.06), s2 = smoothstep(pick - 0.06, pick + 0.06, c2 * 1.12 - 0.06);
  vec3 p = mix(swirl, mix(ring, mix(shell, k, s0), s1), s2);
  float g = abs(aK.w - 0.86); g = min(g, 1.0 - g); float out_ = (1.0 - smoothstep(0.0, 0.02, uGap - g)) * uW[0] + 1.0 - uW[0];
  gl_Position = proj(p); float z = (uRot * p).z; vK = (0.30 + 0.70 * smoothstep(-1.0, 0.7, z)) * (aK.w <= uDraw ? 1.0 : 0.12) * mix(0.1, 1.0, out_); vT = aK.w; vB = r;
  gl_PointSize = uPx * (0.75 + 0.9 * r * r) * (1.0 + 0.35 * z);
}`;
const GRAIN_F = `#version 300 es
precision highp float; in float vT, vB, vK; out vec4 o; uniform vec3 uA, uB; uniform float uAlpha, uBead, uBeadOn;
void main() { vec2 c = gl_PointCoord - 0.5; float d = 1.0 - smoothstep(0.30, 0.5, length(c)); vec3 k = mix(uA, uB, 0.5 + 0.5 * sin(vT * 6.2832)); k = mix(k, vec3(0.93, 0.95, 1.0), vB * vB * 0.55);
  float b = abs(fract(vT - uBead + 0.5) - 0.5); float hot = uBeadOn * exp(-b * b * 700.0); float a = d * uAlpha * vK * (0.55 + 0.45 * vB) + d * hot * 0.6; o = vec4(mix(k, vec3(1), hot) * a, a); }`;

const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
// What a state looks like. Numbers move smoothly from one state to the next.
//  draw: how much of the thread is there; gap: an opening in it; bead: a light running along it
//  amp: how far sound moves it; dots: how many of the five are lit; size; tilt; glow
//  live: whether anything keeps moving. A state that isn't live draws nothing once it has settled.
const LAVENDER = '#A99BF5', CYAN = '#5CCFE6', MINT = '#6FE3C1', AMBER = '#F5C463', CORAL = '#F48A8A', SLATE = '#7E8BA6', VIOLET = '#8468F0';
const STATES = {
  idle:       { label: 'Ready', ta: 'தயார்', note: 'Eva is resting. The microphone is off.', a: VIOLET, b: CYAN, draw: 1, gap: 0, bead: 0, amp: 0, dots: 5, size: 1, glow: .5, lens: .30, grain: [1, 0, 0, 0], live: false },
  activating: { label: 'Waking up', ta: 'எழுகிறது', note: 'The thread draws itself around the dots.', a: LAVENDER, b: CYAN, draw: 1, gap: 0, bead: 0, amp: 0, dots: 5, size: 1, glow: .8, lens: .5, grain: [1, 0, 0, 0], live: true, once: 1500, sweep: true, cue: 'activate' },
  listening:  { label: 'Listening', ta: 'கேட்கிறது', note: 'The thread moves with your voice, only while you hold Talk.', a: CYAN, b: MINT, draw: 1, gap: 0, bead: 0, amp: 1.5, dots: 5, size: 1.04, glow: .9, lens: .2, grain: [.0, 0, 1, 0], live: true, cue: 'listen' },
  thinking:   { label: 'Thinking', ta: 'யோசிக்கிறது', note: 'A light travels along the thread.', a: VIOLET, b: LAVENDER, draw: 1, gap: 0, bead: .42, amp: 0, dots: 0, size: .98, glow: .6, lens: .4, grain: [.55, 0, 0, .45], live: true },
  speaking:   { label: 'Speaking', ta: 'பேசுகிறது', note: 'The thread moves with Eva\'s voice. Stop ends it at once.', a: LAVENDER, b: CYAN, draw: 1, gap: 0, bead: 0, amp: 1.2, dots: 5, size: 1.02, glow: .9, lens: .2, grain: [.55, .45, 0, 0], live: true },
  executing:  { label: 'Working', ta: 'செய்கிறது', note: 'Each dot that lights up is one step done.', a: VIOLET, b: MINT, draw: 1, gap: 0, bead: .7, amp: 0, dots: 'steps', size: 1, glow: .65, lens: .5, grain: [1, 0, 0, 0], live: true },
  approval:   { label: 'Needs your approval', ta: 'உங்கள் ஒப்புதல் தேவை', note: 'The thread is open until you decide in Eva\'s approval window.', a: AMBER, b: '#F2DDA8', draw: 1, gap: .055, bead: 0, amp: 0, dots: 5, size: 1, glow: .55, lens: .5, grain: [1, 0, 0, 0], live: false, cue: 'approval' },
  completed:  { label: 'Done', ta: 'முடிந்தது', note: 'The thread has closed.', a: MINT, b: '#C4F5E4', draw: 1, gap: 0, bead: 0, amp: 0, dots: 5, size: 1.03, glow: 1, lens: .6, grain: [1, 0, 0, 0], live: false, cue: 'done' },
  error:      { label: 'Something went wrong', ta: 'ஏதோ தவறு நடந்தது', note: 'The thread has come loose. Eva says what happened and what you can do.', a: CORAL, b: '#F5C1B4', draw: .72, gap: 0, bead: 0, amp: 0, dots: 5, size: 1, glow: .4, lens: .1, grain: [.8, .2, 0, 0], live: false, cue: 'error' },
  paused:     { label: 'Paused', ta: 'இடைநிறுத்தம்', note: 'Only the dots are left. Nothing runs, and the microphone is closed.', a: SLATE, b: '#A8B4CC', draw: 0, gap: 0, bead: 0, amp: 0, dots: 5, size: .98, glow: .1, lens: 0, grain: [1, 0, 0, 0], live: false, cue: 'pause' },
  locked:     { label: 'Locked', ta: 'பூட்டப்பட்டது', note: 'The kolam has folded shut. Windows Hello opens it.', a: SLATE, b: '#A8B4CC', draw: 1, gap: 0, bead: 0, amp: 0, dots: 0, size: .62, glow: .08, lens: 0, grain: [1, 0, 0, 0], live: false, cue: 'lock' },
  lockdown:   { label: 'Lockdown', ta: 'முழுப் பூட்டு', note: 'Everything is shut off, with a second ring around the kolam.', a: '#C9707A', b: SLATE, draw: 1, gap: 0, bead: 0, amp: 0, dots: 1, size: .5, glow: .12, lens: 0, grain: [1, 0, 0, 0], live: false, cue: 'lockdown', ring: 1 },
};

class Kolam {
  constructor(canvas) {
    const gl = this.gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: 'low-power' });
    this.canvas = canvas; this.ok = !!gl; if (!gl) return;
    this.design = 'vaasal'; this.state = 'idle'; this.now = this.target('idle'); this.hist = new Float32Array(24).fill(.3);
    this.frame = 0; this.steps = 0; this.layout = { x: .5, y: .5, r: .3 }; this.saver = false; this.still = false; this.level = 0; this.clock = 0; this.fps = 0; this.cost = 0; this.stateAt = 0;
    const prog = (v, f) => {
      const p = gl.createProgram();
      for (const [t, s] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x)); gl.attachShader(p, x); }
      gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
      const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name; u[n.replace('[0]', '')] = gl.getUniformLocation(p, n); }
      return { p, u };
    };
    this.P = { thread: prog(THREAD_V, THREAD_F), dot: prog(DOT_V, DOT_F), ball: prog(BALL_V, BALL_F), grain: prog(GRAIN_V, GRAIN_F) };
    const vao = (data, sizes) => { const a = gl.createVertexArray(), b = gl.createBuffer(), n = sizes.reduce((x, y) => x + y); gl.bindVertexArray(a); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW); let o = 0; sizes.forEach((s, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, s, gl.FLOAT, false, n * 4, o * 4); o += s; }); return { a, n: data.length / n }; };
    const strip = pts => { const d = [], n = pts.length; for (let i = 0; i < n - 1; i++) for (const s of [-1, 1]) { const p = pts[i], q = pts[i + 1]; d.push(p[0], p[1], p[2], p[3] || 0, q[0], q[1], q[2], q[3] || 0, i / (n - 2), s); } return vao(d, [4, 4, 2]); };
    const closed = sample(false), open = sample(true);
    this.G = { closed: strip(closed), open: strip(open), quad: vao([-1, -1, 1, -1, -1, 1, 1, 1], [2]) };
    const ring = []; for (let i = 0; i <= 202; i++) { const a = TAU * i / 200; ring.push([1.9 * Math.cos(a), 1.9 * Math.sin(a), 0]); } this.G.ring = strip(ring);
    let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, g = [];
    for (let i = 0; i < 9000; i++) {
      const u = rnd(), p = closed[Math.floor(u * (closed.length - 2))], z = 1 - 2 * (i + .5) / 9000, a = i * 2.399963, q = Math.sqrt(1 - z * z);
      const spread = (rnd() - .5) * .07, spread2 = (rnd() - .5) * .07;
      if (i % 9 === 0) { const d = DOTS[i / 9 % 5 | 0], aa = rnd() * TAU, rr = Math.sqrt(rnd()) * .10; g.push(d[0] + rr * Math.cos(aa), d[1] + rr * Math.sin(aa), 0, 0); }
      else g.push(p[0] + spread, p[1] + spread2, 0, u);
      g.push(q * Math.cos(a), z, q * Math.sin(a), rnd(), 0, 0, 0, 0);
    }
    this.G.grain = vao(g, [4, 4, 4]);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    new ResizeObserver(() => this.wake()).observe(canvas);
    document.addEventListener('visibilitychange', () => document.hidden ? this.rest() : this.wake());
    this.wake();
  }
  target(name) { const s = STATES[name], dots = s.dots === 'steps' ? this.steps : s.dots; return { a: hex(s.a), b: hex(s.b), draw: s.draw, gap: s.gap, amp: s.amp, size: s.size, glow: s.glow, lens: s.lens, beadOn: s.bead ? 1 : 0, ring: s.ring || 0, w: s.grain.slice(), lit: [0, 1, 2, 3, 4].map(i => i < dots ? 1 : .12) }; }
  set(name) { this.state = name; this.stateAt = performance.now(); if (STATES[name].sweep && !this.still) this.now.draw = 0; this.wake(); }
  wake() { if (!this.ok) return; this.settled = 0; if (!this.frame && !document.hidden) { this.last = performance.now(); this.frame = requestAnimationFrame(t => this.tick(t)); } }
  rest() { cancelAnimationFrame(this.frame); this.frame = 0; this.fps = 0; }
  tick(t) {
    this.frame = 0; const gap = this.saver ? 48 : 12;
    if (t - this.last < gap) { this.frame = requestAnimationFrame(x => this.tick(x)); return; }
    const dt = Math.min(.1, (t - this.last) / 1000 || .016); this.last = t; const s = STATES[this.state], goal = this.target(this.state), q = this.still ? 1 : 1 - Math.exp(-dt * 6);
    let moving = 0; const go = (x, y, k = q) => { const n = x + (y - x) * k; moving = Math.max(moving, Math.abs(y - n)); return Math.abs(y - n) < .002 ? y : n; };
    const n = this.now; for (const k of ['draw', 'gap', 'amp', 'size', 'glow', 'lens', 'beadOn', 'ring']) n[k] = go(n[k], goal[k], k === 'draw' && s.sweep && !this.still ? dt * 3.2 : q);
    for (const k of ['a', 'b', 'w', 'lit']) n[k] = n[k].map((x, i) => go(x, goal[k][i]));
    const lvl = s.amp ? this.input?.() || 0 : 0; this.level += (lvl - this.level) * (this.still ? .2 : .35);
    if (!this.still) this.clock += dt; this.bead = (this.clock * (s.bead || .4) * .55) % 1;
    this.histAt = (this.histAt || 0) + dt; if (this.histAt > .09) { this.histAt = 0; if (s.amp) { this.hist.copyWithin(1, 0); this.hist[0] = .12 + 1.15 * this.level; } else for (let i = 23; i >= 0; i--) this.hist[i] = go(this.hist[i], n.lens * (1 - i / 34), .45); }
    const a = performance.now(); this.draw(); this.cost = this.cost * .9 + (performance.now() - a) * .1; this.fps = this.fps * .9 + .1 / dt;
    const live = s.live && !this.still && !(s.once && t - this.stateAt > s.once * 2) || (this.still && s.amp && lvl > 0);
    if (!live && moving < .004 && this.level < .01) { if (++this.settled > 3) { this.fps = 0; this.onrest?.(); return; } }
    this.frame = requestAnimationFrame(x => this.tick(x));
  }
  draw() {
    const gl = this.gl, c = this.canvas, dpr = Math.min(devicePixelRatio, this.saver ? 1 : 1.75), w = Math.max(2, c.clientWidth * dpr | 0), h = Math.max(2, c.clientHeight * dpr | 0), n = this.now, L = this.layout, d = this.design;
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const s_ = STATES[this.state], H = this.hist; this.soft = H.map((x, i) => (H[Math.max(0, i - 1)] + 2 * x + H[Math.min(23, i + 1)]) / 4);
    const view = [w / h, 1], centre = [(L.x * 2 - 1) * view[0], 1 - L.y * 2], scale = L.r * 2, t = this.clock, sway = this.still ? .35 : 1;
    const rot = (x, y) => { const cx = Math.cos(x), sx = Math.sin(x), cy = Math.cos(y), sy = Math.sin(y); return [cy, sx * sy, -cx * sy, 0, cx, sx, sy, -sx * cy, cx * cy]; };
    const pose = d === 'vaasal' ? rot(.10 + .05 * Math.sin(t * .5) * sway, .13 * Math.sin(t * .33 + .2) * sway) : d === 'izhai' ? rot(-.10, L.chain ? .0 : .2 * Math.sin(t * .4)) : rot(.14 + .08 * Math.sin(t * .4) * sway, .42 * Math.sin(t * .27 + .25) * sway);
    const use = (p, extra) => { const { u } = p; gl.useProgram(p.p); const all = { uView: view, uCenter: centre, uScale: scale, uWrap: d === 'izhai' ? 0 : 1, uSquash: n.size, uTime: t, uLevel: this.level, uAmp: n.amp, uPhase: s_.amp ? Math.min(1, this.histAt / .09) : 1, uGapAt: .86, uHist: this.soft, uA: n.a, uB: n.b, ...extra }; for (const k in all) { const v = all[k], l = u[k]; if (l === undefined) continue; if (k === 'uRot') gl.uniformMatrix3fv(l, false, v); else if (k === 'uHist' || k === 'uW') gl.uniform1fv(l, v); else if (Array.isArray(v)) gl['uniform' + v.length + 'fv'](l, v); else gl.uniform1f(l, v); } };
    const paint = (g, mode = gl.TRIANGLE_STRIP) => { gl.bindVertexArray(g.a); gl.drawArrays(mode, 0, g.n); };
    const px = 2 / h, wide = Math.max(scale * .062, 2.1 * px * dpr), thread = { uWidth: wide, uDraw: n.draw, uGap: n.gap, uBead: this.bead, uBeadOn: n.beadOn, uAlpha: 1, uSide: 0, uRough: 0, uTubes: 1, uReach: 12, uCase: [.035, .05, .098], uRot: pose };
    const dots = (k = 1, size = scale * .24) => DOTS.forEach((p, i) => { use(this.P.dot, { uRot: pose, uDot: [p[0], p[1], 0, 0], uSize: size * (n.size * .5 + .5), uAlpha: k, uLit: n.lit[i], uA: n.b }); paint(this.G.quad); });
    gl.disable(gl.DEPTH_TEST);
    if (d === 'vaasal') {
      if (L.floor && !this.saver) { // the kolam on the ground, in rice flour, and the orb's light on it
        const fy = [centre[0], centre[1] - scale * 1.30]; use(this.P.thread, { ...thread, uWrap: 0, uCenter: fy, uScale: scale * 1.4, uRot: rot(-1.36, 0), uWidth: scale * .05, uRough: 1, uTubes: 0, uAlpha: .30 + .25 * n.glow, uAmp: 0, uBeadOn: n.beadOn * .5, uA: n.a.map(x => x * .5 + .42), uB: n.b.map(x => x * .5 + .42), uSquash: 1 }); paint(this.G.closed);
        for (const p of DOTS) { use(this.P.dot, { uWrap: 0, uCenter: fy, uScale: scale * 1.4, uRot: rot(-1.36, 0), uSquash: 1, uAmp: 0, uDot: [p[0], p[1], 0, 0], uSize: scale * .16, uAlpha: .55, uLit: .4, uA: [.86, .88, .95] }); paint(this.G.quad); }
      }
      use(this.P.ball, { uFront: 0, uGlass: 1, uGlow: n.glow }); paint(this.G.quad);
      gl.enable(gl.DEPTH_TEST); gl.clear(gl.DEPTH_BUFFER_BIT);
      use(this.P.thread, { ...thread, uSide: -1, uAlpha: .5 }); paint(this.G.closed); use(this.P.thread, { ...thread, uSide: 1 }); paint(this.G.closed); gl.disable(gl.DEPTH_TEST); dots();
      use(this.P.ball, { uFront: 1, uGlass: 1, uGlow: n.glow }); paint(this.G.quad);
    } else if (d === 'izhai') {
      const chain = L.chain && n.size > .9 && this.state !== 'paused'; gl.enable(gl.DEPTH_TEST);
      use(this.P.thread, { ...thread, uWidth: wide * .82, uReach: L.chain || 6, uCase: L.ground || [.035, .05, .098], ...(chain ? { uGapAt: .512, uGap: Math.max(n.gap * .22, s_ === STATES.error ? .022 : 0), uDraw: s_ === STATES.error ? 1 : n.draw } : {}) }); paint(chain ? this.G.open : this.G.closed); gl.disable(gl.DEPTH_TEST); dots(1, scale * .24);
      if (chain || L.chain) for (let i = 1; i < 21; i++) { const far = STEP * i / (L.chain || 6); if (far > 1) break; use(this.P.dot, { uRot: pose, uDot: [1 + STEP * i, 0, 0, 0], uSize: scale * .15, uAlpha: Math.max(0, .85 - far) * (.35 + .9 * Math.min(1, this.hist[i])), uLit: .5, uA: n.b }); paint(this.G.quad); }
    } else {
      use(this.P.grain, { uRot: pose, uW: n.w, uDraw: Math.max(n.draw, .001), uGap: n.gap, uPx: Math.max(1.5, scale * h * .0068), uAlpha: .5 + .32 * Math.min(1, n.size * n.size), uBead: this.bead, uBeadOn: n.beadOn }); gl.blendFunc(gl.ONE, gl.ONE); paint(this.G.grain, gl.POINTS); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      if (this.state === 'executing' || this.state === 'paused' || this.state === 'approval' || this.state === 'idle') dots(.9, scale * .20);
    }
    if (n.ring > .02) { use(this.P.thread, { ...thread, uWrap: 0, uSquash: 1, uScale: scale * .62, uRot: rot(0, 0), uGap: 0, uDraw: 1, uBeadOn: 0, uAmp: 0, uAlpha: n.ring, uWidth: wide * .8 }); paint(this.G.ring); }
  }
}
// The same states as told by the design made of grains
const GRAINS = { activating: 'The grains gather into the kolam.', listening: 'The grains open into a ring that moves with your voice, only while you hold Talk.', thinking: 'Some of the grains circle while the kolam holds.', speaking: 'Grains lift off the kolam with Eva\'s voice. Stop ends it at once.', approval: 'The kolam is open until you decide in Eva\'s approval window.', completed: 'The kolam has closed.', error: 'Grains have scattered. Eva says what happened and what you can do.', paused: 'Only the dots stay lit. Nothing runs, and the microphone is closed.' };
window.GRAINS = GRAINS; window.Kolam = Kolam; window.STATES = STATES;
