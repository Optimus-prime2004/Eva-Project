// How EVA behaves in this prototype: states, approvals, and the controls that always win.
// Everything is simulated. There is no microphone, camera, screen, network or file access in this code.
'use strict';
class Ended extends Error {}
const STATES = {
  idle: ['Ready', 'ready', 'Ready'], activating: ['Starting', 'spark'], listening: ['Listening', 'mic'], thinking: ['Thinking', 'think'], speaking: ['Speaking', 'voice'], executing: ['Working', 'work'],
  approval: ['Waiting for your approval', 'hand', 'Approval'], success: ['Done', 'check'], error: ['Something went wrong', 'alert', 'Error'], paused: ['Paused', 'pause'], locked: ['Locked', 'lock'], lockdown: ['Lockdown', 'shield'],
};
const eva = {
  name: 'Valliappan', state: 'idle', guard: null, privacy: false, voice: false, rate: 1, log: [], said: null, action: null, approval: null, hello: null, view: null, run: null, typed: '', draft: '',
  reminders: [], activity: [], listeners: new Set(), booted: false,
  on(f) { this.listeners.add(f); }, emit(what = 'all') { for (const f of this.listeners) f(what); },
  reset() { const at = (h, m, d = 0) => { const t = new Date(); t.setDate(t.getDate() + d); t.setHours(h, m, 0, 0); return t; }; this.reminders = [{ text: 'Call the bike workshop', at: at(18, 30, new Date().getHours() >= 18 ? 1 : 0) }, { text: 'Water the balcony plants', at: at(7, 0, 1) }]; this.log = []; this.activity = []; this.view = null; this.said = null; },
  part() { const h = new Date().getHours(); return h < 5 ? 'evening' : h < 12 ? 'morning' : h < 17 ? 'afternoon' : 'evening'; },
  hi() { return `Good ${this.part()}${this.name ? ', ' + this.name : ''}.`; },
  note(text) { this.activity.unshift({ at: new Date(), text }); },
  to(state, progress = 0) { this.state = state; stage.talk = 0; stage.state(state, progress); this.emit(); },

  // ---- a run: one conversation or task that Stop, Pause or Lock can end at any moment
  async play(job, { typed = '' } = {}) {
    if (this.guard) return 'blocked'; this.end(); const run = this.run = { over: false, stops: new Set() }; this.typed = typed; let how = 'finished';
    try { await job(this); } catch (e) { if (!(e instanceof Ended)) { console.error(e); if (this.run === run) { this.to('error'); this.say_('Something in this prototype failed. Try another example.'); } } how = 'ended'; }
    if (this.run === run) { this.run = null; if (this.state === 'speaking' || this.state === 'listening' || this.state === 'thinking' || this.state === 'activating') this.to('idle'); this.emit(); } return how;
  },
  end() { const r = this.run; this.run = null; if (r) { r.over = true; for (const f of [...r.stops]) f(); } this.quiet(); this.approval?.close('canceled'); this.hello?.close(false); this.approval = this.hello = this.action = null; },
  quiet() { stage.talk = 0; sound.hush(); if ('speechSynthesis' in window) speechSynthesis.cancel(); },
  live(run = this.run) { if (!run || run.over || run !== this.run) throw new Ended(); return run; },
  wait(ms) { const run = this.live(); return new Promise((ok, no) => { const stop = () => { clearTimeout(t); run.stops.delete(stop); no(new Ended()); }, t = setTimeout(() => { run.stops.delete(stop); run.over ? no(new Ended()) : ok(); }, ms / this.rate); run.stops.add(stop); }); },

  // ---- the owner's four controls. They act at once and never ask anything first
  stop() { const had = !!this.run; this.end(); if (this.guard) return; if (had) { this.add('note', 'Stopped. Nothing more will happen.'); this.note('Stopped by you'); } this.to('idle'); },
  shut(kind) { const was = this.guard; if (was === 'lockdown' || (was === 'locked' && kind === 'paused') || was === kind) return; this.end(); this.guard = kind; this.said = null; this.draft = ''; this.view = kind === 'paused' ? this.view : null; this.note({ paused: 'Paused by you', locked: 'Locked', lockdown: 'Lockdown started' }[kind]); this.to(kind); if (kind !== 'paused') sound.play('lock'); },
  // Leaving any of them needs Windows Hello; here that is only a labelled stand-in
  async release() { const kind = this.guard; if (!kind || this.hello) return; const ok = await this.ask({ paused: 'resume EVA', locked: 'unlock EVA', lockdown: 'leave lockdown' }[kind]); if (!ok || this.guard !== kind) return; this.guard = null; this.note({ paused: 'Resumed', locked: 'Unlocked', lockdown: 'Lockdown ended' }[kind]); this.to('idle'); if (kind !== 'paused') { sound.play('unlock'); stage.boot(.6); } },
  // Turning private mode on is instant. Turning it off needs Windows Hello
  async private(on) { if (on) { this.privacy = true; this.note('Private mode on'); this.emit(); } else if (this.privacy && !this.hello && !this.guard && await this.ask('turn off private mode')) { this.privacy = false; this.note('Private mode off'); } this.emit(); },
  ask(why) { return new Promise(ok => { this.hello = { why, close: v => { this.hello = null; ok(v); this.emit(); } }; this.emit(); }); },

  // ---- what a run can do
  add(who, text, more = {}) { this.log.push({ who, text, at: new Date(), ...more }); if (this.log.length > 60) this.log.shift(); this.emit(); },
  say_(text) { this.said = { who: 'eva', words: text.split(' '), n: 1e9, text }; this.add('eva', text); },
  async words(who, text, lang, pace, gated) { const words = text.split(/\s+/), c = this.said = { who, words, n: 0, lang, text }; this.emit(); for (let i = 0; i < words.length; i++) { this.live(); c.n = i + 1; stage.talk = gated; if (!stage.limits().still) stage.wake(); this.emit('word'); const w = words[i], len = [...w.replace(/[\u0B80-\u0BFF]/g, 'xx')].length; await this.wait((90 + Math.min(12, len) * 34) * pace); if (/[.?!,:]$/.test(w)) { stage.talk = 0; await this.wait(/,|:$/.test(w) ? 110 : 260); } } stage.talk = 0; },
  async hear(text, lang = 'en') { this.live(); this.action = null; if (this.typed) { const t = this.typed; this.typed = ''; this.said = null; this.add('you', t, { lang }); return; } this.to('listening'); sound.play('listen'); await this.wait(420); await this.words('you', text, lang, .9, .8); sound.play('heard'); this.add('you', text, { lang }); await this.wait(260); },
  async think(ms = 1100) { this.live(); this.to('thinking'); await this.wait(ms); },
  // secret: personal content. In private mode it is shown and never spoken
  async say(text, { lang = 'en', secret = false } = {}) {
    this.live(); this.add('eva', text, { lang }); if (secret && this.privacy) { this.to('idle'); this.said = { who: 'eva', words: text.split(/\s+/), n: 1e9, lang, text, silent: true }; this.emit(); await this.wait(700 + text.length * 28); return; }
    this.to('speaking'); const v = this.voice && this.pick(lang); if (!v) { await this.words('eva', text, lang, 1, 1); await this.wait(250); return; }
    const run = this.live(), words = text.split(/\s+/), c = this.said = { who: 'eva', words, n: 0, lang, text }; this.emit();
    await new Promise((ok, no) => { const u = new SpeechSynthesisUtterance(text); u.voice = v; u.lang = v.lang; u.rate = .95 * this.rate; u.volume = sound.muted ? 0 : sound.voiceVolume; const stop = () => { run.stops.delete(stop); no(new Ended()); }, fin = () => { if (run.stops.delete(stop)) ok(); }; run.stops.add(stop); u.onboundary = e => { if (e.name === 'word' || !e.name) { c.n = text.slice(0, e.charIndex + 1).split(/\s+/).length; stage.talk = 1; this.emit('word'); } }; u.onend = u.onerror = fin; stage.talk = 1; stage.wake(); speechSynthesis.speak(u); }); c.n = words.length; stage.talk = 0; this.emit('word'); await this.wait(250);
  },
  // Only voices installed on this PC. Browser voices that send text to a server are refused.
  pick(lang) { if (!('speechSynthesis' in window)) return null; const l = speechSynthesis.getVoices().filter(v => v.localService), want = lang === 'ta' ? /^ta/ : /^en/; if (lang === 'ta') return l.find(v => want.test(v.lang)) || null; const e = l.filter(v => want.test(v.lang)); return e.find(v => /IN/.test(v.lang) && /Heera|Neerja|female/i.test(v.name)) || e.find(v => /Zira|Hazel|Susan|Aria|Jenny|female/i.test(v.name)) || e[0] || null; },
  // steps: [label, ms]. Progress is the number of steps finished, never an invented percentage
  async work(title, steps, { fail = -1 } = {}) { this.live(); const a = this.action = { title, steps: steps.map(s => s[0]), done: 0 }; this.to('executing', 0); for (let i = 0; i < steps.length; i++) { await this.wait(steps[i][1]); if (i === fail) { this.action = { ...a, failed: i }; return false; } a.done = i + 1; stage.state('executing', a.done / steps.length); this.emit(); } await this.wait(450); return true; },
  // The approval. The exact text is frozen here, and an answer after the end counts for nothing
  async approve({ title, rows, from = 'You asked for this', note = '', hello = true, seconds = 120 }) {
    const run = this.live(); this.said = null; const fixed = Object.freeze({ title, rows: Object.freeze(rows.map(r => Object.freeze([...r]))), from, note, hello }); const res = await new Promise(ok => { const ap = this.approval = { ...fixed, ends: Date.now() + seconds * 1000, ready: Date.now() + 1200, open: true, close: v => { if (!ap.open) return; ap.open = false; clearInterval(tick); run.stops.delete(stop); if (this.approval === ap) this.approval = null; ok(v); this.emit(); } }; const stop = () => ap.close('canceled'), tick = setInterval(() => { if (Date.now() >= ap.ends) { this.hello?.close(false); ap.close('expired'); } else this.emit('tick'); }, 250); run.stops.add(stop);
      ap.yes = async () => { if (!ap.open || Date.now() < ap.ready || this.hello) return; if (hello && !await this.ask(title.toLowerCase())) { if (ap.open) ap.close('unverified'); return; } if (ap.open && Date.now() < ap.ends) ap.close('approved'); }; ap.no = () => { this.hello?.close(false); ap.close('denied'); }; this.to('approval'); sound.play('confirm'); });
    this.live(run); this.note({ approved: 'Approved once: ', denied: 'Denied: ', expired: 'Expired: ', unverified: 'Not confirmed: ', canceled: 'Canceled: ' }[res] + title); if (res !== 'approved') { const why = { denied: 'You denied it, so nothing was done.', expired: 'The request ran out of time, so nothing was done.', unverified: 'It wasn\u2019t confirmed, so nothing was done.' }[res]; this.add('result', why, { tone: 'stop' }); this.said = { who: 'eva', words: why.split(' '), n: 1e9, text: why }; this.to('idle'); throw new Ended(); } return true;
  },
  async done(text) { this.live(); this.action = null; this.to('success'); sound.play('done'); this.add('result', text, { tone: 'ok' }); this.said = { who: 'eva', words: text.split(' '), n: 1e9, text, sim: true }; this.note(text); this.emit(); await this.wait(2600); this.to('idle'); },
  async fail(text, fixes = []) { this.live(); this.to('error'); sound.play('failed'); this.add('result', text, { tone: 'err' }); this.said = { who: 'eva', words: text.split(' '), n: 1e9, text, fixes }; this.note(text); this.emit(); },
  show(view) { this.live(); this.view = view; this.emit(); },
  async wakeUp(first) { this.to('activating'); sound.play(first ? 'startup' : 'activate'); stage.boot(first ? 2 : .6); await this.wait(first ? 1900 : 620); },
};
