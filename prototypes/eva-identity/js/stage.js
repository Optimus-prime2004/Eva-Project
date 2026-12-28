// Puts the chosen core on the page and decides when to draw. Nothing is drawn while the page is hidden,
// once a state has settled, or in still mode.
'use strict';
const LADDER = ['high', 'medium', 'low'];
const stage = {
  opts: { concept: 'reactor', logo: 'axis', theme: 'arc', speed: 1, glow: 1, quality: 'auto', fps: 60, saver: false, still: matchMedia('(prefers-reduced-motion: reduce)').matches },
  engine: null, cores: {}, host: null, wall: [], name: 'idle', progress: 0, talk: 0, tier: 0, slowed: false, raf: 0, timer: 0, last: 0, due: 0, clock: 0, broken: '',
  stats: { fps: 0, js: 0, gpu: null, drawing: false, frames: 0, size: 0, quality: 'high' },
  init() {
    this.canvas = Object.assign(document.createElement('canvas'), { className: 'core-canvas' }); this.canvas.setAttribute('aria-hidden', 'true');
    this.canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.halt(); this.engine = null; this.cores = {}; }); this.canvas.addEventListener('webglcontextrestored', () => { this.make(); this.wake(); });
    this.make(); new ResizeObserver(() => { this.fit(); this.wake(); }).observe(document.documentElement); this.seen = new ResizeObserver(() => { this.fit(); this.wake(); });
    document.addEventListener('visibilitychange', () => document.hidden ? this.halt() : this.wake());
    addEventListener('pointermove', e => { if (!this.host || this.limits().still || SHUTS.includes(this.name) || e.pointerType === 'touch') return; const r = this.host.getBoundingClientRect(); if (!r.width) return; const x = clamp((e.clientX - r.left - r.width / 2) / innerWidth, -.6, .6), y = clamp((e.clientY - r.top - r.height / 2) / innerHeight, -.6, .6), c = this.core(); if (Math.hypot(x * .28 - c?.aim[0], y * .2 - c?.aim[1]) > .02) { c.aim = [x * .28, y * .2]; this.wake(); } }, { passive: true });
  },
  make() { try { this.engine = new Engine(this.canvas); this.broken = ''; const x = this.engine.gl.getExtension('WEBGL_debug_renderer_info'); this.gpuName = x ? this.engine.gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : ''; this.timerExt = this.engine.gl.getExtension('EXT_disjoint_timer_query_webgl2'); } catch (e) { this.engine = null; this.broken = e.message; console.warn('3D is off:', e.message); } },
  core(id = this.opts.concept) { if (!this.engine) return null; return this.cores[id] ||= Object.assign(new Core(this.engine, id, this.opts.logo), { name: this.name }); },
  // One canvas moves between the places that show a core, so there is never more than one 3D context
  place(host) { if (this.host) { this.seen.unobserve(this.host); } this.host = host; if (host) { if (this.engine) host.prepend(this.canvas); else host.innerHTML = EVALOGO.svg(this.opts.logo, { cls: 'core-flat' }); this.seen.observe(host); this.fit(); } else this.canvas.remove(); this.wake(); },
  compare(list) { this.wall = list; this.tier = 0; this.wake(); },
  limits() { const o = this.opts, q = o.saver ? 'low' : o.quality === 'auto' ? LADDER[this.tier] : o.quality; return { quality: q, fps: o.saver ? 15 : this.slowed && o.quality === 'auto' ? Math.min(30, o.fps) : o.fps, still: o.still || o.fps === 0 }; },
  fit() { if (!this.host || !this.engine) return; const r = this.host.getBoundingClientRect(), k = +this.host.dataset.zoom || 1, css = Math.floor(Math.min(r.width, r.height) * k); if (css < 8) return; const q = QUALITY[this.limits().quality], px = Math.min(1500, Math.round(css * Math.min(devicePixelRatio || 1, q.px) / 2) * 2); this.canvas.style.width = this.canvas.style.height = css + 'px'; if (this.canvas.width !== px) this.canvas.width = this.canvas.height = px; this.css = css; this.stats.size = px; },
  set(k, v) { this.opts[k] = v; if (k === 'logo') for (const c of Object.values(this.cores)) c.setLogo(v); if (['quality', 'fps', 'saver'].includes(k)) { this.tier = 0; this.slowed = false; } this.fit(); this.wake(); },
  state(name, progress = 0) { this.name = name; this.progress = progress; for (const c of Object.values(this.cores)) { c.set(name); c.progress = progress; } this.wake(); },
  boot(seconds) { if (this.limits().still) return; this.core()?.start(seconds); this.wake(); },
  sound(bands, dt) { stage.clock += dt; return speechAt(stage.clock, bands, stage.talk); },
  halt() { cancelAnimationFrame(this.raf); clearTimeout(this.timer); this.raf = this.timer = 0; this.stats.drawing = false; this.stats.fps = 0; },
  wake() { if (this.raf || this.timer || document.hidden || !this.engine || !(this.host || this.wall.length)) return; this.last = 0; this.stats.drawing = true; this.raf = requestAnimationFrame(t => this.frame(t)); },
  frame(t) {
    this.raf = 0; const L = this.limits(), gap = 1000 / (L.fps || 60);
    if (this.last && t < this.due - 1.5) { this.next(this.due - t); return; }
    const dt = this.last ? Math.min(.1, (t - this.last) / 1000) : 1 / 60, was = this.last; this.last = t; this.due = Math.max(this.due + gap, t + gap * .35);
    const began = performance.now(); let more = false; const q = QUALITY[L.quality], base = { theme: THEMES[this.opts.theme], quality: q, glow: this.opts.glow, speed: this.opts.speed, still: L.still, sound: this.sound };
    if (this.wall.length) { for (const w of this.wall) { const px = Math.min(900, Math.round(w.el.clientWidth * Math.min(devicePixelRatio || 1, q.px) / 1.6) * 2), cut = Math.round(px * .8); if (px < 8) continue; const c = this.core(w.id); if (this.canvas.width !== px) this.canvas.width = this.canvas.height = px; more = c.step(dt, { ...base, size: px, voice: this.talk > 0 }) || more; if (w.el.width !== cut) w.el.width = w.el.height = cut; const g = w.el.getContext('2d'); g.clearRect(0, 0, cut, cut); g.drawImage(this.canvas, (cut - px) / 2, (cut - px) / 2); this.stats.size = px; } }
    else { const c = this.core(); c.progress = this.progress; const Q = this.query(); more = c.step(dt, { ...base, size: this.canvas.width, voice: this.talk > 0 }); if (Q) this.query(Q); }
    const s = this.stats; s.js += (performance.now() - began - s.js) * .1; s.frames++; s.quality = L.quality; if (was) { const f = 1000 / (t - was); s.fps += (f - s.fps) * .08; this.adapt(t - was, gap); }
    if (more && !L.still) this.next(this.due - performance.now()); else { s.drawing = false; s.fps = 0; }
    if (this.onframe) this.onframe();
  },
  next(ms) { if (this.raf || this.timer) return; if (ms > 12) this.timer = setTimeout(() => { this.timer = 0; this.raf = requestAnimationFrame(t => this.frame(t)); }, ms - 7); else this.raf = requestAnimationFrame(t => this.frame(t)); },
  // Automatic quality: 50 slow frames in a row lower the detail, then the frame rate
  adapt(ms, gap) { if (this.opts.quality !== 'auto' || this.opts.saver) return; this.slow = ms > gap * 1.45 && ms < 400 ? (this.slow || 0) + 1 : Math.max(0, (this.slow || 0) - 2); if (this.slow > 50) { this.slow = 0; if (this.tier < 2) this.tier++; else this.slowed = true; this.fit(); } },
  query(q) { const gl = this.engine.gl, x = this.timerExt; if (!this.measure || !x) return null; if (q) { gl.endQuery(x.TIME_ELAPSED_EXT); this.waiting = q; return null; } if (this.waiting) { if (gl.getQueryParameter(this.waiting, gl.QUERY_RESULT_AVAILABLE)) { if (!gl.getParameter(x.GPU_DISJOINT_EXT)) { const ms = gl.getQueryParameter(this.waiting, gl.QUERY_RESULT) / 1e6; this.stats.gpu = this.stats.gpu === null ? ms : this.stats.gpu + (ms - this.stats.gpu) * .1; } gl.deleteQuery(this.waiting); this.waiting = null; } return null; } const n = gl.createQuery(); gl.beginQuery(x.TIME_ELAPSED_EXT, n); return n; },
};
