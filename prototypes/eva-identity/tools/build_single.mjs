// Puts styles, scripts, fonts, sounds and icon into one HTML file.
import fs from 'node:fs'; import path from 'node:path';
const root = path.resolve(import.meta.dirname, '..'), r = f => fs.readFileSync(path.join(root, f)), b64 = (f, t) => `data:${t};base64,${r(f).toString('base64')}`; let h = r('index.html').toString();
h = h.replace(/<link rel="icon" href="([^"]+)">/, (_, f) => `<link rel="icon" href="${b64(f, 'image/svg+xml')}">`).replace(/<link rel="stylesheet" href="([^"]+)">/g, (_, f) => `<style>\n${r(f).toString().replace(/url\(\.\.\/([^)]+)\)/g, (_, u) => `url(${b64(u, 'font/ttf')})`)}</style>`);
const sounds = {}; for (const t of fs.readdirSync(path.join(root, 'audio'))) for (const f of fs.readdirSync(path.join(root, 'audio', t))) sounds[`audio/${t}/${f}`] = b64(`audio/${t}/${f}`, 'audio/wav');
let first = true; h = h.replace(/<script src="([^"]+)"><\/script>/g, (_, f) => { const s = `${first ? `<script>window.EMBED=${JSON.stringify(sounds)};</script>\n` : ''}<script>\n${r(f).toString().replace(/<\/script/g, '<\\/script')}</script>`; first = false; return s; });
if (/(src|href)="(?!data:)[^"#$]+\.(js|css|svg|ttf|wav)"/.test(h)) throw Error('something is still linked'); const out = path.join(root, 'eva-identity-single-file.html'); fs.writeFileSync(out, h); console.log((h.length / 1048576).toFixed(1), 'MB');
