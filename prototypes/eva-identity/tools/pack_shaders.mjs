// The shaders live in shaders/. A page opened from a folder can't read them, so this packs them into js/shaders.js.
import fs from 'node:fs'; import path from 'node:path';
const dir = path.resolve(import.meta.dirname, '../shaders'), out = {};
for (const f of fs.readdirSync(dir)) out[f] = fs.readFileSync(path.join(dir, f), 'utf8');
fs.writeFileSync(path.resolve(dir, '../js/shaders.js'), '// Made by tools/pack_shaders.mjs from shaders/. Edit those files, not this one.\nwindow.SHADERS = ' + JSON.stringify(out, null, 1) + ';\n');
