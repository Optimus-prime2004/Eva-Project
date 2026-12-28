// Screenshots and checks of the prototype in a hidden Chrome with its own empty profile.
// node shoot.mjs <profile folder> <output folder> <jobs.json>
import { spawn } from 'node:child_process'; import { readFileSync, writeFileSync } from 'node:fs'; import { pathToFileURL } from 'node:url'; import path from 'node:path';
const [profile, out, jobs] = process.argv.slice(2), page = pathToFileURL(path.resolve(import.meta.dirname, '../index.html')).href;
const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--mute-audio', '--autoplay-policy=no-user-gesture-required', '--disable-background-networking', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const url = await new Promise(ok => { let s = ''; chrome.stderr.on('data', d => { s += d; const m = s.match(/ws:\/\/\S+/); if (m) ok(m[0]); }); });
const port = new URL(url).port, tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'), ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(ok => ws.onopen = ok);
let id = 0; const open = new Map(); ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { open.get(d.id)(d); } else if (d.method === 'Runtime.exceptionThrown') console.log('PAGE ERROR', d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text); else if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') console.log('LOG', d.params.entry.text); };
const send = (method, params = {}) => new Promise(ok => { open.set(++id, ok); ws.send(JSON.stringify({ id, method, params })); }), sleep = ms => new Promise(r => setTimeout(r, ms));
await send('Runtime.enable'); await send('Log.enable'); await send('Page.enable');
for (const j of JSON.parse(readFileSync(jobs))) {
  const [w, h] = j.size || [1366, 768]; await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: j.scale || 1, mobile: false });
  if (j.url !== undefined) { await send('Page.navigate', { url: 'about:blank' }); await send('Page.navigate', { url: page + '#' + j.url }); await sleep(900); }
  if (j.js) { const r = await send('Runtime.evaluate', { expression: j.js, awaitPromise: true, returnByValue: true, userGesture: true }); if (r.result.exceptionDetails) console.log('JS', r.result.exceptionDetails.exception?.description); if (r.result.result?.value !== undefined) console.log(j.name || '', JSON.stringify(r.result.result.value)); }
  await sleep(j.wait ?? 1200);
  if (j.shot) { const r = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync(path.join(out, j.shot + '.png'), Buffer.from(r.result.data, 'base64')); }
}
await send('Browser.close').catch(() => {}); chrome.kill(); process.exit(0);
