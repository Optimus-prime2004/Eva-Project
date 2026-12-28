# Performance results

Measured on 28 December 2026 on this PC (12th Gen Intel(R) Core(TM) i5-12450HX, 12 threads) in a visible Chrome window at 1536 × 730, 125% scaling, drawing on the integrated Intel graphics. Each value is one run of 2 to 10 seconds, with other programs open.

"EVA's page" counts Chrome's page and graphics processes. "All of Chrome" also includes its own housekeeping, which used 1.34% and 1.87% of one core with an empty tab.

## At rest

| Resting state | EVA’s page, % of one core | All of Chrome, % of one core | All of Chrome, % of the whole PC | Pictures drawn |
| --- | --- | --- | --- | --- |
| Ready, settled | 0.02 | 0.21 | 0.02 | 0 |
| Locked, settled (1) | 0.20 | 0.27 | 0.02 | 0 |
| Locked, settled (2) | 0.02 | 0.32 | 0.03 | 0 |
| Locked, settled (3) | 0.67 | 1.78 | 0.15 | 0 |
| Minimised while thinking | 0.03 | 1.02 | 0.09 | 0 |

## Moving

| Active state | Pictures a second | EVA’s page, % of one core | Same, % of the whole PC | Graphics time for each picture | Pixels |
| --- | --- | --- | --- | --- | --- |
| Reactor speaking, 60 a second | 60.2 | 41.2 | 3.4 | 3.6 ms | 790 × 790 |
| Reactor speaking, 30 a second | 30.1 | 24.6 | 2.0 | 4.4 ms | 790 × 790 |
| Reactor speaking, 15 a second | 15.0 | 13.5 | 1.1 | 4.7 ms | 790 × 790 |
| Reactor thinking, high detail | 60.6 | 45.7 | 3.8 | 4.3 ms | 796 × 796 |
| Reactor thinking, low detail | 60.5 | 45.9 | 3.8 | 1.7 ms | 446 × 446 |
| Gyroscope thinking, high detail | 60.5 | 37.3 | 3.1 | 3.4 ms | 796 × 796 |
| Gyroscope thinking, low detail | 60.4 | 40.6 | 3.4 | 1.9 ms | 446 × 446 |
| Helix thinking, high detail | 60.7 | 43.2 | 3.6 | 2.9 ms | 796 × 796 |
| Helix thinking, low detail | 60.1 | 40.9 | 3.4 | 1.6 ms | 446 × 446 |
| Iris thinking, high detail | 60.7 | 48.3 | 4.0 | 4.4 ms | 796 × 796 |
| Iris thinking, low detail | 60.0 | 46.2 | 3.9 | 2.5 ms | 446 × 446 |
| Adaptive thinking, high detail | 60.8 | 45.7 | 3.8 | 6.1 ms | 796 × 796 |
| Adaptive thinking, low detail | 60.1 | 35.7 | 3.0 | 1.9 ms | 446 × 446 |

## Against the targets

| Target | Result |
|---|---|
| 60 pictures a second when active | Met by all five cores at high detail in this window size |
| Under 1% of one core at rest | Met by EVA's page in every run (highest 0.67%). All of Chrome together went above 1% in some runs, as it also did with an empty tab. An earlier, unsplit run read 3.42% while locked |
| No drawing when hidden, minimised or settled | Met: 0 pictures |
| 30 and 15 a second, still mode, battery saver | Work, and are checked automatically |
| No memory leak | Page memory after three rounds of 150 core and layout changes: 1.6, 1.7, 1.8 MB |
| Low graphics memory | About 37 MB of drawing surfaces at high detail. Calculated, not measured |
| Dedicated graphics left free | Chrome chose the Intel graphics, as the page asks |

## What this means

- 60 a second is smooth but not free: 35% to 48% of one core, 3% to 4% of the whole PC. I recommend 30 a second for long thinking and speaking in the app, and 60 for the short transitions.
- Lower detail saves graphics time but hardly any processor time. The frame rate is what saves the processor.
- Automatic mode lowers detail after 50 slow pictures, then drops to 30 a second. This PC never needed it, so the steps are checked with made-up slow timings only, not on a slow machine.

## Not measured

Battery use, full screen at 2560 × 1440, the RTX 2050, long sessions over hours, and these cores inside the Qt app.
