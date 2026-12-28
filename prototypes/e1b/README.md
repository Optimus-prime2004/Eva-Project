# E1b design prototype

A page that acts out three designs for Eva. It is separate from the app: it has no microphone, no AI, no network, no reminders and no calls. All names, reminders and numbers are made up.

## Open it

Double-click `index.html` (Chrome or Edge). From PowerShell in the project folder:

    start prototypes\e1b\index.html

The pale strip at the top belongs to the prototype, not to Eva.

| Control | What it does |
|---|---|
| A, B, C | The three designs |
| Full screen, Floating, Workspace, Quick ask | The four modes. Drag the floating window by its top edge |
| State | Shows one of the twelve states |
| Play | Acts out a scene: English, Tanglish, Tamil, a call that is answered, a call that isn't, or all states |
| Options | Sound effects, voice, volume, speed, captions, Tamil labels, less motion, battery saver |

Escape stops everything. Hold to talk works with the mouse, Space or Enter, and always plays the same prepared question.

## Files

| File | Purpose |
|---|---|
| `orb.js` | The kolam in 3D, its twelve states and three treatments (WebGL 2, no libraries) |
| `app.js`, `style.css`, `index.html` | Behaviour, the three layouts, the page |
| `audio/cues/` | Twelve original sounds, computed by `tools/make_cues.py` |
| `audio/voice/`, `assets.js` | Placeholder speech and the packed files. Not in git, because a Windows voice made the speech |
| `tools/build_assets.py` | Packs fonts, cues and speech into `assets.js` |
| `tools/bench_qt.py` | Measures the same drawing inside Qt |
| `tools/shoot.mjs` | Takes the pictures in `shots/` with a hidden Chrome |

If `assets.js` is missing, run `tools\make_voice_samples.ps1` and then `tools\build_assets.py`.
