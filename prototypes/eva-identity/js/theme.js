// Design tokens. The page's colours, the light in the 3D cores and the written documentation all come from here.
'use strict';
const TOKENS = {
  space: [4, 8, 12, 16, 24, 32, 48, 72], radius: { small: 4, control: 8, panel: 14 }, time: { quick: 120, change: 240, scene: 480, start: 2000, startShort: 600 }, ease: 'cubic-bezier(.2,.7,.2,1)',
  type: { display: "'Bahnschrift', 'Eva Mukta', 'Nirmala UI', sans-serif", text: "'Eva Mukta', 'Nirmala UI', sans-serif" },
};
const THEMES = {
  arc:    { name: 'Arc Blue', bg: '#030609', bg2: '#080F18', surface: '#0D1722', line: '#1E3142', text: '#EAF7FF', soft: '#9DB3C2', a: '#00D9FF', b: '#2979FF', on: '#00212B', ok: '#20E6A1', warn: '#FFB547', err: '#FF6B7A', think: '#4A86FF', think2: '#8866FF', metal: '#C9D8E2', key: '#EAF4FF', glow: 1 },
  violet: { name: 'Royal Violet', bg: '#070713', bg2: '#0E0E20', surface: '#17172E', line: '#2E2D52', text: '#F1EFFF', soft: '#AEABCB', a: '#9A7BFF', b: '#5B4BFF', on: '#120A33', ok: '#2FE0A6', warn: '#FFB547', err: '#FF7085', think: '#5E8BFF', think2: '#C06BFF', metal: '#D2D0E4', key: '#F0EDFF', glow: 1.05 },
  gold:   { name: 'Solar Gold', bg: '#080706', bg2: '#110F0C', surface: '#1B1813', line: '#3A3325', text: '#FBF5E9', soft: '#B9AE99', a: '#EBCB8B', b: '#C08A3E', on: '#2A1D05', ok: '#5CDBA0', warn: '#FF9A3D', err: '#FF7466', think: '#E9D9B5', think2: '#D08A5A', metal: '#E3CFA6', key: '#FFF3DC', glow: .8 },
  arctic: { name: 'Arctic', light: true, bg: '#E9F0F4', bg2: '#F6FAFC', surface: '#FFFFFF', line: '#C3D2DB', text: '#16212A', soft: '#4D606D', a: '#006F92', b: '#2F6FD0', on: '#FFFFFF', ok: '#0B7A53', warn: '#9A5B00', err: '#C22F43', think: '#2F62C9', think2: '#6A4FD0', metal: '#8FA3B0', key: '#FFFFFF', glow: .9 },
  stealth:{ name: 'Stealth', bg: '#060708', bg2: '#0C0E10', surface: '#141719', line: '#2A2F33', text: '#E6E9EB', soft: '#9BA3A8', a: '#C4CED4', b: '#7F8B93', on: '#101315', ok: '#8FD0B4', warn: '#E0B878', err: '#E58A90', think: '#AAB6BE', think2: '#8A93A6', metal: '#9BA5AC', key: '#E8EDF0', glow: .38 },
};
for (const t of Object.values(THEMES)) { t.gl = { a: lin(t.a), b: lin(t.b), ok: lin(t.ok), warn: lin(t.warn), warn2: mul3(lin(t.warn), .6), err: lin(t.err), err2: mul3(lin(t.err), .55), think: lin(t.think), think2: lin(t.think2), rest: mul3(lin(t.soft), .7), metal: mul3(lin(t.metal), t.light ? 1.1 : .92), key: mul3(lin(t.key), t.light ? 1.5 : 1) }; }
function applyTheme(id, el = document.documentElement) { const t = THEMES[id]; for (const k of ['bg', 'bg2', 'surface', 'line', 'text', 'soft', 'a', 'b', 'on', 'ok', 'warn', 'err', 'think', 'think2']) el.style.setProperty('--' + k, t[k]); el.dataset.theme = id; el.style.colorScheme = t.light ? 'light' : 'dark'; return t; }
