// The prototype's behaviour. Everything here is acted out: no microphone, no speech recognition,
// no AI, no network, no reminders and no calls. It never asks the browser for a device.
'use strict';
const $ = id => document.getElementById(id), body = document.body, A = window.ASSETS;
for (const w in A.fonts) { const f = new FontFace('Eva Mukta', `url(data:font/ttf;base64,${A.fonts[w]})`, { weight: w }); f.load().then(() => document.fonts.add(f)); }
const LINES = Object.fromEntries(A.lines.map(l => [l.id, l]));
const DESIGNS = { vaasal: 'A Vaasal', izhai: 'B Izhai', pulli: 'C Pulli' };
const MODES = { immersive: 'Full screen', floating: 'Floating', workspace: 'Workspace', quick: 'Quick ask' };
const SHUT = ['paused', 'locked', 'lockdown'], BUSY = ['thinking', 'speaking', 'executing', 'activating'];
const opt = { fx: true, voice: true, captions: true, volume: .8, speed: 1, tamil: false, still: matchMedia('(prefers-reduced-motion: reduce)').matches, saver: false };

/* ---- sound ---- */
let cueNow = null, speech = null;
const player = b => { const a = new Audio('data:audio/wav;base64,' + b); a.preservesPitch = true; return a; };
const cue = name => { cueNow?.pause(); if (!opt.fx || !A.cues[name]) return; cueNow = player(A.cues[name]); cueNow.volume = opt.volume * .6; cueNow.play().catch(() => {}); };
const silence = () => { cueNow?.pause(); cueNow = null; speech?.audio?.pause(); speech = null; };

/* ---- state ---- */
const orb = new Kolam($('gl')); if (!orb.ok) document.querySelector('.fallback').hidden = false;
let state = 'idle', pretend = false, scene = null;
function place() {
  const c = $('gl'), w = c.clientWidth, h = c.clientHeight, d = body.dataset.design, m = body.dataset.mode; if (!w || !h) return;
  const at = (x, y, r, extra) => ({ x: x / w, y: y / h, r: r / h, ...extra });
  const L = {
    vaasal: { immersive: () => at(w / 2, h * .375, h * .195, { floor: true }), workspace: () => at(w * .17, 58 + h * .17, Math.min(h * .125, w * .1)), floating: () => at(150, 158, 84), quick: () => at(104, 94, 60) },
    izhai: { immersive: () => at(Math.max(w * .2, 150), h * .42, Math.min(h * .15, w * .105), { line: 1 }), workspace: () => at(116, 92, 52, { line: 1 }), floating: () => at(84, 74, 44, { line: 1 }), quick: () => at(98, 92, 50, { line: 1 }) },
    pulli: { immersive: () => at(w * .73, h * .5, Math.min(h * .31, w * .19)), workspace: () => at(w - 174, 158, 100), floating: () => at(144, 122, 64), quick: () => at(w - 112, 100, 68) },
  }[d][m]();
  if (d === 'pulli' && m === 'immersive' && !$('call').hidden) Object.assign(L, at(w * .575, h * .37, Math.min(h * .19, w * .11)));
  if (m === 'immersive' && h < 430) { Object.assign(L, at(w * .19, h * .40, Math.min(h * .25, w * .125))); L.floor = L.line = 0; }
  if (L.line) L.chain = (1 - L.x) * w / (L.r * h) - .3;
  orb.layout = L; orb.design = d; orb.wake();
}
const EVA_WORDS = { talk: ['Hold to talk', 'பேச அழுத்தவும்'], stop: ['Stop', 'நிறுத்து'], pause: ['Pause', 'இடைநிறுத்து'], resume: ['Resume', 'தொடர்'], lock: ['Lock', 'பூட்டு'], unlock: ['Unlock', 'திற'] };
const word = k => EVA_WORDS[k][opt.tamil ? 1 : 0];
const note = () => { $('note').textContent = body.dataset.design === 'pulli' && GRAINS[state] || STATES[state].note; };
function set(name, quiet) {
  state = name; body.dataset.state = name; body.dataset.busy = BUSY.includes(name) ? 1 : 0;
  const s = STATES[name]; $('label').textContent = opt.tamil ? s.ta : s.label; $('label').lang = opt.tamil ? 'ta' : 'en'; note();
  $('states').value = name; orb.set(name); if (s.cue && !quiet) cue(s.cue);
  document.querySelectorAll('.ladder li').forEach(li => li.classList.toggle('at', li.dataset.s === name));
  const shut = SHUT.includes(name); $('talk').disabled = shut; $('talk').hidden = shut; $('stop').hidden = shut; $('input').disabled = shut;
  $('talk').setAttribute('aria-pressed', name === 'listening');
  $('talk').lastElementChild.textContent = word('talk'); $('stop').textContent = word('stop');
  $('pause').textContent = word(name === 'paused' ? 'resume' : 'pause'); $('pause').hidden = name === 'locked' || name === 'lockdown';
  $('lock').textContent = name === 'lockdown' ? (opt.tamil ? word('unlock') : 'Leave lockdown') : word(name === 'locked' ? 'unlock' : 'lock');
  $('mic').textContent = name === 'listening' ? 'Pretending to listen. No microphone is used' : 'Microphone off'; $('mic').classList.toggle('on', name === 'listening');
}
const noise = t => Math.max(0, .5 + .5 * Math.sin(t * 7.1) * Math.sin(t * 2.3 + 1)) * (Math.sin(t * 1.1) > -.75 ? 1 : .06);
orb.input = () => {
  if (state === 'listening') return noise(performance.now() / 1000);
  if (state !== 'speaking' || !speech) return 0;
  return speech.level(speech.time());
};

/* ---- scenes can be stopped at any moment ---- */
class Stopped extends Error {}
function begin() { if (scene) { scene.dead = true; scene.kick?.(); } silence(); closeTrusted(); const s = scene = { dead: false }; return s; }
const alive = s => { if (s.dead) throw new Stopped(); };
const wait = (s, ms) => new Promise((ok, no) => { const t = setTimeout(() => { s.kick = null; s.dead ? no(new Stopped()) : ok(); }, ms); s.kick = () => { clearTimeout(t); no(new Stopped()); }; });
const ask = (s, start) => new Promise((ok, no) => { s.kick = () => no(new Stopped()); start(v => { s.kick = null; ok(v); }); });
async function run(f, ...a) { const s = begin(); try { await f(s, ...a); } catch (e) { if (!(e instanceof Stopped)) throw e; } }

function clear() { $('you').textContent = ''; $('caption').textContent = ''; $('call').hidden = true; place(); }
function log(who, text, lang) { const p = document.createElement('p'); p.className = who; p.textContent = text; if (lang === 'ta') p.lang = 'ta'; $('log').append(p); $('log').scrollTop = 1e6; }
async function hear(s, text, lang = 'en') {
  $('caption').textContent = ''; set('listening'); const words = text.split(' '); $('you').lang = lang === 'ta' ? 'ta' : 'en';
  for (let i = 1; i <= words.length; i++) { $('you').textContent = words.slice(0, i).join(' '); await wait(s, 230); }
  await wait(s, 350); cue('heard'); log('me', text, lang); set('thinking', true); await wait(s, 1500);
}
async function say(s, id, during) {
  const l = LINES[id], box = $('caption'), words = l.text.split(' '), size = words.map(w => w.length + 1.6 + (/[.,:?]$/.test(w) ? 4 : 0)), all = size.reduce((a, b) => a + b);
  box.lang = l.lang === 'ta' ? 'ta' : 'en'; box.replaceChildren(...words.flatMap((w, i) => { const e = document.createElement('span'); e.textContent = w; return i ? [' ', e] : [e]; })); box.hidden = !opt.captions;
  log('eva-says', l.text, l.lang); set('speaking', true); during?.();
  const silent = !l.audio || !opt.voice, total = l.seconds || l.text.length * .075, spans = box.querySelectorAll('span');
  if (!l.audio) $('mic').textContent = 'Captions only. There is no Tamil voice sample yet';
  const mine = speech = { level: t => l.level ? l.level[Math.min(l.level.length - 1, t / .02 | 0)] : noise(t), start: performance.now() };
  if (silent) { mine.time = () => (performance.now() - mine.start) / 1000 * opt.speed; } else { const a = mine.audio = player(l.audio); a.volume = opt.volume; a.playbackRate = opt.speed; mine.time = () => a.currentTime; await a.play().catch(() => { mine.audio = null; mine.time = () => (performance.now() - mine.start) / 1000 * opt.speed; }); alive(s); }
  for (;;) {
    const t = mine.time(); let sum = 0, at = t / total * all; spans.forEach((e, i) => { e.className = sum + size[i] <= at ? 'said' : sum <= at ? 'now' : ''; sum += size[i]; });
    if (t >= total - .03 || mine.audio?.ended) break; await wait(s, 60);
  }
  spans.forEach(e => e.className = 'said'); if (speech === mine) speech = null; await wait(s, 350);
}
async function steps(s, n, each) { orb.steps = 0; set('executing', true); for (let i = 1; i <= n; i++) { await wait(s, each); orb.steps = Math.round(i * 5 / n); orb.wake(); } await wait(s, 400); }

/* ---- the approval window: always the same, and never drawn by the conversation ---- */
let expiry = 0;
function closeTrusted() { clearInterval(expiry); $('trusted').hidden = true; $('trusted').replaceChildren(); }
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };
function approve(s, title, rows) {
  set('approval');
  return ask(s, done => {
    const t = $('trusted'), h = el('h2', title), dl = el('dl'); h.id = 't-title';
    for (const [k, v, cls] of rows) dl.append(el('dt', k), el('dd', v, cls));
    const bar = el('div', '', 'timer'), fill = el('i'), left = el('small', 'Expires in 2:00'); bar.append(fill);
    const row = el('div', '', 'row'), no = el('button', 'Deny'), yes = el('button', 'Approve once', 'yes'); yes.disabled = true; setTimeout(() => { yes.disabled = false; }, 900); row.append(no, yes);
    t.replaceChildren(h, el('p', 'Eva\'s approval window. Separate from the conversation.', 'from'), dl, bar, left, row); t.hidden = false; no.focus();
    const end = v => { closeTrusted(); done(v); }, start = performance.now();
    expiry = setInterval(() => { const r = 120 - (performance.now() - start) / 1000; if (r <= 0) return end('expired'); fill.style.transform = `scaleX(${r / 120})`; left.textContent = `Expires in ${r / 60 | 0}:${String(r % 60 | 0).padStart(2, '0')}. Closing this window denies the request.`; }, 1000);
    no.onclick = () => end('denied'); t.onkeydown = e => { if (e.key === 'Escape') { e.stopPropagation(); end('denied'); } };
    yes.onclick = () => { row.remove(); t.append(hello('approve this exact request', v => end(v ? 'approved' : 'denied'))); };
  });
}
function hello(what, done) {
  const b = el('div', '', 'hello'), r = el('div', '', 'row'), no = el('button', 'As if canceled'), yes = el('button', 'As if it succeeded', 'yes'); r.append(no, yes);
  b.append(el('p', `Here Windows shows its own Windows Hello prompt to ${what}. The prototype doesn't imitate that prompt and never asks for a PIN.`), r); no.onclick = () => done(false); yes.onclick = () => done(true); setTimeout(() => yes.focus()); return b;
}
function open(what, next) {
  begin(); const t = $('trusted'), h = el('h2', 'Windows Hello needed'); h.id = 't-title'; t.replaceChildren(h, hello(what, ok => { closeTrusted(); if (ok) next(); })); t.hidden = false;
  t.onkeydown = e => { if (e.key === 'Escape') { e.stopPropagation(); closeTrusted(); } };
}

/* ---- scenes ---- */
const wake = async s => { clear(); if (SHUT.includes(state)) set('idle', true); set('activating'); await wait(s, 1300); };
const END = async (s, name = 'completed') => { set(name); await wait(s, 2600); set('idle', true); };
function call(steps_, at, bad, summary) {
  const c = $('call'); c.hidden = false; const ol = el('ol'); steps_.forEach((x, i) => ol.append(el('li', x, i < at ? 'done' : i === at ? (bad ? 'at bad' : 'at') : '')));
  c.replaceChildren(el('p', 'Simulation. No call is made and nothing is sent.', 'sim'), el('h2', 'Meena Raman'), el('p', 'Made-up contact, +91 00000 00000', 'who'), ol);
  if (summary) c.append(el('p', summary, 'sum')); place();
}
const CALL = ['Contact found', 'Message checked by you', 'Approved with Windows Hello', 'Calling', 'Ringing', 'Connected', 'Eva introduced herself', 'Message delivered', 'Call ended'];
async function phone(s, answers) {
  await wake(s); await hear(s, 'Call Meena and tell her I\'m running twenty minutes late');
  call(CALL, 0); await wait(s, 1300); call(CALL, 1);
  const verdict = await approve(s, 'Call Meena Raman on WhatsApp?', [['Who', 'Meena Raman, +91 00000 00000'], ['Eva says', LINES['en-intro'].text + ' ' + LINES['en-message'].text, 'exact'], ['Asked by', 'You, in this conversation'], ['Confirm with', 'Windows Hello'], ['Note', 'Simulation: no call will be made']]);
  if (verdict !== 'approved') { call(CALL, 2, true, verdict === 'expired' ? 'The request expired. No call was made.' : 'You denied it. No call was made.'); set('idle', true); return; }
  call(CALL, 3); set('executing', true); orb.steps = 1; orb.wake();
  const c = $('call'), hang = el('button', 'End call'); let ended = false; const endButton = () => { c.append(hang); hang.onclick = () => { ended = true; scene === s && run(hangUp); }; };
  const hangUp = async s2 => { cue('ended'); call(CALL, 8, true, 'You ended the call before the message was finished. Meena may have heard only part of it.'); await END(s2, 'idle'); };
  endButton(); await wait(s, 1300); call(CALL, 4); endButton();
  for (let i = 0; i < (answers ? 2 : 3); i++) { cue('ring'); await wait(s, 2300); }
  if (!answers) { cue('ended'); call(CALL, 4, true, 'No answer after three rings. The message was not delivered. Eva won\'t call again unless you ask.'); await END(s, 'error'); return; }
  call(CALL, 5); cue('connected'); endButton(); orb.steps = 3; await wait(s, 900);
  await say(s, 'en-intro', () => { call(CALL, 6); endButton(); }); $('you').textContent = 'Meena (simulated): Yes, go ahead.'; set('listening', true); $('mic').textContent = 'Pretending to listen to the call'; await wait(s, 1500);
  await say(s, 'en-message', () => { call(CALL, 7); endButton(); }); cue('ended'); call(CALL, 9, false, 'Connected for 24 seconds. Meena agreed to hear the message, and it was read out in full. She sent no reply.'); await END(s);
}
const SCENES = {
  english: ['English: today\'s reminders', async s => { await wake(s); await hear(s, 'What do I have left today?'); await say(s, 'en-greet'); set('idle', true); }],
  tanglish: ['Tanglish: a new reminder', async s => {
    await wake(s); await hear(s, 'Naalaikku kaalai 9 manikku team meeting remind pannu'); await say(s, 'tl-ask');
    const v = await approve(s, 'Create this reminder?', [['What', 'Team meeting', 'exact'], ['When', 'Tomorrow, 9:00 am'], ['Asked by', 'You, in this conversation'], ['Confirm with', 'Windows Hello']]);
    if (v !== 'approved') { $('caption').textContent = v === 'expired' ? 'The request expired. No reminder was created.' : 'Denied. No reminder was created.'; set('idle', true); return; }
    await steps(s, 3, 500); if (!$('reminders').dataset.more) { const li = el('li'); li.append(el('b', '9:00 am'), el('span', 'Team meeting, tomorrow')); $('reminders').append(li); $('reminders').dataset.more = 1; }
    set('completed'); await wait(s, 1300); await say(s, 'tl-done'); set('idle', true);
  }],
  tamil: ['Tamil: captions only', async s => { await wake(s); await hear(s, 'இன்று எனக்கு என்ன இருக்கிறது?', 'ta'); await say(s, 'ta-greet'); set('idle', true); }],
  call: ['WhatsApp call: answered', s => phone(s, true)],
  missed: ['WhatsApp call: no answer', s => phone(s, false)],
  tour: ['All twelve states', async s => { clear(); for (const n in STATES) { orb.steps = 0; set(n); for (let i = 0; i < 5; i++) { await wait(s, 520); orb.steps = i + 1; if (n === 'executing') orb.wake(); } } set('idle', true); }],
};

/* ---- controls ---- */
const stop = () => { if (SHUT.includes(state)) return; begin(); $('call').hidden = true; place(); set('idle', true); };
const shut = n => { begin(); clear(); set(n); };
$('stop').onclick = stop;
$('pause').onclick = () => state === 'paused' ? open('resume Eva', () => set('idle', true)) : shut('paused');
$('lock').onclick = () => state === 'locked' || state === 'lockdown' ? open(state === 'locked' ? 'unlock Eva' : 'leave lockdown', () => set('idle', true)) : shut('locked');
let held = false;
const talk = () => { if (held || SHUT.includes(state)) return; held = true; begin(); clear(); set('listening'); };
const release = () => { if (!held) return; held = false; if (state !== 'listening') return; run(async s => { cue('heard'); $('you').textContent = 'What do I have left today? (prepared question)'; log('me', 'What do I have left today?'); set('thinking', true); await wait(s, 1400); await say(s, 'en-greet'); set('idle', true); }); };
$('talk').onpointerdown = e => { $('talk').setPointerCapture(e.pointerId); talk(); }; $('talk').onpointerup = $('talk').onpointercancel = release;
$('talk').onkeydown = e => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); talk(); } }; $('talk').onkeyup = e => { if (e.key === ' ' || e.key === 'Enter') release(); }; $('talk').onblur = release;
addEventListener('keydown', e => { if (e.key === 'Escape') stop(); });
$('composer').onsubmit = e => { e.preventDefault(); const t = $('input').value.trim(); if (!t) return; $('input').value = ''; log('me', t); $('caption').textContent = 'This prototype can\'t answer typed questions. Choose a scene at the top.'; log('eva-says', $('caption').textContent); };
document.querySelectorAll('.nav button').forEach(b => { b.disabled = !b.hasAttribute('aria-current'); b.title = b.disabled ? 'Not part of this prototype' : ''; });
const pick = (id, set_, key) => { $(id).append(...Object.entries(set_).map(([k, v]) => { const b = el('button', v); b.setAttribute('role', 'radio'); b.dataset.k = k; b.onclick = () => choose(key, k); return b; })); };
function choose(key, k) { body.dataset[key] = k; const e = document.querySelector('.eva'); e.style.cssText = ''; if (body.dataset.mode === 'floating') { const m = $('scene'); e.style.left = m.clientWidth - e.offsetWidth - 48 + 'px'; e.style.top = m.clientHeight - e.offsetHeight - 76 + 'px'; } for (const [id, kk] of [['designs', 'design'], ['modes', 'mode']]) $(id).querySelectorAll('button').forEach(b => b.setAttribute('aria-checked', b.dataset.k === body.dataset[kk])); note(); place(); }
pick('designs', DESIGNS, 'design'); pick('modes', MODES, 'mode');
$('states').append(...Object.entries(STATES).map(([k, v]) => new Option(v.label, k))); $('scenes').append(...Object.entries(SCENES).map(([k, v]) => new Option(v[0], k)));
document.querySelector('.ladder').append(...Object.entries(STATES).map(([k, v]) => { const li = el('li', v.label); li.dataset.s = k; return li; }));
$('states').onchange = () => { const n = $('states').value; begin(); clear(); orb.steps = 3; set(n); }; $('play').onclick = () => run(SCENES[$('scenes').value][1]);
for (const k of ['fx', 'voice', 'captions', 'tamil', 'still', 'saver']) { $(k).checked = opt[k]; $(k).onchange = () => { opt[k] = $(k).checked; if (k === 'voice' && !opt.voice && speech?.audio) { const t = speech.audio.currentTime; speech.audio.pause(); speech.audio = null; const z = performance.now(); speech.time = () => t + (performance.now() - z) / 1000 * opt.speed; } if (k === 'fx' && !opt.fx) cueNow?.pause(); $('caption').hidden = !opt.captions; orb.still = opt.still; orb.saver = opt.saver; if (k === 'tamil') set(state, true); orb.wake(); }; }
for (const k of ['volume', 'speed']) $(k).oninput = () => { opt[k] = +$(k).value; if (speech?.audio) { speech.audio.volume = opt.volume; speech.audio.playbackRate = opt.speed; } };
orb.still = opt.still;
{ const g = document.querySelector('.grip'), e = document.querySelector('.eva'); let o = null; g.onpointerdown = ev => { if (body.dataset.mode !== 'floating') return; o = [ev.clientX - e.offsetLeft, ev.clientY - e.offsetTop]; g.setPointerCapture(ev.pointerId); }; g.onpointermove = ev => { if (!o) return; const m = $('scene'); e.style.left = Math.max(0, Math.min(m.clientWidth - e.offsetWidth, ev.clientX - o[0])) + 'px'; e.style.top = Math.max(0, Math.min(m.clientHeight - e.offsetHeight, ev.clientY - o[1])) + 'px'; }; g.onpointerup = () => o = null; }
addEventListener('resize', () => choose('mode', body.dataset.mode));
setInterval(() => { const t = orb.frame ? `Drawing, ${Math.round(orb.fps)} fps` : 'Drawing stopped'; if ($('meter').textContent !== t) $('meter').textContent = t; }, 500);
log('eva-says', 'Hello Sam. Choose a scene at the top to see how a conversation looks.');
const q = new URLSearchParams(location.hash.slice(1)); body.dataset.design = q.get('design') in DESIGNS ? q.get('design') : 'vaasal'; body.dataset.mode = q.get('mode') in MODES ? q.get('mode') : 'immersive';
choose('mode', body.dataset.mode); set(q.get('state') in STATES ? q.get('state') : 'idle', true);
