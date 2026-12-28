// EVA's marks. One description of each gives the flat SVG, the small-size SVG, the animated SVG
// and the solid shape used inside the 3D cores. Drawn on a 64 x 64 grid.
(function (root) {
  'use strict';
  const D = Math.PI / 180, f = n => +n.toFixed(3);
  const poly = pts => 'M' + pts.map(p => p.map(f).join(' ')).join('L') + 'Z';
  // A band of a circle from angle a to b (degrees, 0 = right, positive = down)
  const band = (cx, cy, r, w, a, b, n = 40) => { const o = [], i = []; for (let k = 0; k <= n; k++) { const t = (a + (b - a) * k / n) * D; o.push([cx + (r + w / 2) * Math.cos(t), cy + (r + w / 2) * Math.sin(t)]); i.push([cx + (r - w / 2) * Math.cos(t), cy + (r - w / 2) * Math.sin(t)]); } return { o, i }; };
  const bandPath = (cx, cy, r, w, a, b) => { const p = (R, t) => [f(cx + R * Math.cos(t * D)), f(cy + R * Math.sin(t * D))].join(' '), big = b - a > 180 ? 1 : 0, R = r + w / 2, q = r - w / 2; return `M${p(R, a)}A${f(R)} ${f(R)} 0 ${big} 1 ${p(R, b)}L${p(q, b)}A${f(q)} ${f(q)} 0 ${big} 0 ${p(q, a)}Z`; };
  const bandMesh = (...a) => { const { o, i } = band(...a); return o.slice(1).map((_, k) => [o[k], o[k + 1], i[k + 1], i[k]]); };
  const LINK = [[21, 62, 316, 'up'], [43, 44, 203, 'down'], [43, 246, 298, 'down']];
  const AXM = [[[2.6, 4], [15, 4], [24, 17], [12, 17], [2.6, 17]], [[2.6, 17], [12, 17], [12, 25.5], [2.6, 25.5]], [[2.6, 25.5], [12, 25.5], [27.5, 25.5], [31.5, 32], [27.5, 38.5], [12, 38.5], [2.6, 38.5]], [[2.6, 38.5], [12, 38.5], [12, 47], [2.6, 47]], [[2.6, 47], [12, 47], [24, 47], [15, 60], [2.6, 60]]];
  const AX = k => poly([[2.6, 4], [15, 4], [24, 17], [12, 17], [12, 25.5], [27.5, 25.5], [31.5, 32], [27.5, 38.5], [12, 38.5], [12, 47], [24, 47], [15, 60], [2.6, 60]].map(([x, y]) => [32 + k * x, y]));

  const LOGOS = {
    keystone: { letter: 'A', name: 'Keystone', idea: 'A hexagon cut twice by light. The cuts leave an E.',
      parts: [{ d: 'M16 5H48L55.5 19.5H24.5L21 26H59L62 32L59 38H21L24.5 44.5H55.5L48 59H16L2 32Z' }],
      mesh: [[[16, 5], [48, 5], [55.5, 19.5], [24.5, 19.5]], [[16, 5], [24.5, 19.5], [21, 26], [2, 32]], [[21, 26], [59, 26], [62, 32], [2, 32]], [[2, 32], [62, 32], [59, 38], [21, 38]], [[2, 32], [21, 38], [24.5, 44.5], [16, 59]], [[24.5, 44.5], [55.5, 44.5], [48, 59], [16, 59]]] },
    core: { letter: 'B', name: 'Ignition', idea: 'An open ring held around a shard of light. Together they read as a rounded E.',
      parts: [{ d: bandPath(32, 32, 25, 10, 38, 322), cls: 'ring' }, { d: poly([[17, 32], [29, 22.5], [62.5, 32], [29, 41.5]]), cls: 'beam', accent: 1 }],
      mesh: [...bandMesh(32, 32, 25, 10, 38, 322), [[17, 32], [29, 22.5], [62.5, 32]], [[17, 32], [62.5, 32], [29, 41.5]]] },
    link: { letter: 'C', name: 'Interlock', idea: 'Two open metal rings, each passing through the other. Their openings make an E.',
      parts: LINK.map(([cy, a, b, cls]) => ({ d: bandPath(32, cy, 16.4, 7.4, a, b), cls, accent: cls === 'down' ? 1 : 0 })),
      small: [{ d: bandPath(32, 19.5, 14.5, 9, 90, 322) }, { d: bandPath(32, 44.5, 14.5, 9, 38, 270), accent: 1 }],
      mesh: LINK.flatMap(([cy, a, b]) => bandMesh(32, cy, 16.4, 7.4, a, b)) },
    axis: { letter: 'D', name: 'Axis', idea: 'An E and its mirror image, back to back along a line of light.',
      parts: [{ d: AX(1), cls: 'r' }, { d: AX(-1), cls: 'l' }, { d: poly([[32, 1], [33.3, 32], [32, 63], [30.7, 32]]), cls: 'light', accent: 1 }],
      small: [{ d: AX(1) }, { d: AX(-1) }],
      mesh: [1, -1].flatMap(k => AXM.map(q => q.map(([x, y]) => [32 + k * x, y]))) },
    vector: { letter: 'E', name: 'Vector', idea: 'The bars of an E, cut by the V that follows it.',
      parts: [{ d: poly([[5, 5], [62, 5], [51.4, 20], [5, 20]]), cls: 'b1' }, { d: poly([[5, 25], [47.8, 25], [43, 32], [47.8, 39], [5, 39]]), cls: 'b2', accent: 1 }, { d: poly([[5, 44], [51.4, 44], [62, 59], [5, 59]]), cls: 'b3' }],
      mesh: [[[5, 5], [62, 5], [51.4, 20], [5, 20]], [[5, 25], [47.8, 25], [43, 32], [5, 32]], [[5, 32], [43, 32], [47.8, 39], [5, 39]], [[5, 44], [51.4, 44], [62, 59], [5, 59]]] },
  };
  // The word EVA, drawn for this identity. 150 x 40.
  const WORD = [
    { cls: 'w1', d: 'M0 0H34L30.4 8H0Z' }, { cls: 'w2', d: 'M0 16H26.8L23.2 24H0Z' }, { cls: 'w3', d: 'M0 32H34L30.4 40H0Z' },
    { cls: 'w4', d: 'M44 0H53.4L67 30L80.6 0H90L71.8 40H62.2Z' }, { cls: 'w5', d: 'M82.2 40L100.4 0H110L128.2 40H118.8L105.2 10L91.6 40Z' }];
  const shapes = (id, small, a, b) => (small && LOGOS[id].small || LOGOS[id].parts).map(p => `<path class="${p.cls || 'one'}" fill="${p.accent ? b : a}" d="${p.d}"/>`).join('');
  const svg = (id, o = {}) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"${o.size ? ` width="${o.size}" height="${o.size}"` : ''} role="img" aria-label="EVA"${o.cls ? ` class="${o.cls}"` : ''}>${o.style ? `<style>${o.style}</style>` : ''}${o.under || ''}${shapes(id, o.small, o.a || 'currentColor', o.b || o.a || 'currentColor')}${o.over || ''}</svg>`;
  const word = (fill = 'currentColor', cls = '') => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 129 40" role="img" aria-label="EVA" class="word ${cls}">${WORD.map(p => `<path class="${p.cls}" fill="${fill}" d="${p.d}"/>`).join('')}</svg>`;
  // The reveal of each mark. Used on the page and inside the exported animated SVG files.
  const REVEAL = {
    keystone: { style: `.under{animation:kf .9s .1s both cubic-bezier(.6,0,.2,1)}.one{animation:in .01s .62s both}.cut{transform-origin:62px 32px;animation:kc 1s .28s both cubic-bezier(.6,0,.2,1)}@keyframes kf{0%{opacity:0;transform:scale(.9)}35%,58%{opacity:1;transform:none}60%,100%{opacity:0}}@keyframes in{from{opacity:0}to{opacity:1}}@keyframes kc{0%{transform:scaleX(0);opacity:1}45%{transform:scaleX(1);opacity:1}100%{transform:scaleX(1);opacity:0}}.under{transform-origin:32px 32px}`, under: a => `<path class="under" fill="${a}" d="M16 5H48L62 32L48 59H16L2 32Z"/>`, over: b => `<path class="cut" fill="${b}" d="M24.5 19.5H55.5L59 26H21ZM21 38H59L55.5 44.5H24.5Z"/>` },
    core: { style: `.ring{transform-origin:32px 32px;animation:cr 1.1s both cubic-bezier(.3,.8,.2,1)}.beam{transform-origin:62px 32px;animation:cb .6s .65s both cubic-bezier(.2,.8,.2,1)}@keyframes cr{from{transform:rotate(-150deg) scale(.82);opacity:0}to{transform:none;opacity:1}}@keyframes cb{from{transform:scaleX(0);opacity:0}to{transform:none;opacity:1}}` },
    link: { style: `.up,.down{transform-origin:32px 32px;animation:lu 1.1s both cubic-bezier(.3,.8,.2,1)}.down{animation-name:ld}@keyframes lu{from{transform:translateY(-16px) rotate(-70deg);opacity:0}to{transform:none;opacity:1}}@keyframes ld{from{transform:translateY(16px) rotate(70deg);opacity:0}to{transform:none;opacity:1}}` },
    axis: { style: `.light{transform-origin:32px 32px;animation:al .5s both cubic-bezier(.6,0,.2,1)}.l,.r{transform-origin:32px 32px;animation:ah .8s .38s both cubic-bezier(.2,.8,.2,1)}@keyframes al{from{transform:scaleY(0)}to{transform:none}}@keyframes ah{from{transform:scaleX(0);opacity:0}40%{opacity:1}to{transform:none;opacity:1}}` },
    vector: { style: `.b1,.b2,.b3{transform-origin:5px 32px;animation:vb .7s both cubic-bezier(.2,.8,.2,1)}.b2{animation-delay:.14s}.b3{animation-delay:.28s}@keyframes vb{from{transform:scaleX(0);opacity:0}to{transform:none;opacity:1}}` },
  };
  let uid = 0;
  const reveal = (id, a = 'currentColor', b = a) => { const R = REVEAL[id], k = 'r' + ++uid, st = R.style.replace(/@keyframes (\w+)/g, (_, n) => `@keyframes ${k}${n}`).replace(/animation(-name)?:([a-z]+)/g, (_, n, v) => `animation${n || ''}:${k}${v}`).replace(/(^|[},])\.([a-z])/g, (_, p, c) => `${p}.${k} .${c}`); return svg(id, { a, b, cls: k, style: st + `@media(prefers-reduced-motion:reduce){.${k} *{animation-duration:.01s!important;animation-delay:0s!important}}`, under: R.under?.(a), over: R.over?.(b) }); };
  root.EVALOGO = { reveal, REVEAL, LOGOS, WORD, svg, word, shapes, band };
})(typeof window === 'undefined' ? globalThis : window);
