# Technical recommendation

For the later production step. Nothing here has been built into the app.

## What the prototype uses

Plain WebGL 2 with its own shaders and shapes calculated in code. No framework, no build step, no downloaded library. The renderer, cores and shaders together are about 60 KB.

| Option | Finding |
|---|---|
| **WebGL 2 with own shaders** | Chosen. Real depth, anti-aliasing, reflections and controlled glow; runs at 60 pictures a second on the integrated graphics (see PERFORMANCE.md) |
| Three.js | Not tested, because it needs a download you haven't approved. It would add a library to carry out work the shaders here already do |
| SVG | Used for the marks, icons, side lines and the quick ask emblem. Not suited to the 3D cores |
| Pre-rendered video | Rejected: it can't follow a voice or show real progress |
| Qt with OpenGL | The route I recommend for the app. The earlier orb, measured on this PC, used about 14% of one processor core at 30 frames a second and nothing when still. These cores have not been measured in Qt |
| Qt's own 2D painter | Rejected: it used about half a processor core for the earlier orb |

## Recommended route for the app

1. Keep EVA in Python and Qt. Don't embed a browser: it would add memory and a much larger attack surface.
2. Draw the core in a `QOpenGLWidget`, or in a Qt Quick shader item. The shaders move over nearly unchanged; the shape builders and springs need rewriting in Python, with the vertex data built once at start.
3. Keep the rules that make it cheap: one drawing surface that moves between windows, no drawing once a state settles, none while hidden, minimised or locked, and automatic detail reduction. Use 30 pictures a second for long states and 60 for transitions.
4. Ask for the integrated graphics, so the RTX 2050's 4 GB stays free for voice models.
5. Read Windows' battery saver, reduced-motion and high-contrast settings instead of asking for them. Offer a flat emblem when 3D isn't available, as this prototype does.
6. Take the core's state only from the existing trusted services. The picture must never decide anything: approval stays in its separate window.

## Risks to check first

- The cost of these cores in Qt. Measure one core on this PC before converting the other parts.
- Python's work for each frame. If it is too slow, build the matrices in the shaders.
- Text rendering: Bahnschrift and Nirmala UI exist only on Windows.
- Screen readers: the core is hidden from them, and every state is announced in words. This hasn't been tested with a real screen reader.

## Security

The prototype follows the existing rules but proves nothing about the app. Its Windows Hello is a labelled stand-in. The real app's tests remain the evidence for E0 and E1a.
