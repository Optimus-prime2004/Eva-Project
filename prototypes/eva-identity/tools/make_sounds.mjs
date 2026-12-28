// EVA's sounds, computed from nothing: no samples, no recordings, no libraries.
// The motif spells the name: E, its fifth (V), then A. Every sound is a piece of it.
import fs from 'node:fs'; import path from 'node:path';
const SR = 32000, out = path.resolve(import.meta.dirname, '../audio'), hz = n => 440 * 2 ** ((n - 69) / 12), E4 = 64, B4 = 71, A4 = 69, E5 = 76, A5 = 81, B5 = 83, E6 = 88;
let seed = 11; const rnd = () => (seed = (seed * 48271) % 2147483647) / 1073741823.5 - 1;
class Mix {
  constructor(sec) { this.n = Math.ceil(sec * SR); this.l = new Float64Array(this.n); this.r = new Float64Array(this.n); this.sl = new Float64Array(this.n); this.sr = new Float64Array(this.n); }
  add(at, len, fn, g = 1, pan = 0, wet = .3) { const a = Math.floor(at * SR), L = Math.cos((pan + 1) * Math.PI / 4) * g, R = Math.sin((pan + 1) * Math.PI / 4) * g; for (let i = 0; i < len * SR && a + i < this.n; i++) { const x = fn(i / SR); this.l[a + i] += x * L; this.r[a + i] += x * R; this.sl[a + i] += x * L * wet; this.sr[a + i] += x * R * wet; } return this; }
  room(size, damp) { // eight delays feeding back through soft filters, then two smoothers a side
    for (const [src, dst, off] of [[this.sl, this.l, 0], [this.sr, this.r, 23]]) { const sum = new Float64Array(this.n); for (const d of [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617]) { const b = new Float64Array(Math.round((d + off) * SR / 44100 * 1.3)); let p = 0, f = 0; for (let i = 0; i < this.n; i++) { const y = b[p]; f = y * (1 - damp) + f * damp; b[p] = src[i] + f * size; p = (p + 1) % b.length; sum[i] += y / 8; } }
      for (const d of [556, 225]) { const b = new Float64Array(Math.round((d + off) * SR / 44100)); let p = 0; for (let i = 0; i < this.n; i++) { const y = b[p], x = sum[i]; b[p] = x + y * .5; sum[i] = y - x * .5; p = (p + 1) % b.length; } } for (let i = 0; i < this.n; i++) dst[i] += sum[i]; } return this; }
  save(file, peak) { let m = 0; for (let i = 0; i < this.n; i++) { const f = Math.min(1, (this.n - i) / (SR * .12)) ** 2 * Math.min(1, i / (SR * .0015)); this.l[i] = Math.tanh(this.l[i] * f); this.r[i] = Math.tanh(this.r[i] * f); m = Math.max(m, Math.abs(this.l[i]), Math.abs(this.r[i])); } const b = Buffer.alloc(44 + this.n * 4); b.write('RIFF', 0); b.writeUInt32LE(36 + this.n * 4, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(2, 22); b.writeUInt32LE(SR, 24); b.writeUInt32LE(SR * 4, 28); b.writeUInt16LE(4, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(this.n * 4, 40); const g = peak / m * 32767; for (let i = 0; i < this.n; i++) { b.writeInt16LE(Math.round(this.l[i] * g), 44 + i * 4); b.writeInt16LE(Math.round(this.r[i] * g), 46 + i * 4); } fs.writeFileSync(file, b); return this.n / SR; }
}
const S = Math.sin, W = 2 * Math.PI, env = (t, a, d) => (t < a ? S(t / a * Math.PI / 2) ** 2 : 1) * Math.exp(-Math.max(0, t - a) / d);
// Voices: glass (two sines that shimmer), pure (one soft sine), wood (a struck bar), air (filtered noise), deep (a low swell)
const glass = (n, d = .5, a = .006) => { const f = hz(n); return t => env(t, a, d) * (S(W * f * t + 1.1 * Math.exp(-t / (d * .35)) * S(W * f * 2.76 * t)) * .6 + S(W * f * 1.003 * t) * .3 + S(W * f * 2 * t) * .10 * Math.exp(-t / (d * .4))); };
const pad = (n, len) => { const f = hz(n); return t => S(Math.PI * Math.min(1, t / len)) ** 1.6 * (S(W * f * t) + .6 * S(W * f * 1.004 * t + 1) + .3 * S(W * f * .5 * t)) * .4; };
const pure = (n, d = .16, a = .008) => { const f = hz(n); return t => env(t, a, d) * (S(W * f * t) + .06 * S(W * 2 * f * t)); };
const wood = (n, d = .20) => { const f = hz(n); return t => env(t, .002, d) * (S(W * f * t) + .28 * S(W * f * 3.93 * t) * Math.exp(-t / .035) + .10 * S(W * f * 9.2 * t) * Math.exp(-t / .012)); };
const air = (from, to, len, sharp = 2) => { let a = 0, b = 0; return t => { const k = Math.min(1, t / len), f = 2 * S(Math.PI * Math.min(.24, (from * (to / from) ** k) / SR)); a += f * (rnd() - a - b * .5); b += f * a; return b * S(Math.PI * k ** sharp) * .8; }; };
const deep = (f0, f1, len) => { let p = 0; return t => { const k = Math.min(1, t / len); p += W * (f0 + (f1 - f0) * k) / SR; return S(p) * S(Math.PI * k ** .6) ** 1.4; }; };
const click = (f = 1900, d = .010) => t => Math.exp(-t / d) * (S(W * f * t) + .5 * rnd());

const cinematic = {
  startup: () => new Mix(2.6).add(0, .9, air(300, 5200, .9, 1.5), .5, 0, .6).add(.05, 1.5, deep(46, 92, 1.5), .75, 0, .1).add(.30, 1.9, pad(E4 - 12, 1.9), .5).add(.55, 1.5, glass(E4, .7), .34, -.3, .6).add(.74, 1.5, glass(B4, .7), .32, .3, .6).add(1.02, 1.5, glass(A5, .8), .28, 0, .8).add(1.22, 1.3, glass(E5, .9), .20, .15, .8).room(.86, .3),
  activate: () => new Mix(1.2).add(0, .3, air(500, 4200, .3), .35, 0, .5).add(.02, .5, deep(70, 110, .4), .4, 0, .1).add(.06, 1, glass(E5, .3), .34, -.2, .5).add(.15, 1, glass(B5, .35), .28, .2, .6).room(.78, .35),
  listen: () => new Mix(.9).add(0, .8, glass(B4, .18), .34, -.15, .5).add(.09, .8, glass(E5, .28), .34, .15, .6).room(.74, .35),
  heard: () => new Mix(.8).add(0, .8, glass(E5, .16), .30, .15, .5).add(.09, .7, glass(B4, .22), .30, -.15, .5).room(.72, .4),
  recognised: () => new Mix(.8).add(0, .7, glass(A5, .20), .30, 0, .7).add(.05, .5, pure(A5 + 12, .06), .07, .2, .6).room(.74, .35),
  confirm: () => new Mix(1.9).add(0, 1.2, pad(E4 - 12, 1.2), .35).add(0, 1.4, glass(B4, .5), .36, -.2, .6).add(.24, 1.5, glass(A4, .75), .36, .2, .7).room(.83, .35),
  done: () => new Mix(1.6).add(0, 1.2, glass(B4, .32), .32, -.2, .6).add(.12, 1.4, glass(E5, .6), .36, .1, .7).add(.12, 1.3, glass(E6, .5), .08, .3, .8).room(.82, .32),
  failed: () => new Mix(1.4).add(0, .5, deep(95, 62, .5), .5, 0, .1).add(0, 1, glass(A4 - 5, .28), .34, -.1, .5).add(.17, 1.2, glass(A4 - 9, .45), .34, .1, .6).room(.8, .5),
  reminder: () => new Mix(2.4).add(0, 1.4, glass(E5, .5), .34, -.25, .6).add(.20, 1.4, glass(B5, .5), .28, .25, .6).add(.44, 1.4, glass(A5, .8), .30, 0, .7).add(1.05, 1.2, glass(B5, .7), .17, .2, .8).room(.84, .32),
  lock: () => new Mix(1.2).add(0, .05, click(1300, .008), .28).add(.02, .5, deep(120, 55, .4), .6, 0, .1).add(.03, .9, glass(B4, .15), .26, .2, .4).add(.13, 1, glass(E4, .32), .34, -.1, .5).room(.76, .45),
  unlock: () => new Mix(1.3).add(0, .05, click(1700, .008), .22).add(.02, .35, air(500, 3600, .35), .28, 0, .5).add(.03, .9, glass(E4, .18), .30, -.1, .4).add(.13, 1.1, glass(B4, .4), .34, .2, .6).room(.78, .35),
  shutdown: () => new Mix(2.3).add(0, 1.3, glass(A5, .4), .26, .2, .6).add(.20, 1.4, glass(B4, .5), .30, -.2, .6).add(.44, 1.7, glass(E4, .8), .36, 0, .6).add(.3, 1.4, deep(88, 40, 1.4), .6, 0, .1).add(.1, .9, air(3800, 300, .9, .7), .28, 0, .5).room(.84, .42),
};
const seq = (voice, len, notes, room = [.4, .5]) => () => notes.reduce((m, [at, n, g, d]) => m.add(at, len - at, voice(n, d), g, 0, .18), new Mix(len)).room(...room);
const minimal = {
  startup: seq(pure, 1.0, [[0, E4, .3, .16], [.12, B4, .3, .16], [.26, A5, .22, .30]]), activate: seq(pure, .42, [[0, E5, .3, .07], [.07, B5, .22, .10]]), listen: seq(pure, .36, [[0, B4, .3, .05], [.06, E5, .3, .09]]), heard: seq(pure, .34, [[0, E5, .3, .05], [.06, B4, .3, .08]]), recognised: seq(pure, .24, [[0, A5, .28, .06]]), confirm: seq(pure, .80, [[0, B4, .32, .14], [.17, A4, .32, .24]]), done: seq(pure, .55, [[0, B4, .3, .08], [.09, E5, .32, .16]]), failed: seq(pure, .55, [[0, A4 - 5, .34, .09], [.12, A4 - 9, .34, .15]]), reminder: seq(pure, 1.2, [[0, E5, .3, .16], [.17, B5, .24, .16], [.36, A5, .26, .32]]), lock: seq(pure, .36, [[0, B4, .3, .05], [.07, E4, .34, .09]]), unlock: seq(pure, .40, [[0, E4, .32, .05], [.07, B4, .3, .11]]), shutdown: seq(pure, .95, [[0, A5, .22, .12], [.13, B4, .28, .14], [.28, E4, .34, .24]]),
};
const woodSet = (len, notes, k) => () => { const m = notes.reduce((m, [at, n, g, d]) => m.add(at, len - at, wood(n, d), g, (n - 71) / 40, .25), new Mix(len)); if (k) m.add(0, .06, click(k), .10); return m.room(.58, .55); };
const professional = {
  startup: woodSet(1.4, [[0, E4, .34, .22], [.13, B4, .32, .22], [.27, A4, .3, .24], [.44, E5, .3, .42]]), activate: woodSet(.6, [[0, E4, .32, .12], [.08, B4, .3, .18]], 2200), listen: woodSet(.5, [[0, B4, .3, .09], [.07, E5, .28, .14]]), heard: woodSet(.5, [[0, E5, .28, .09], [.07, B4, .3, .14]]), recognised: woodSet(.36, [[0, A5, .26, .10]], 2600), confirm: woodSet(1.0, [[0, B4, .32, .18], [.18, A4, .34, .34]]), done: woodSet(.8, [[0, B4, .3, .12], [.10, E5, .32, .28]]), failed: woodSet(.7, [[0, A4 - 5, .34, .14], [.14, A4 - 9, .36, .22]]), reminder: woodSet(1.5, [[0, E5, .3, .2], [.16, B4, .3, .2], [.32, A4, .3, .24], [.64, E5, .26, .36]]), lock: woodSet(.5, [[0, B4, .28, .08], [.08, E4, .36, .16]], 1200), unlock: woodSet(.6, [[0, E4, .34, .09], [.08, B4, .32, .2]], 1600), shutdown: woodSet(1.2, [[0, E5, .28, .18], [.14, A4, .3, .2], [.29, B4 - 12, .32, .22], [.46, E4 - 12, .36, .34]]),
};
const peaks = { startup: .42, reminder: .40, confirm: .36, shutdown: .36 }; let total = 0;
for (const [name, set] of Object.entries({ cinematic, minimal, professional })) { fs.mkdirSync(path.join(out, name), { recursive: true }); const l = []; for (const [k, f] of Object.entries(set)) { const s = f().save(path.join(out, name, k + '.wav'), (peaks[k] || .30) * (name === 'cinematic' ? 1 : .9)); total += s; l.push(`${k} ${s.toFixed(2)}`); } console.log(name, l.join(', ')); }
console.log('total', total.toFixed(1), 's');
