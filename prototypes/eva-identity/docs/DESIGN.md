# EVA identity: design documentation

Prototype of 28 December 2026. Simulated data only. This replaces the earlier Vaasal, Izhai and Pulli designs, which are kept unchanged in `prototypes/e1b`.

## The idea

EVA looks like a precise instrument, not a decoration. Each core is a machine whose parts mean something: a ring that shows privacy, plates that show progress, bars that show a voice. One slanted cut, taken from the letters of the name, returns in the marks, the main buttons and the finished-step markers. Everything around the core stays quiet.

## Marks

| | Name | Idea | Best at | Weak at |
|---|---|---|---|---|
| A | Keystone | A hexagon cut twice by light; the cuts leave an E | 16 px, one colour | Hexagon-with-a-letter marks are common |
| B | Ignition | An open ring around a shard of light | Large, animated | The shard gets small at 16 px |
| C | Interlock | Two open rings passing through each other | Metal, 3D | Narrow; the weakest at 16 px |
| D | **Axis** (recommended) | An E and its mirror image along a line of light | In the turning core, symmetrical in every layout | Read as an emblem first, a letter second |
| E | Vector | The bars of an E cut by the V that follows it | Beside the name | Looks more like a logo for a transport firm |

Each has files for dark and light backgrounds, white, black, small sizes, a Windows icon, an Android icon, a lock-up with the name, and two animated reveals: see `logos/`. The word EVA is drawn, not typed, so it needs no font.

**No trademark search has been done.** Have a professional do one before commercial use.

## Cores

| | Core | At rest | Listening | Thinking | Speaking | Locked |
|---|---|---|---|---|---|---|
| A | **Holographic Reactor** (recommended) | Rings slightly tilted | Rings turn to face you and line up | Rings separate in depth and turn independently | Plates spread, bars follow the voice | Rings close round the emblem |
| B | Quantum Gyroscope | Three rings at rest on their pivots | All three align | Each ring swings on its own axis | Rings widen, field lines move | Rings nest round the emblem |
| C | Neural Helix | Three bands along a line | The line bends into a ring | The ring folds and winds tighter | Runs straight, moves with the voice | A tight ring round the emblem |
| D | Holographic Iris | Partly open | Opens wide | Closes down to concentrate | Opens and moves with the voice | Shuts; the emblem sits on the blades |
| E | Adaptive Core | A soft solid | Becomes a dish | A twisted block | Waves run through it | A sealed block with the emblem |

I recommend A because its parts can carry real information (privacy, progress, voice), it stays readable at 80 pixels, and the mark sits naturally at its centre. B is the strongest alternative and the most dramatic in motion.

## States

Every state has its own shape or movement, an icon and words, so colour is never the only sign.

| State | Words on screen | Movement |
|---|---|---|
| Idle | Ready | Slow drift, then still. Nothing is drawn once it settles |
| Activating | Starting | Line, rings, core, emblem, ready: 2 s, or 0.6 s when repeated |
| Listening | Listening (simulated, microphone off) | Parts align, bars follow the words |
| Thinking | Thinking | Parts move independently, blue to violet |
| Speaking | Speaking | Follows the voice; captions light up word by word |
| Executing | Working | The lit part of the ring is the share of steps finished |
| Awaiting approval | Waiting for your approval | Still, amber |
| Success | Done | One green pulse |
| Error | Something went wrong | Parts slip out of line, red |
| Paused | Paused | Movement and light fade out |
| Locked | Locked | Closes round the emblem |
| Lockdown | Lockdown | Closed, with two outer guard rings |

## Experiences

- **Control centre:** the core is the focus. Reminders and the current action hang on fine lines that lead to its rings.
- **Floating assistant:** a small core you can drag, snap to edges, resize and fade. Mute, Stop and Pause stay visible while it is small.
- **Workspace:** conversation in the middle, code and documents at the side, with task steps and permissions one click away.
- **Quick ask:** a command bar for the keyboard. Its emblem moves instead of a full core, so it needs no 3D.

## Tokens

All colours, spacing, radii and timings are in `js/theme.js`; styles read them as CSS variables. Themes: Arc Blue, Royal Violet, Solar Gold, Arctic (light), Stealth. Your palette was kept, with two changes for contrast: error red is lighter (`#FF6B7A`), and the light theme has a darker blue (`#006F92`). `node tools/contrast.mjs` checks 23 colour pairs in each theme; all reach at least 4.5 to 1.

## Type

- **Mukta Malar** (SIL Open Font Licence, included) for reading, in English and Tamil.
- **Bahnschrift** for headings and labels, and **Nirmala UI** for digits. Both come with Windows and are only named, never copied into this folder. A version for Android or a website needs a freely licensed replacement.

## Sound

Three sets of twelve sounds, all calculated by `tools/make_sounds.mjs` from sine waves and filtered noise. The motif follows the name: E, then B (its fifth, V in chord notation), then A. Rising phrases open, falling phrases close, and "confirmation needed" stays unresolved until you answer. The longest is 2.6 seconds; all peak well below full volume.

## Voice

Not chosen. Replies can be read by a voice already on the PC, clearly labelled as a stand-in and off by default. Voices that would send text to a server are refused. This PC has no Tamil voice, so Tamil is shown as captions.

## What is simulated

Everything. There is no microphone, camera, screen, file or network access: the page's own security policy blocks all connections. Windows Hello appears as a plain stand-in that says it checks nothing and never asks for a PIN.
