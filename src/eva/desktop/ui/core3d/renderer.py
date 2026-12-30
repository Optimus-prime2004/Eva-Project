"""A small OpenGL 3.3 renderer that ends in a QImage.

The scene is drawn with real light values and smooth edges, a few smaller copies of it make the
glow, and a last pass maps the result to colours, like a photograph.
"""

from __future__ import annotations

import time
from array import array
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import ClassVar

from PySide6.QtCore import QSize
from PySide6.QtGui import (
    QImage,
    QMatrix4x4,
    QOffscreenSurface,
    QOpenGLContext,
    QSurfaceFormat,
    QVector2D,
    QVector3D,
)
from PySide6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLFramebufferObject,
    QOpenGLFramebufferObjectFormat,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLVertexArrayObject,
)

from eva.desktop.ui.core3d.shapes import move

type Value = float | int | QVector2D | QVector3D | QMatrix4x4 | list[float]
type Values = Mapping[str, Value]
type _Targets = tuple[list[QOpenGLFramebufferObject], list[QOpenGLFramebufferObject]]

_FLOAT, _TRIANGLES, _STRIP = 0x1406, 0x0004, 0x0005
_BLEND, _DEPTH, _TEXTURE = 0x0BE2, 0x0B71, 0x0DE1
_ONE, _ONE_MINUS_ALPHA = 1, 0x0303
_CLEAR = 0x4000 | 0x0100
_RGBA16F, _RGBA8 = 0x881A, 0x8058
_LINEAR, _EDGE = 0x2601, 0x812F
_TEXTURE0 = 0x84C0
_TEXTURES = ("uTex", "uBloom")
KEPT_SIZES = 2
_EYE = 6.6  # how far away the camera stands


@dataclass(frozen=True)
class Quality:
    scale: float  # of the widget's own pixels
    samples: int
    glows: int


QUALITIES = {
    "high": Quality(1.0, 4, 6),
    "medium": Quality(0.8, 4, 5),
    "low": Quality(0.62, 2, 4),
}


TRY_AGAIN = 30.0  # seconds after making it failed


class NoGraphicsError(RuntimeError):
    """This PC, or this session, can't draw the core in three dimensions."""


@dataclass
class Mesh:
    vao: QOpenGLVertexArrayObject
    buffer: QOpenGLBuffer
    count: int
    mode: int


def _source(name: str) -> str:
    return (files(__package__) / "shaders" / name).read_text(encoding="utf-8")


class Renderer:
    """One for the whole app; ``shared`` makes it when it is first needed."""

    _shared: ClassVar[Renderer | None] = None
    _failed: ClassVar[bool] = False
    _let_go: ClassVar[bool] = False
    _failed_at: ClassVar[float] = 0.0

    @classmethod
    def shared(cls) -> Renderer | None:
        if cls._shared is None and cls._may_try():
            try:
                cls._shared, cls._failed = cls(), False
            except NoGraphicsError:
                cls._failed, cls._failed_at = True, time.monotonic()
        return cls._shared

    @classmethod
    def _may_try(cls) -> bool:
        """If it worked before, the driver may only have been busy: later once more."""
        return not cls._failed or (cls._let_go and time.monotonic() - cls._failed_at > TRY_AGAIN)

    @classmethod
    def usable(cls) -> bool:
        """Whether there is one, or was one that can be made again. Makes none itself."""
        return cls._shared is not None or (cls._let_go and not cls._failed)

    @classmethod
    def let_go(cls) -> None:
        """Nothing has moved for a while. Intel's driver keeps two threads awake for as long as a
        context exists, about 0.7 % of a core with nothing drawn; making it again takes 0.1 s."""
        if cls._shared is not None:
            cls._shared.close()
            cls._shared, cls._let_go = None, True

    @classmethod
    def close_shared(cls) -> None:
        """Before Qt goes: its objects need their context while they are deleted."""
        cls._let_go = False
        if cls._shared is not None:
            cls._shared.close()
        cls._shared, cls._failed = None, False

    def __init__(self) -> None:
        wanted = QSurfaceFormat()
        wanted.setVersion(3, 3)
        wanted.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        self._context = QOpenGLContext()
        self._context.setFormat(wanted)
        self._surface = QOffscreenSurface()
        self._surface.setFormat(wanted)
        self._surface.create()
        made = self._context.create() and self._surface.isValid()
        if not made or not self._context.makeCurrent(self._surface):
            raise NoGraphicsError("no context")
        real = self._context.format()
        if self._context.isOpenGLES() or (real.majorVersion(), real.minorVersion()) < (3, 3):
            self._context.doneCurrent()
            raise NoGraphicsError("too old")
        self._gl = self._context.extraFunctions()
        self._programs = {
            "lit": self._program("lit.vert", "lit.frag"),
            "bars": self._program("bars.vert", "flat.frag"),
            "field": self._program("field.vert", "flat.frag"),
            "disc": self._program("disc.vert", "disc.frag"),
            "down": self._program("screen.vert", "down.frag", shared=False),
            "up": self._program("screen.vert", "up.frag", shared=False),
            "final": self._program("screen.vert", "final.frag", shared=False),
        }
        self._where: dict[tuple[str, str], int] = {}
        self._bound = ""
        self._frame: dict[str, Value] = {}
        self._empty = QOpenGLVertexArrayObject()
        self._empty.create()
        self.quad = self.flat([-1, -1, 0, 1, -1, 0, -1, 1, 0, 1, 1, 0])
        self.bar = self.flat([-0.5, 0, 0, 0.5, 0, 0, -0.5, 1, 0, 0.5, 1, 0])
        self.line = self.flat([v for i in range(61) for v in (-1, i / 60, 0, 1, i / 60, 0)])
        self._made: dict[tuple[int, Quality], _Targets] = {}
        self._scene: list[QOpenGLFramebufferObject] = []
        self._glow: list[QOpenGLFramebufferObject] = []
        self._seed = 0
        self._context.doneCurrent()

    @property
    def device(self) -> str:
        """Which graphics chip draws, for the performance report."""
        self._context.makeCurrent(self._surface)
        name = self._gl.glGetString(0x1F01)
        self._context.doneCurrent()
        return str(name)

    def close(self) -> None:
        self._context.makeCurrent(self._surface)
        self._made.clear()
        self._scene, self._glow = [], []
        self._programs.clear()
        self._context.doneCurrent()

    def _program(self, vertex: str, fragment: str, *, shared: bool = True) -> QOpenGLShaderProgram:
        head = "#version 330 core\n" + (_source("common.glsl") if shared else "")
        program = QOpenGLShaderProgram()
        kinds = QOpenGLShader.ShaderTypeBit
        for kind, name in ((kinds.Vertex, vertex), (kinds.Fragment, fragment)):
            if not program.addShaderFromSourceCode(kind, head + _source(name)):
                raise NoGraphicsError(f"{name}: {program.log()}")
        if not program.link():
            raise NoGraphicsError(program.log())
        return program

    # -- shapes ---------------------------------------------------------------------------------

    def __enter__(self) -> Renderer:
        """For making shapes outside a frame."""
        self._context.makeCurrent(self._surface)
        return self

    def __exit__(self, *_: object) -> None:
        self._context.doneCurrent()

    def flat(self, points: list[float]) -> Mesh:
        return self._mesh(array("f", points), (3,), _STRIP)

    def solid(self, corners: array[float]) -> Mesh:
        return self._mesh(corners, (3, 3, 2), _TRIANGLES)

    def _mesh(self, data: array[float], parts: tuple[int, ...], mode: int) -> Mesh:
        vao = QOpenGLVertexArrayObject()
        vao.create()
        vao.bind()
        buffer = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        buffer.create()
        buffer.bind()
        raw = data.tobytes()
        buffer.allocate(raw, len(raw))
        stride, offset = sum(parts) * 4, 0
        program = next(iter(self._programs.values()))
        for index, width in enumerate(parts):
            program.enableAttributeArray(index)
            program.setAttributeBuffer(index, _FLOAT, offset, width, stride)
            offset += width * 4
        vao.release()
        buffer.release()
        return Mesh(vao, buffer, len(data) // sum(parts), mode)

    # -- a frame --------------------------------------------------------------------------------

    def _targets(self, side: int, quality: Quality) -> None:
        """Two cores of different sizes can be on screen; each keeps its own."""
        key = (side, quality)
        made = self._made.pop(key, None)
        if made is not None:
            self._made[key] = made  # the newest last
            self._scene, self._glow = made
            return
        while len(self._made) >= KEPT_SIZES:
            del self._made[next(iter(self._made))]

        def target(pixels: int, inner: int, samples: int = 0) -> QOpenGLFramebufferObject:
            form = QOpenGLFramebufferObjectFormat()
            form.setInternalTextureFormat(inner)
            if samples:
                form.setSamples(samples)
                form.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
            made = QOpenGLFramebufferObject(QSize(pixels, pixels), form)
            if not samples:
                self._gl.glBindTexture(_TEXTURE, made.texture())
                for name, value in (
                    (0x2801, _LINEAR), (0x2800, _LINEAR), (0x2802, _EDGE), (0x2803, _EDGE),
                ):  # fmt: skip
                    self._gl.glTexParameteri(_TEXTURE, name, value)
            return made

        self._glow = []
        self._scene = [
            target(side, _RGBA16F, quality.samples),
            target(side, _RGBA16F),
            target(side, _RGBA8),
        ]
        pixels = side // 2
        while len(self._glow) < quality.glows and pixels > 7:
            self._glow.append(target(pixels, _RGBA16F))
            pixels //= 2
        self._made[key] = (self._scene, self._glow)

    def begin(self, side: int, quality: Quality, frame: Values) -> None:
        self._context.makeCurrent(self._surface)
        self._bound = ""
        self._targets(side, quality)
        gl = self._gl
        self._scene[0].bind()
        gl.glViewport(0, 0, side, side)
        gl.glDisable(_BLEND)
        gl.glDepthMask(1)
        gl.glEnable(_DEPTH)
        gl.glClearColor(0, 0, 0, 0)
        gl.glClear(_CLEAR)
        lens = QMatrix4x4()
        lens.perspective(21.5, 1, 1, 20)
        self._frame = {"uVP": lens * move(0, 0, -_EYE), "uEye": QVector3D(0, 0, _EYE), **frame}

    def frame(self, name: str, value: Value) -> None:
        """Change something for everything drawn after this."""
        self._frame[name] = value
        if self._bound in ("lit", "bars", "field", "disc"):
            self._give(self._bound, {name: value})

    def _give(self, program: str, values: Values) -> None:
        target = self._programs[program]
        if self._bound != program:
            target.bind()
            self._bound = program
            if program in ("lit", "bars", "field", "disc"):
                self._give(program, self._frame)
        for name, value in values.items():
            key = (program, name)
            where = self._where.get(key)
            if where is None:
                where = self._where[key] = target.uniformLocation(name)
            if where < 0:
                continue
            if name in _TEXTURES and isinstance(value, int):
                target.setUniformValue1i(where, value)
            elif isinstance(value, (int, float)):  # OpenGL ignores a whole number here
                target.setUniformValue1f(where, float(value))
            elif isinstance(value, list):
                target.setUniformValueArray(where, value, len(value), 1)
            else:
                target.setUniformValue(where, value)

    def put(self, program: str, mesh: Mesh, values: Values, copies: int = 0) -> None:
        self._give(program, values)
        mesh.vao.bind()
        if copies:
            self._gl.glDrawArraysInstanced(mesh.mode, 0, mesh.count, copies)
        else:
            self._gl.glDrawArrays(mesh.mode, 0, mesh.count)
        mesh.vao.release()

    def light(self, on: bool) -> None:
        """Light adds to what is behind it, and hides nothing."""
        if on:
            self._gl.glEnable(_BLEND)
            self._gl.glBlendFunc(_ONE, _ONE_MINUS_ALPHA)
        else:
            self._gl.glDisable(_BLEND)
        self._gl.glDepthMask(0 if on else 1)

    def end(self, glow: float, light: bool, tint: QVector3D) -> QImage:
        gl = self._gl
        many, scene, last = self._scene
        gl.glDisable(_BLEND)
        gl.glDisable(_DEPTH)
        gl.glDepthMask(1)
        QOpenGLFramebufferObject.blitFramebuffer(scene, many)
        self._empty.bind()

        def fill(target: QOpenGLFramebufferObject) -> None:
            target.bind()
            gl.glViewport(0, 0, target.width(), target.height())
            gl.glDrawArrays(_TRIANGLES, 0, 3)

        gl.glActiveTexture(_TEXTURE0)
        source = scene
        for i, target in enumerate(self._glow):
            gl.glBindTexture(_TEXTURE, source.texture())
            pixel = 1 / source.width()
            self._give("down", {"uTex": 0, "uPx": QVector2D(pixel, pixel), "uFirst": float(i == 0)})
            fill(target)
            source = target
        gl.glEnable(_BLEND)
        gl.glBlendFunc(_ONE, _ONE)
        for small, large in reversed(list(zip(self._glow[1:], self._glow, strict=False))):
            gl.glBindTexture(_TEXTURE, small.texture())
            pixel = 1 / small.width()
            self._give("up", {"uTex": 0, "uPx": QVector2D(pixel, pixel), "uK": 0.8})
            fill(large)
        gl.glDisable(_BLEND)
        gl.glBindTexture(_TEXTURE, scene.texture())
        gl.glActiveTexture(_TEXTURE0 + 1)
        gl.glBindTexture(_TEXTURE, self._glow[0].texture())
        gl.glActiveTexture(_TEXTURE0)
        self._seed = (self._seed + 7) % 97
        self._give(
            "final",
            {
                "uTex": 0,
                "uBloom": 1,
                "uGlow": glow * 0.22,
                "uLight": float(light),
                "uTintA": tint,
                "uSeed": float(self._seed),
            },
        )
        fill(last)
        self._empty.release()
        picture = last.toImage()
        last.release()
        self._context.doneCurrent()
        return picture
