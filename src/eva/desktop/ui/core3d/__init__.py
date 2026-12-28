"""Eva's core in three dimensions: solid rings, light and controlled glow, drawn by the GPU.

It draws into a picture of its own, which widgets then paint like any other. So windows need no
OpenGL, one renderer serves them all, and a PC without OpenGL 3.3 simply gets the drawn version.
"""
