# EVA identity prototype

Open `index.html` in Chrome or Edge. `eva-identity-single-file.html` is the same thing in one file.
Nothing needs installing, and it works without the internet.

- **F2** hides the review controls so you see EVA as a user would. F2 brings them back. F11 fills the screen.
- **Alt+E** opens quick ask. The real app uses Win+Alt+E, which a web page can't receive.
- **Ctrl+.** stops, **Ctrl+L** locks, **Esc** denies or closes.

Everything shown is made up. The page has no microphone, camera, screen, file or network access.

| Folder | Contents |
|---|---|
| `docs` | Design, technical recommendation, measured performance |
| `logos` | Five marks as SVG: static, small, light, dark, one colour, icons, animated |
| `audio` | Three sound sets as WAV |
| `shaders` | The 3D shaders in readable form (`js/shaders.js` is the packed copy the page uses) |
| `shots` | Screenshots |
| `fonts` | Mukta Malar and its licence |
| `tools` | The scripts that made and checked all of this |

Checks: `node tools/checks.mjs <empty folder>` and `node tools/contrast.mjs`. They need Node and Chrome.
