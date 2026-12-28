// EVA's sounds. Played through the normal Windows mixer; silent when muted, in silent mode, or while guarded.
'use strict';
const SOUNDS = { startup: 'Start-up', activate: 'Activation', listen: 'Listening started', heard: 'Listening stopped', recognised: 'Command recognised', confirm: 'Confirmation needed', done: 'Task completed', failed: 'Task failed', reminder: 'Reminder', lock: 'Lock', unlock: 'Unlock', shutdown: 'Shutdown' };
const SOUND_THEMES = { cinematic: ['Cinematic', 'Glass tones and a low swell in a wide room.'], minimal: ['Minimal', 'Short, soft single notes. The quietest set.'], professional: ['Professional', 'Struck wood. Warm, dry and brief.'] };
const sound = {
  theme: 'cinematic', volume: .6, voiceVolume: .8, muted: false, silent: false, off: new Set(), live: new Set(), last: '',
  url: (theme, name) => (window.EMBED || {})[`audio/${theme}/${name}.wav`] || `audio/${theme}/${name}.wav`,
  // preview: a play button on the review page, so it ignores silent mode but not mute
  play(name, { theme = this.theme, preview = false } = {}) { this.last = name; if (this.muted || (!preview && (this.silent || this.off.has(name)))) return null; const a = new Audio(this.url(theme, name)); a.volume = this.volume; this.live.add(a); a.onended = () => this.live.delete(a); a.play().catch(() => this.live.delete(a)); return a; },
  hush() { for (const a of this.live) a.pause(); this.live.clear(); },
};
