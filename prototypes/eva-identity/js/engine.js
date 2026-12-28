// A small WebGL 2 renderer: solid shapes, instanced marks, high-range light and controlled glow.
'use strict';
const TAU = Math.PI * 2, lerp = (a, b, k) => a + (b - a) * k, clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), smooth = (a, b, x) => { x = clamp((x - a) / (b - a)); return x * x * (3 - 2 * x); };
const lin = h => [1, 3, 5].map(i => Math.pow(parseInt(h.slice(i, i + 2), 16) / 255, 2.2)), mix3 = (a, b, k) => a.map((x, i) => lerp(x, b[i], k)), mul3 = (a, k) => a.map(x => x * k);
const M4 = {
  id: () => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
  mul: (a, b) => { const o = new Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3]; return o; },
  of: (...m) => m.reduce(M4.mul), move: (x, y, z) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1], size: (x, y = x, z = x) => [x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1],
  rx: a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]; }, ry: a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]; }, rz: a => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]; },
  lens: (fov, n, f) => { const t = 1 / Math.tan(fov / 2); return [t, 0, 0, 0, 0, t, 0, 0, 0, 0, (f + n) / (n - f), -1, 0, 0, 2 * f * n / (n - f), 0]; },
};
const QUALITY = { high: { px: 1.5, msaa: 4, blur: 6 }, medium: { px: 1.0, msaa: 4, blur: 5 }, low: { px: .7, msaa: 0, blur: 4 } };

class Engine {
  constructor(canvas) {
    const gl = this.gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, powerPreference: 'low-power' });
    if (!gl) throw Error('WebGL 2 is not available');
    this.canvas = canvas; this.hdr = !!gl.getExtension('EXT_color_buffer_float') || !!gl.getExtension('EXT_color_buffer_half_float'); gl.getExtension('OES_texture_float_linear');
    this.P = {}; const S = window.SHADERS, c = S['common.glsl'], full = (v, f) => this.program('#version 300 es\n' + c + S[v], '#version 300 es\n' + c + S[f]), flat = f => this.program('#version 300 es\n' + S['screen.vert'], '#version 300 es\n' + S[f]);
    Object.assign(this.P, { lit: full('lit.vert', 'lit.frag'), bars: full('bars.vert', 'flat.frag'), field: full('field.vert', 'flat.frag'), ribbon: full('ribbon.vert', 'ribbon.frag'), morph: full('morph.vert', 'morph.frag'), disc: full('disc.vert', 'disc.frag'), down: flat('down.frag'), up: flat('up.frag'), final: flat('final.frag') });
    this.none = gl.createVertexArray(); this.quad = this.plain([-1, -1, 0, 1, -1, 0, -1, 1, 0, 1, 1, 0], gl.TRIANGLE_STRIP); this.bar = this.plain([-.5, 0, 0, .5, 0, 0, -.5, 1, 0, .5, 1, 0], gl.TRIANGLE_STRIP);
    const line = []; for (let i = 0; i <= 90; i++) line.push(-1, i / 90, 0, 1, i / 90, 0); this.line = this.plain(line, gl.TRIANGLE_STRIP);
    const n = 320, w = 8, rib = []; for (let j = 0; j < w; j++) { for (let i = 0; i <= n; i++) { const a = [j / w * 2 - 1, i / n, 0], b = [(j + 1) / w * 2 - 1, i / n, 0]; if (i === 0 && j) rib.push(...a); rib.push(...a, ...b); if (i === n && j < w - 1) rib.push(...b); } } this.ribbon = this.plain(rib, gl.TRIANGLE_STRIP);
    this.ball = this.sphere(5); this.dome = this.sphere(4); this.size = ''; this.seed = 0;
  }
  program(v, f) {
    const gl = this.gl, p = gl.createProgram();
    for (const [t, s] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x) + '\n' + s.split('\n').slice(0, 3).join('\n')); gl.attachShader(p, x); gl.deleteShader(x); }
    gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
    const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const a = gl.getActiveUniform(p, i), n = a.name.replace('[0]', ''); u[n] = [gl.getUniformLocation(p, a.name), a.type, a.size]; } return { p, u };
  }
  vao(data, sizes, index) { const gl = this.gl, a = gl.createVertexArray(), stride = sizes.reduce((x, y) => x + y); gl.bindVertexArray(a); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW); let o = 0; sizes.forEach((s, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, s, gl.FLOAT, false, stride * 4, o * 4); o += s; }); if (index) { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(index), gl.STATIC_DRAW); } gl.bindVertexArray(null); return { a, n: index ? index.length : data.length / stride, index: !!index, mode: gl.TRIANGLES }; }
  plain(data, mode) { return { ...this.vao(data, [3]), mode }; }
  solid(tris) { return this.vao(tris, [3, 3, 2]); }
  sphere(depth) {
    const t = (1 + Math.sqrt(5)) / 2, v = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]].map(p => { const l = Math.hypot(...p); return p.map(x => x / l); });
    let f = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
    for (let d = 0; d < depth; d++) { const seen = new Map(), mid = (a, b) => { const k = a < b ? a * 1e6 + b : b * 1e6 + a; if (!seen.has(k)) { const m = v[a].map((x, i) => x + v[b][i]), l = Math.hypot(...m); seen.set(k, v.push(m.map(x => x / l)) - 1); } return seen.get(k); }; f = f.flatMap(([a, b, c]) => { const x = mid(a, b), y = mid(b, c), z = mid(c, a); return [[a, x, z], [b, y, x], [c, z, y], [x, y, z]]; }); }
    return this.vao(v.flatMap(p => [...p, ...p, 0, 0]), [3, 3, 2], f.flat());
  }
  // A machined band: r0 to r1, half height h, chamfer b, from angle a0 to a1. `lit` marks the faces that can glow.
  arc(r0, r1, h, b, a0 = 0, a1 = TAU, lit = [], steps = 0) {
    const n = steps || Math.max(6, Math.ceil(Math.abs(a1 - a0) / TAU * 128)), q = [[r0 + b, -h], [r1 - b, -h], [r1, -h + b], [r1, h - b], [r1 - b, h], [r0 + b, h], [r0, h - b], [r0, -h + b]], out = [], put = (p, m, u, g) => out.push(...p, ...m, u, g), pt = ([r, z], a) => [r * Math.cos(a), r * Math.sin(a), z];
    for (let k = 0; k < 8; k++) { const p = q[k], s = q[(k + 1) % 8], dr = s[0] - p[0], dz = s[1] - p[1], l = Math.hypot(dr, dz) || 1, nr = dz / l, nz = -dr / l, g = lit.includes(k) ? 1 : 0; for (let i = 0; i < n; i++) { const u = i / n, w = (i + 1) / n, a = lerp(a0, a1, u), c = lerp(a0, a1, w), na = [nr * Math.cos(a), nr * Math.sin(a), nz], nc = [nr * Math.cos(c), nr * Math.sin(c), nz]; put(pt(p, a), na, u, g); put(pt(s, a), na, u, g); put(pt(s, c), nc, w, g); put(pt(p, a), na, u, g); put(pt(s, c), nc, w, g); put(pt(p, c), nc, w, g); } }
    if (a1 - a0 < TAU - .001) for (const [a, d] of [[a0, -1], [a1, 1]]) { const m = [-Math.sin(a) * d, Math.cos(a) * d, 0]; for (let k = 1; k < 7; k++) for (const i of [0, k, k + 1]) put(pt(q[i], a), m, 0, 0); }
    return this.solid(out);
  }
  // A plate cut from convex pieces, with a chamfer round its outline. Used for the emblem and the blades.
  plate(pieces, h, b, glowEdge = false) {
    const out = [], key = p => p.map(x => x.toFixed(3)).join(), area = p => p.reduce((s, a, i) => { const c = p[(i + 1) % p.length]; return s + a[0] * c[1] - c[0] * a[1]; }, 0); pieces = pieces.map(p => area(p) < 0 ? p.slice().reverse() : p);
    const edges = new Map(); for (const p of pieces) p.forEach((a, i) => { const c = p[(i + 1) % p.length], back = key(c) + '|' + key(a); edges.has(back) ? edges.delete(back) : edges.set(key(a) + '|' + key(c), [a, c]); });
    const nor = ([a, c]) => { const l = Math.hypot(c[0] - a[0], c[1] - a[1]) || 1; return [(c[1] - a[1]) / l, -(c[0] - a[0]) / l]; }, at = new Map(); for (const e of edges.values()) for (const p of e) { const k = key(p); at.has(k) ? at.get(k).push(nor(e)) : at.set(k, [nor(e)]); }
    const push = p => { const m = at.get(key(p)); if (!m) return p; const s = [m[0][0] + (m[1] || m[0])[0], m[0][1] + (m[1] || m[0])[1]], l = Math.hypot(...s) || 1, u = [s[0] / l, s[1] / l], c = Math.max(.45, u[0] * m[0][0] + u[1] * m[0][1]); return [p[0] + u[0] * b / c, p[1] + u[1] * b / c]; };
    const tri = (n, g, ...v) => { for (const p of v) out.push(...p, ...n, 0, g); };
    for (const p of pieces) for (let i = 1; i < p.length - 1; i++) { tri([0, 0, 1], 0, [...p[0], h], [...p[i], h], [...p[i + 1], h]); tri([0, 0, -1], 0, [...p[0], -h], [...p[i + 1], -h], [...p[i], -h]); }
    for (const e of edges.values()) { const [a, c] = e, m = nor(e), A = push(a), C = push(c), k = Math.SQRT1_2, up = [m[0] * k, m[1] * k, k], z = h - b * .8; tri(up, glowEdge ? 1 : 0, [...a, h], [...A, z], [...C, z]); tri(up, glowEdge ? 1 : 0, [...a, h], [...C, z], [...c, h]); tri([...m, 0], 0, [...A, z], [...A, -h], [...C, -h]); tri([...m, 0], 0, [...A, z], [...C, -h], [...C, z]); }
    return this.solid(out);
  }
  // Two six-sided points joined at the waist
  crystal(r, h, waist = .22, sides = 6) { const out = [], ring = (z, R) => Array.from({ length: sides }, (_, i) => { const a = TAU * i / sides; return [R * Math.cos(a), z, R * Math.sin(a)]; }), tri = (a, b, c) => { const u = b.map((x, i) => x - a[i]), v = c.map((x, i) => x - a[i]); let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]; const l = Math.hypot(...n) || 1; n = n.map(x => x / l); if (n[0] * a[0] + n[1] * a[1] + n[2] * a[2] < 0) n = n.map(x => -x); for (const p of [a, b, c]) out.push(...p, ...n, 0, 1); }; const A = ring(h * waist, r), B = ring(-h * waist, r); for (let i = 0; i < sides; i++) { const j = (i + 1) % sides; tri([0, h, 0], A[i], A[j]); tri([0, -h, 0], B[i], B[j]); tri(A[i], B[i], B[j]); tri(A[i], B[j], A[j]); } return this.solid(out); }

  targets(size, q) {
    const gl = this.gl, key = size + q.msaa + '-' + q.blur; if (key === this.size) return; this.size = key;
    if (this.T) { for (const t of this.T.tex) gl.deleteTexture(t); for (const b of this.T.fb) gl.deleteFramebuffer(b); for (const r of this.T.rb) gl.deleteRenderbuffer(r); }
    const T = this.T = { tex: [], fb: [], rb: [], blur: [] }, fmt = this.hdr ? gl.RGBA16F : gl.RGBA8;
    const picture = s => { const t = gl.createTexture(); T.tex.push(t); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, fmt, s, s); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); const f = gl.createFramebuffer(); T.fb.push(f); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); return { t, f, s }; };
    T.scene = picture(size); T.draw = gl.createFramebuffer(); T.fb.push(T.draw); gl.bindFramebuffer(gl.FRAMEBUFFER, T.draw);
    const buf = (f, at) => { const r = gl.createRenderbuffer(); T.rb.push(r); gl.bindRenderbuffer(gl.RENDERBUFFER, r); q.msaa ? gl.renderbufferStorageMultisample(gl.RENDERBUFFER, Math.min(q.msaa, gl.getParameter(gl.MAX_SAMPLES)), f, size, size) : gl.renderbufferStorage(gl.RENDERBUFFER, f, size, size); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, r); };
    buf(fmt, gl.COLOR_ATTACHMENT0); buf(gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT); for (let i = 0, s = size >> 1; i < q.blur && s > 7; i++, s >>= 1) T.blur.push(picture(s));
  }
  begin(size, q, frame) {
    const gl = this.gl; this.q = q; this.targets(size, q); gl.bindFramebuffer(gl.FRAMEBUFFER, this.T.draw); gl.viewport(0, 0, size, size); gl.disable(gl.BLEND); gl.depthMask(true); gl.enable(gl.DEPTH_TEST); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const D = 6.6; this.frame = { uVP: M4.mul(M4.lens(.50, 1, 20), M4.move(0, 0, -D)), uEye: [0, 0, D], ...frame };
  }
  set(prog, vals) {
    const gl = this.gl; if (this.now !== prog) { gl.useProgram(prog.p); this.now = prog; }
    for (const src of [this.frame, vals]) for (const k in src) { const u = prog.u[k]; if (!u) continue; const v = src[k]; switch (u[1]) { case gl.FLOAT: u[2] > 1 ? gl.uniform1fv(u[0], v) : gl.uniform1f(u[0], v); break; case gl.FLOAT_VEC2: gl.uniform2fv(u[0], v); break; case gl.FLOAT_VEC3: gl.uniform3fv(u[0], v); break; case gl.FLOAT_MAT4: gl.uniformMatrix4fv(u[0], false, v); break; default: gl.uniform1i(u[0], v); } }
  }
  put(prog, mesh, vals, copies = 0) { const gl = this.gl; this.set(this.P[prog], vals); gl.bindVertexArray(mesh.a); mesh.index ? gl.drawElements(mesh.mode, mesh.n, gl.UNSIGNED_INT, 0) : copies ? gl.drawArraysInstanced(mesh.mode, 0, mesh.n, copies) : gl.drawArrays(mesh.mode, 0, mesh.n); }
  // Light adds to what is behind it and never hides anything
  light(on) { const gl = this.gl; if (on) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); } else { gl.disable(gl.BLEND); gl.depthMask(true); } }
  end(glow, light, tintA) {
    const gl = this.gl, T = this.T, tri = () => gl.drawArrays(gl.TRIANGLES, 0, 3), s = T.scene.s; gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.depthMask(true);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T.draw); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, T.scene.f); gl.blitFramebuffer(0, 0, s, s, 0, 0, s, s, gl.COLOR_BUFFER_BIT, gl.NEAREST); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T.draw); gl.invalidateFramebuffer(gl.READ_FRAMEBUFFER, [gl.COLOR_ATTACHMENT0, gl.DEPTH_ATTACHMENT]);
    gl.bindVertexArray(this.none); gl.activeTexture(gl.TEXTURE0); let from = T.scene; T.blur.forEach((b, i) => { gl.bindFramebuffer(gl.FRAMEBUFFER, b.f); gl.viewport(0, 0, b.s, b.s); gl.bindTexture(gl.TEXTURE_2D, from.t); this.set(this.P.down, { uTex: 0, uPx: [1 / from.s, 1 / from.s], uFirst: i ? 0 : 1 }); tri(); from = b; });
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); for (let i = T.blur.length - 1; i > 0; i--) { const a = T.blur[i], b = T.blur[i - 1]; gl.bindFramebuffer(gl.FRAMEBUFFER, b.f); gl.viewport(0, 0, b.s, b.s); gl.bindTexture(gl.TEXTURE_2D, a.t); this.set(this.P.up, { uTex: 0, uPx: [1 / a.s, 1 / a.s], uK: .80 }); tri(); } gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, s, s); gl.bindTexture(gl.TEXTURE_2D, T.scene.t); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, T.blur[0].t); gl.activeTexture(gl.TEXTURE0); this.set(this.P.final, { uTex: 0, uBloom: 1, uGlow: glow * .16, uLight: light, uTintA: tintA, uSeed: this.seed = (this.seed + 7) % 97 }); tri();
  }
}
