// The five cores. Each has its own geometry and its own way of moving; they share only the renderer,
// the list of states and the springs that carry one state into the next.
'use strict';
// What each state asks of a core. drive: how fast parts turn. align: how far they line up.
// open: how far it opens. energy: light inside. voice: how much sound moves it. shut: closed round the emblem.
// calm: may stop drawing once settled.
const POSE = {
  idle:       { drive: .16, align: .25, open: .35, energy: .50, voice: 0,   shut: 0, slip: 0, depth: .45, rest: 9 },
  activating: { drive: .60, align: .60, open: .50, energy: .85, voice: 0,   shut: 0, slip: 0, depth: .50 },
  listening:  { drive: .05, align: 1,   open: .62, energy: .72, voice: 1,   shut: 0, slip: 0, depth: .10 },
  thinking:   { drive: 1,   align: 0,   open: .28, energy: .70, voice: 0,   shut: 0, slip: 0, depth: 1 },
  speaking:   { drive: .22, align: .55, open: .95, energy: 1,   voice: 1.1, shut: 0, slip: 0, depth: .60 },
  executing:  { drive: .40, align: .45, open: .45, energy: .68, voice: 0,   shut: 0, slip: 0, depth: .55 },
  approval:   { drive: 0,   align: 1,   open: .16, energy: .72, voice: 0,   shut: 0, slip: 0, depth: .15, rest: 2 },
  success:    { drive: .05, align: 1,   open: .70, energy: .95, voice: 0,   shut: 0, slip: 0, depth: .30, rest: 3 },
  error:      { drive: 0,   align: .5,  open: .30, energy: .42, voice: 0,   shut: 0, slip: 1, depth: .40, rest: 2 },
  paused:     { drive: 0,   align: .5,  open: .12, energy: .06, voice: 0,   shut: 0, slip: 0, depth: .20, rest: 2.5 },
  locked:     { drive: 0,   align: 1,   open: 0,   energy: .16, voice: 0,   shut: 1, slip: 0, depth: 0,   rest: 2.5 },
  lockdown:   { drive: 0,   align: 1,   open: 0,   energy: .10, voice: 0,   shut: 1, slip: 0, depth: 0,   rest: 2.5, bars: 1 },
};
const KEYS = ['drive', 'align', 'open', 'energy', 'voice', 'shut', 'slip', 'depth', 'bars', 'prog', 'job'];
class Spring { constructor(x) { this.x = x; this.v = 0; } to(g, dt, w = 6) { const f = 1 + 2 * dt * w, o = w * w, h = dt * o, q = 1 / (f + dt * h), x = (f * this.x + dt * this.v + dt * h * g) * q; this.v = (this.v + h * (g - this.x)) * q; this.x = x; return Math.abs(g - x) + Math.abs(this.v) * .15; } }
const settle = (a, step, k) => { const g = Math.round(a / step) * step; return a + (g - a) * k; };   // ease an angle to its nearest stop

const CONCEPTS = {
  reactor: {
    letter: 'A', name: 'Reactor', full: 'Holographic Reactor', idea: 'Every ring has a job: the outer one shows privacy, the plates show progress, the bars show the voice.',
    build(E) {
      const w = [54, 28, 44, 28, 54, 28, 44, 28], g = 6.5, D = Math.PI / 180; let a = 90; this.seg = w.map(x => { const s = a; a -= x + g; return { mid: (s - x / 2) * D, plate: E.arc(.795, .925, .034, .012, (s - x) * D, s * D), edge: E.arc(.846, .864, .006, .002, s * D, (s - x) * D, [4], 24) }; }); this.total = w.reduce((x, y) => x + y);
      this.w = w; this.bezel = [[8, 118], [128, 238], [248, 358]].map(([x, y]) => E.arc(1.02, 1.05, .022, .006, x * D, y * D, [4])); this.hair = E.arc(1.115, 1.119, .002, .0008, 0, TAU, [4]); this.jaw = [[-72, 72], [108, 252]].map(([x, y]) => E.arc(.46, .575, .062, .020, x * D, y * D)); this.jawLine = [[-60, 60], [120, 240]].map(([x, y]) => E.arc(.512, .522, .004, .0015, x * D, y * D, [4])); this.cup = E.arc(.375, .43, .05, .014); this.r = [0, 0, 0];
    },
    draw(E, s, V) {
      const { A, B, metal: M, dt } = s, k = V.align; this.r[0] += dt * V.drive * .22; this.r[1] -= dt * V.drive * .55; this.r[2] += dt * V.drive * .9; const q = clamp(k * k * dt * 2.2); this.r[0] = settle(this.r[0], TAU / 3, q); this.r[1] = settle(this.r[1], Math.PI, q); this.r[2] = settle(this.r[2], Math.PI, q);
      const G = M4.of(M4.rx(-.34 * (1 - V.shut) * (.45 + .55 * (1 - k)) + s.my), M4.ry(.42 * (1 - V.shut) * (.45 + .55 * (1 - k)) + s.mx)), z = V.depth * .34, shut = V.shut, slip = V.slip, bt = s.boot, on = (a, b) => smooth(a, b, bt), core = V.energy * on(.35, .6);
      E.frame.uCore = core * .55 * (1 - shut * .6); E.frame.uGroup = G;
      const lit = (m, mesh, o) => E.put('lit', mesh, { uM: m, uTint: M, uEmit: [0, 0, 0], uRough: .3, uAlpha: 1, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0, ...o });
      const b0 = on(.12, .34), s0 = lerp(1, .70, shut) * lerp(.2, 1, b0), R0 = M4.of(M4.move(0, 0, -z * .5), M4.rz(this.r[0] + (1 - b0) * 1.6), M4.size(s0));
      if (b0 > 0) for (const m of this.bezel) lit(R0, m, { uTint: mul3(M, .55), uRough: .42, uEmit: mul3(s.safe, .75 * (s.guard + .15)) });
      const b1 = on(.18, .42); let acc = 0; this.seg.forEach((p, i) => { const out = (V.open * .055 + (1 - b1) * .7) * (1 - shut) + slip * (i % 3 === 1 ? .10 : i % 4 === 2 ? -.05 : 0), sc = lerp(1, .70, shut), m = M4.of(M4.rz(this.r[1] * (1 - V.job) + slip * (i % 2 ? .06 : -.03)), M4.move(Math.cos(p.mid) * out, Math.sin(p.mid) * out, z * .15 + (i % 2 ? 1 : -1) * z * .10), M4.size(sc)); if (b1 <= .01) return; lit(m, p.plate, { uRough: .26, uBrush: .7, uTint: mul3(M, .85) }); const from = acc / this.total; acc += this.w[i]; const to = clamp((V.prog - from) / (this.w[i] / this.total)); lit(M4.mul(m, M4.move(0, 0, .036)), p.edge, { uEmit: mul3(V.job > .5 ? A : mix3(A, B, i % 2 ? .6 : .1), (V.job > .5 ? 2.4 : .55 + V.energy * .7) * b1 * (1 - shut * .8)), uTo: V.job > .5 ? to : 9, uTint: [0, 0, 0] }); });
      const b2 = on(.26, .5), js = lerp(1, .98, shut) * b2; if (b2 > .01) this.jaw.forEach((m, i) => { const mm = M4.of(M4.move(0, 0, z * .55), M4.rz(this.r[2] + (1 - b2) * -2), M4.move((i ? -1 : 1) * (.03 + V.open * .05) * (1 - shut) + slip * (i ? -.05 : .02), slip * (i ? .03 : 0), 0), M4.size(js)); lit(mm, m, { uRough: .2, uTint: M }); lit(M4.mul(mm, M4.move(0, 0, .063)), this.jawLine[i], { uTint: [0, 0, 0], uEmit: mul3(A, .9 * V.energy + .1) }); });
      lit(M4.of(M4.move(0, 0, -.02), M4.size(b2)), this.cup, { uRough: .35, uTint: mul3(M, .45) });
      E.light(true); E.put('disc', E.quad, { uM: M4.move(0, 0, -.05), uR: .385 * b2, uKind: 0, uAlpha: 1, uPower: core * (1 - shut * .75) + .02, uEmit: A });
      if (b0 > 0) { E.put('bars', E.bar, { uM: R0, uN: 180, uFrom: 0, uSpan: TAU, uR: 1.066, uLen: .042, uWide: .0042, uZ: 0, uMode: 0, uEmit: mix3(M, A, .5), uAlpha: .55 * b0 }, 180); lit(R0, this.hair, { uTint: [0, 0, 0], uEmit: mul3(A, .22 * b0), uAlpha: .0 }); }
      const v = V.voice * (1 - shut); E.put('bars', E.bar, { uM: M4.move(0, 0, z * .3), uN: 120, uFrom: Math.PI / 2, uSpan: TAU, uPhase: 0, uR: .615, uLen: (.045 + .19 * v) * b1 * (1 - shut), uWide: .0105, uZ: 0, uMode: 1, uEmit: s.light ? mul3(A, .8) : mul3(mix3(A, [1, 1, 1], .12), .4 + 1.3 * v), uAlpha: s.light ? .95 : .35 + .6 * clamp(v) }, 120); E.light(false);
      s.emblem(M4.of(M4.move(0, 0, .07 + z * .30), M4.size(lerp(.225, .34, shut) * on(.5, .72))), { uRough: .22, uTint: mul3(mix3(M, [1, 1, 1], .5), 1.75), uEmit: mul3(A, .5 + V.energy * .8) });
    },
  },
  gyro: {
    letter: 'B', name: 'Gyroscope', full: 'Quantum Gyroscope', idea: 'Three rings hang inside one another on real pivots. They line up to listen and swing wide to speak.',
    build(E) { this.R = [1.0, .835, .675].map((r, i) => ({ r, band: E.arc(r - .052, r, .056 - i * .004, .013), rail: E.arc(r - .001, r + .004, .008, .002, 0, TAU, [2]), front: E.arc(r - .031, r - .021, .0575 - i * .004, .001, 0, TAU, [0, 4]), inner: E.arc(r - .056, r - .051, .010, .002, 0, TAU, [6]) })); this.pin = E.arc(.0005, .026, .062, .008, 0, TAU, [], 24); this.cap = E.arc(.0005, .013, .006, .002, 0, TAU, [4], 24); this.gem = E.crystal(.20, .30, .18, 6); this.wick = E.crystal(.085, .15, .2, 6); this.a = [.7, .9, .5]; },
    draw(E, s, V) {
      const { A, B, metal: M, dt } = s, sp = [.42, .61, .83], q = clamp(V.align * V.align * dt * 2.6); this.a = this.a.map((a, i) => settle(a + dt * V.drive * sp[i], Math.PI, q)); const shut = V.shut, bt = s.boot, un = smooth(.14, .55, bt), G = M4.of(M4.rx(.16 * (1 - shut) * (1 - V.align * .6) + s.my), M4.ry(.3 * (1 - shut) * (1 - V.align * .7) + s.mx)), core = V.energy * smooth(.4, .65, bt);
      E.frame.uGroup = G; E.frame.uCore = core * .5; const lit = (m, mesh, o) => E.put('lit', mesh, { uM: m, uTint: M, uEmit: [0, 0, 0], uRough: .2, uAlpha: 1, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0, ...o });
      let m = M4.id(); this.R.forEach((g, i) => { const flat = (1 - un) * Math.PI / 2 * (i % 2 ? 1 : 1), ang = this.a[i] + V.slip * [.0, .38, -.55][i]; m = M4.mul(m, i % 2 ? M4.ry(ang * un) : M4.rx(ang * un + (i ? 0 : flat))); const grow = lerp(1 + (V.open - .35) * .10 * (i + .3) + V.voice * s.level * .05 * (3 - i), [.62, .60, .575][i] / g.r, shut) * lerp(.3, 1, smooth(.05, .4, bt)), mm = M4.mul(m, M4.size(grow, grow, 1)); lit(mm, g.band, { uTint: mix3(M, i === 1 ? mix3(M, B, .4) : M, .8), uRough: .16 + i * .05 }); const job = V.job > .5 && i === 0; lit(M4.mul(mm, M4.rz(Math.PI / 2)), g.rail, { uTint: [0, 0, 0], uEmit: mul3(job ? A : mix3(A, B, i * .4), (.35 + V.energy * 1.1) * (1 - shut * .6) * (job ? 1.6 : 1)), uTo: job ? V.prog : 9 }); lit(M4.mul(mm, M4.rz(Math.PI / 2)), g.front, { uTint: [0, 0, 0], uEmit: mul3(job ? A : mix3(A, B, i * .3), (.45 + V.energy * 1.2) * (1 - shut * .5)), uTo: job ? V.prog : 9 }); lit(mm, g.inner, { uTint: [0, 0, 0], uEmit: mul3(mix3(A, B, i * .4), .5 + V.energy * .8) });
        for (const d of [-1, 1]) { const next = i % 2 ? M4.move(d * (g.r * grow - .105), 0, 0) : M4.move(0, d * (g.r * grow - .105), 0), turn = i % 2 ? M4.ry(Math.PI / 2) : M4.rx(Math.PI / 2); if (i < 2 && shut < .5) lit(M4.of(m, next, turn, M4.size(1, 1, 1.25)), this.pin, { uRough: .3, uTint: mul3(M, .8) }); } });
      const C = M4.of(M4.ry(s.t * .35 * (1 - shut)), M4.size(smooth(.38, .62, bt) * lerp(1 + V.voice * s.level * .22, .001, smooth(.2, .8, shut)))); lit(C, this.wick, { uTint: [.1, .1, .1], uEmit: mul3(mix3(A, [1, 1, 1], .55), .15 + core * 1.9) }); E.light(true);
      E.put('field', E.line, { uM: M4.of(M4.ry(s.t * .06)), uN: 26, uR: lerp(.50 + V.open * .13, .2, shut) * un, uWide: .010, uAmp: V.voice, uEmit: mix3(A, B, .25), uAlpha: (.10 + V.energy * .34) * (1 - shut) }, 26);
      E.put('disc', E.quad, { uM: M4.size(.62, .62, 1), uR: 1, uKind: 1, uAlpha: 1, uEmit: mul3(A, core * .85 * (1 - shut * .8)) }); E.put('disc', E.quad, { uM: M4.size(.60, .42, 1), uR: smooth(.38, .62, bt), uKind: 2, uAlpha: 1 - shut, uEmit: mul3(mix3(A, [1, 1, 1], .4), core * .8) }); lit(C, this.gem, { uGlass: 1, uAlpha: .4, uTint: mix3(M, A, .3), uRough: .05 }); E.light(false);
      const e = smooth(.35, .95, shut); if (e > .01) s.emblem(M4.size(.40 * e), { uRough: .22, uTint: mix3(M, [1, 1, 1], .2), uEmit: mul3(A, .5 + V.energy) });
    },
  },
  helix: {
    letter: 'C', name: 'Helix', full: 'Neural Helix', idea: 'Three bands wound round one line. The line bends into a ring to listen and runs straight to speak.',
    build() { this.bend = new Spring(.0); this.tw = new Spring(1.5); this.rad = new Spring(.2); this.fold = new Spring(0); this.sh = 0; this.fl = 0; this.turn = new Spring(0); this.w = new Spring(.1); },
    draw(E, s, V, name) {
      const { A, B, metal: M, dt } = s, T = { idle: [.0, 1.25, .23, 0, .105], activating: [0, 1.6, .2, 0, .1], listening: [1, 3, .125, 0, .085], thinking: [1, 4, .20, .75, .09], speaking: [0, 1.75, .25, .1, .115], executing: [1, 4, .10, 0, .075], approval: [.72, 2, .10, 0, .10], success: [1, 3, .15, 0, .1], error: [.34, 1.1, .30, .8, .08], paused: [0, .25, .10, 0, .10], locked: [1, 3, .055, 0, .06], lockdown: [1, 2, .035, 0, .05] }[name], n = s.steady ? 1 : dt;
      let move = 0; [this.bend, this.tw, this.rad, this.fold, this.w].forEach((p, i) => move = Math.max(move, p.to(T[i], n, 3.4))); s.busy(move); this.sh += dt * (V.drive * 1.3 + V.voice * .5); this.fl += dt * (.10 + V.drive * .5 + V.voice * .3); const bt = s.boot, b = this.bend.x, un = smooth(.15, .6, bt), think = name === 'thinking' ? s.t * .5 : 0; this.turn.to(think ? 1 : 0, n, 2);
      E.frame.uGroup = M4.of(M4.rx(lerp(.16, -.42, b) * (1 - V.shut) + s.my), M4.ry(lerp(-.38, .40, b) * (1 - V.shut) * (1 - V.align * .4) + s.mx + this.turn.x * Math.sin(s.t * .45) * .6)); E.frame.uCore = V.energy * .28;
      const len = lerp(2.75, lerp(4.75, 2.65, V.shut), b);
      E.put('ribbon', E.ribbon, { uM: M4.id(), uN: 3, uBend: b, uTwist: this.tw.x, uRad: this.rad.x * un, uWide: this.w.x * lerp(.05, 1, un), uLenR: len * smooth(0, .3, bt), uAmp: V.voice, uShift: this.sh, uTaper: smooth(.75, 1, b), uFold: this.fold.x, uTint: mul3(M, .8), uEmit: mul3(mix3(A, [1, 1, 1], .1), (.35 + V.energy * 1.25) * (1 - V.shut * .5)), uFlow: this.fl, uFlowOn: V.job > .5 ? 0 : .35 + V.energy * .6, uTo: V.job > .5 ? V.prog : 9, uClosed: smooth(.96, 1, b) }, 3);
      E.light(true); E.put('disc', E.quad, { uM: M4.of(M4.move(0, 0, -.25), M4.size(lerp(1.3, .8, b), lerp(.42, .8, b), 1)), uR: 1, uKind: 1, uAlpha: 1, uEmit: mul3(mix3(A, B, .5), .12 * V.energy) }); E.light(false);
      const e = smooth(.70, .98, b) * (1 - .0); if (e > .02) s.emblem(M4.of(M4.move(0, 0, .02), M4.size(lerp(.23, .27, V.shut) * e)), { uRough: .2, uTint: mix3(M, [1, 1, 1], .2), uEmit: mul3(A, .4 + V.energy * .7) });
    },
  },
  iris: {
    letter: 'D', name: 'Iris', full: 'Holographic Iris', idea: 'Seven machined blades open onto a deep lit shaft. How far they open is how much EVA is taking in.',
    build(E) {
      this.n = 7; const pts = []; for (let i = 0; i <= 14; i++) { const a = lerp(-1.30, .92, i / 14); pts.push([Math.cos(a) * 1.02 * (i > 11 ? 1 : 1), Math.sin(a) * 1.02]); } const inner = [[0, .80], [0, -.98]]; const pieces = []; for (let i = 0; i < 14; i++) { const y0 = lerp(-.98, .80, i / 14), y1 = lerp(-.98, .80, (i + 1) / 14); pieces.push([[0, y0], pts[i], pts[i + 1], [0, y1]]); }
      this.blade = E.plate(pieces, .006, .008); this.lip = E.plate([[[-.002, -.98], [.012, -.98], [.012, .80], [-.002, .80]]], .0075, .002, true); this.rib = E.plate([[[.16, -.62], [.168, -.62], [.168, .55], [.16, .55]]], .0095, .002); const D = Math.PI / 180;
      this.house = E.arc(.885, 1.0, .075, .020); this.rim = E.arc(1.03, 1.065, .03, .008); this.lug = Array.from({ length: 7 }, (_, i) => E.arc(1.0, 1.06, .055, .012, (i * 360 / 7 - 7) * D, (i * 360 / 7 + 7) * D)); this.line = E.arc(.935, .943, .004, .0015, 0, TAU, [4]); this.ring = E.arc(.955, 1, .02, .008, 0, TAU, [6, 5]); this.ap = new Spring(.3); this.turn = 0;
    },
    draw(E, s, V, name) {
      const { A, B, metal: M, dt } = s, goal = { idle: .36, activating: .5, listening: .60, thinking: .20, speaking: .50, executing: .40, approval: .15, success: .62, error: .24, paused: .06, locked: 0, lockdown: 0 }[name] + V.voice * s.level * .10; s.busy(this.ap.to(goal * smooth(.22, .75, s.boot), s.steady ? 1 : dt, 7)); const ap = Math.max(0, this.ap.x); this.turn = settle(this.turn + dt * V.drive * .25, TAU / 7, clamp(V.align * dt * 2)); const b0 = smooth(.08, .34, s.boot), G = M4.of(M4.rx(-.30 * (1 - V.align * .55) * (1 - V.shut) + s.my), M4.ry(.36 * (1 - V.align * .55) * (1 - V.shut) + s.mx));
      E.frame.uGroup = G; E.frame.uCore = V.energy * .12; const lit = (m, mesh, o) => E.put('lit', mesh, { uM: m, uTint: M, uEmit: [0, 0, 0], uRough: .3, uAlpha: 1, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0, ...o }), grow = M4.size(lerp(.3, 1, b0), lerp(.02, 1, b0), 1);
      lit(grow, this.house, { uRough: .32, uBrush: .8, uTint: mul3(M, .7) }); lit(grow, this.rim, { uRough: .2, uTint: mul3(M, .5) }); this.lug.forEach(l => lit(grow, l, { uRough: .25, uTint: mul3(M, .85) })); lit(M4.of(grow, M4.move(0, 0, .076), M4.rz(Math.PI / 2), M4.size(-1, 1, 1)), this.line, { uTint: [0, 0, 0], uEmit: mul3(A, .25 + V.energy * 1.3), uTo: V.job > .5 ? V.prog : 9 });
      if (b0 > .98 && ap > .004) for (let i = 0; i < 7; i++) { const z = -.14 - i * .115, b = s.bands[2 + i * 4] * V.voice, r = lerp(.84, .40, i / 6) * (1 + .10 * b * (i % 2 ? 1 : -1)); lit(M4.of(M4.move(0, 0, z), M4.rz(this.turn * (i % 2 ? 1 : -1)), M4.size(r)), this.ring, { uRough: .4, uTint: mul3(M, .4), uEmit: mul3(mix3(A, B, i / 6), (.10 + V.energy * .55 + b * 1.8)) }); }
      for (let i = 0; i < 7; i++) { const slip = V.slip * (i === 2 ? .16 : i === 5 ? -.05 : 0), m = M4.of(M4.move(0, 0, .012), grow, M4.rz(TAU * i / 7 + (1 - ap) * .9 + this.turn), M4.move(ap * .84 + slip, 0, 0), M4.rx(-.085)); lit(m, this.blade, { uRough: .27, uBrush: 0, uClip: .90, uTint: mix3(mul3(M, .85), M, (i % 2) * .5) }); lit(M4.mul(m, M4.move(0, 0, .001)), this.lip, { uClip: .885, uTint: M, uRough: .15, uEmit: mul3(A, .10 + V.energy * .55) }); lit(m, this.rib, { uClip: .87, uTint: mul3(M, .3), uRough: .5 }); }
      E.light(true); if (ap > .004) { E.put('disc', E.quad, { uM: M4.move(0, 0, -.92), uR: .48, uKind: 0, uAlpha: 1, uPower: V.energy * .9, uEmit: A }); E.put('disc', E.quad, { uM: M4.move(0, 0, -.10), uR: ap * 1.2 + .06, uKind: 1, uAlpha: 1, uEmit: mul3(A, .16 * V.energy) }); } E.put('bars', E.bar, { uM: grow, uN: 140, uFrom: 0, uSpan: TAU, uR: 1.085, uLen: .035, uWide: .004, uZ: 0, uMode: 0, uEmit: mix3(M, A, .5), uAlpha: .45 * b0 }, 140); E.light(false);
      const inside = (1 - V.shut) * smooth(.25, .45, ap) * smooth(.6, .85, s.boot); if (inside > .02) s.emblem(M4.of(M4.move(0, 0, -.42), M4.size(.22 * inside)), { uRough: .2, uTint: mul3(mix3(M, [1, 1, 1], .5), 1.8), uEmit: mul3(A, .9 * V.energy) }); const e = smooth(.5, 1, V.shut); if (e > .01) s.emblem(M4.of(M4.move(0, 0, .12), M4.size(.33 * e)), { uRough: .2, uTint: mix3(M, [1, 1, 1], .2), uEmit: mul3(A, .6 + V.energy) });
    },
  },
  morph: {
    letter: 'E', name: 'Adaptive', full: 'Adaptive Intelligence Core', idea: 'One solid that changes shape. A sphere at rest, a dish to listen, a twisted block to think.',
    build(E) { this.p = {}; this.shape = { uP: 2, uTwist: 0, uWave: 0, uSlice: 0, uFlat: 0, uDish: 0, uFluid: 0, uBreak: 0 }; for (const k in this.shape) this.p[k] = new Spring(this.shape[k]); this.r = [.3, .4]; this.fl = 0; this.ring = E.arc(1.085, 1.10, .010, .003, 0, TAU, [2, 4]); this.foot = E.arc(1.05, 1.13, .02, .008); },
    draw(E, s, V, name) {
      const { A, B, metal: M, dt } = s, T = { idle: { uFluid: .35 }, activating: { uP: 2.4, uFluid: .3 }, listening: { uDish: 1, uFluid: .1 }, thinking: { uP: 5, uTwist: 1, uFluid: .25 }, speaking: { uP: 2.1, uWave: 1, uFluid: .35 }, executing: { uP: 7, uSlice: 1 }, approval: { uP: 8 }, success: { uP: 2 }, error: { uP: 1.25, uBreak: 1.6 }, paused: { uFlat: 1 }, locked: { uP: 7 }, lockdown: { uP: 8 } }[name]; let move = 0; for (const k in this.p) move = Math.max(move, this.p[k].to(T[k] ?? this.shape[k], s.steady ? 1 : dt, 4) * (k === 'uP' ? .3 : 1)); s.busy(move);
      this.fl += dt * (.25 + V.drive * 1.6 + V.voice * .8); this.r[0] += dt * V.drive * .45; const face = clamp(V.align * V.align * dt * 2.5); this.r[0] = settle(this.r[0], TAU / 4 * (name === 'listening' ? 4 : 1), face); const bt = s.boot, un = smooth(.15, .6, bt), k = 1 - V.align * .7;
      E.frame.uGroup = M4.of(M4.rx(lerp(.34, .0, V.shut) * (.35 + k) + s.my), M4.ry(s.mx)); E.frame.uCore = 0; const sh = {}; for (const k in this.p) sh[k] = this.p[k].x; const sc = lerp(1, .80, V.shut) * lerp(.55, 1, un); const lit = (m, mesh, o) => E.put('lit', mesh, { uM: m, uTint: M, uEmit: [0, 0, 0], uRough: .3, uAlpha: 1, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0, ...o });
      E.put('morph', s.fine ? (E.fine ||= E.sphere(6)) : E.ball, { uM: M4.of(M4.ry(this.r[0] + (name === 'approval' || V.shut > .5 ? 0 : .0)), M4.size(sc, sc * lerp(.02, 1, un), sc)), ...sh, uTint: mix3(mul3(M, .62), A, .06), uEmit: mul3(mix3(A, [1, 1, 1], .1), (.15 + V.energy * 1.4) * (1 - V.shut * .8)), uLines: 1, uFlow: this.fl, uTo: V.job > .5 ? V.prog : 9 });
      const flat = M4.of(M4.move(0, lerp(-.0, 0, V.shut), 0), M4.rx(-Math.PI / 2 * (1 - V.shut) + .0), M4.rz(Math.PI / 2), M4.size(lerp(1.04, .92, V.shut) * smooth(.05, .3, bt))); lit(flat, this.ring, { uTint: mul3(M, .5), uEmit: mul3(A, .25 + V.energy * .9), uTo: V.job > .5 ? V.prog : 9 });
      E.light(true); E.put('disc', E.quad, { uM: M4.of(M4.move(0, -1.0, 0), M4.rx(-Math.PI / 2)), uR: .95, uKind: 1, uAlpha: 1, uEmit: mul3(A, .16 * V.energy) }); E.light(false);
      const e = smooth(.4, 1, V.shut); if (e > .01) s.emblem(M4.of(M4.move(0, 0, .70), M4.size(.30 * e)), { uRough: .2, uTint: mix3(M, [1, 1, 1], .2), uEmit: mul3(A, .6 + V.energy) });
    },
  },
};

class Core {
  constructor(E, id, logo) { this.E = E; this.id = id; this.c = Object.create(CONCEPTS[id]); this.c.build(E); this.V = {}; for (const k of KEYS) this.V[k] = new Spring(POSE.idle[k] || 0); this.name = 'idle'; this.t = 3; this.boot = 1; this.bootLen = 0; this.level = 0; this.bands = new Float32Array(32); this.a = null; this.since = 0; this.setLogo(logo); this.mx = new Spring(0); this.my = new Spring(0); this.aim = [0, 0]; this.moving = 1; this.pulse = 0; this.progress = 0; }
  setLogo(id) { const key = 'emblem-' + id; this.mark = this.E[key] ||= this.E.plate(EVALOGO.LOGOS[id].mesh.map(p => p.map(([x, y]) => [(x - 32) / 32, (32 - y) / 32])), .11, .040, true); }
  set(name) { if (name !== this.name) { this.name = name; this.since = 0; if (name === 'success') this.pulse = 1; } this.moving = 1; }
  start(seconds) { this.boot = 0; this.bootLen = seconds; this.moving = 1; }
  // Returns true while there is still something to draw
  step(dt, o) {
    const E = this.E, P = POSE[this.name], th = o.theme, col = th.gl, steady = o.still; this.since += dt; if (steady) { this.boot = 1; } else if (this.boot < 1) this.boot = Math.min(1, this.boot + dt / this.bootLen);
    const calm = P.rest && !o.voice ? 1 - smooth(P.rest * .5, P.rest, this.since) : 1, d = steady ? 0 : dt * o.speed; this.t += d * (P.drive || P.voice ? calm : 0);
    let move = 0; for (const k of KEYS) { let g = P[k] || 0; if (k === 'prog') g = this.progress; if (k === 'job') g = this.name === 'executing' ? 1 : 0; if (k === 'drive') g *= calm; move = Math.max(move, this.V[k].to(g, steady ? 1 : dt * o.speed, k === 'shut' ? 7 : k === 'prog' ? 8 : 4.2)); }
    const S = { listening: [col.a, col.b], thinking: [col.think, col.think2], success: [col.ok, col.a], error: [col.err, col.err2], approval: [col.warn, col.warn2], paused: [col.rest, col.rest], locked: [col.rest, col.a], lockdown: [col.err, col.rest] }[this.name] || [col.a, col.b], ck = steady ? 1 : 1 - Math.exp(-dt * 5); this.a = this.a ? mix3(this.a, S[0], ck) : S[0]; this.b = this.b ? mix3(this.b, S[1], ck) : S[1]; for (let i = 0; i < 3; i++) move = Math.max(move, Math.abs(this.a[i] - S[0][i]));
    const lv = o.sound(this.bands, dt) * (P.voice ? 1 : 0); this.level += (lv - this.level) * (steady ? 1 : 1 - Math.exp(-dt * 16)); if (!P.voice) for (let i = 0; i < 32; i++) this.bands[i] *= .9; move = Math.max(move, this.level * .5);
    for (const [p, g] of [[this.mx, this.aim[0]], [this.my, this.aim[1]]]) move = Math.max(move, p.to(steady ? 0 : g, dt, 5)); this.pulse = Math.max(0, this.pulse - dt * 1.1);
    const V = {}; for (const k of KEYS) V[k] = this.V[k].x; V.energy *= 1 + .5 * Math.sin(Math.PI * this.pulse) * (this.pulse > 0); const boost = this.boot < 1 ? 1 + 1.2 * Math.exp(-Math.pow((this.boot - .66) * 11, 2)) : 1; V.energy *= boost;
    const s = { t: this.t, dt: d * calm, A: this.a, B: this.b, metal: col.metal, safe: this.name === 'error' || this.name === 'approval' || SHUTS.includes(this.name) ? this.a : col.safe || this.a, guard: V.energy, level: this.level, bands: this.bands, boot: this.boot, mx: this.mx.x, my: this.my.x, steady, light: th.light, fine: o.quality === QUALITY.high, busy: m => { move = Math.max(move, m); }, emblem: (m, u) => E.put('lit', this.mark, { uM: m, uAlpha: 1, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0, ...u }) };
    E.begin(o.size, o.quality, { uTime: this.t, uLevel: this.level, uBands: this.bands, uA: this.a, uB: this.b, uKey: col.key, uLight: th.light ? 1 : 0, uCore: 0, uGroup: M4.id(), uM: M4.id() }); this.c.draw(E, s, V, this.name);
    if (this.boot < .5) { E.frame.uGroup = M4.id(); E.light(true); E.put('disc', E.quad, { uM: M4.size(1.45 * smooth(0, .16, this.boot), .5, 1), uR: 1, uKind: 2, uAlpha: 1 - smooth(.2, .46, this.boot), uEmit: mul3(mix3(this.a, [1, 1, 1], .5), 2.6) }); E.light(false); }
    if (this.boot < 1 || this.pulse > 0) { const w = this.boot < 1 ? smooth(.62, .98, this.boot) : 1 - this.pulse, k = this.boot < 1 ? 1 - smooth(.66, 1, this.boot) : this.pulse * this.pulse; if (w > 0) { this.wave ||= E.arc(.992, 1, .002, .0005, 0, TAU, [4]); E.frame.uGroup = M4.id(); E.light(true); E.put('lit', this.wave, { uM: M4.of(M4.move(0, 0, .2), M4.size(.35 + w * 1.0)), uTint: [0, 0, 0], uEmit: mul3(this.a, 2.2 * k), uRough: 1, uAlpha: 0.0, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0 }); E.light(false); } }
    if (V.bars > .01) { this.guard ||= [E.arc(1.12, 1.17, .02, .006), E.arc(1.21, 1.225, .01, .003)]; E.frame.uGroup = M4.id(); this.guard.forEach(g => E.put('lit', g, { uM: M4.size(lerp(1.12, .84, V.bars)), uTint: mul3(col.metal, .5), uEmit: [0, 0, 0], uRough: .4, uAlpha: V.bars, uClip: 9, uTo: 9, uBrush: 0, uGlass: 0 })); }
    E.end(o.glow * th.glow, th.light ? 1 : 0, this.a); this.moving = steady ? 0 : Math.max(move, this.boot < 1 ? 1 : 0, this.pulse, P.rest ? (calm > .002 ? 1 : 0) : 1); return this.moving > .004;
  }
}
const SHUTS = ['paused', 'locked', 'lockdown'];
