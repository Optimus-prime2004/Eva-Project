"""What Eva's orb would cost inside the real app: the same shaders in a Qt OpenGL widget, against
the same figure painted by the processor. Shows a small window for about 50 seconds.

    .venv\\Scripts\\python.exe prototypes\\e1b\\tools\\bench_qt.py CASE [folder for a picture]
"""

import ctypes
import math
import os
import re
import struct
import sys
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QEventLoop, QPointF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QMatrix3x3,
    QPainter,
    QPen,
    QRadialGradient,
    QSurfaceFormat,
    QVector2D,
    QVector3D,
    QVector4D,
)
from PySide6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLVersionFunctionsFactory,
    QOpenGLVersionProfile,
    QOpenGLVertexArrayObject,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QApplication, QWidget

SRC = (Path(__file__).parent.parent / "orb.js").read_text(encoding="utf-8")
STEP = math.pi / 3.44


def shader(name):
    common = re.search(r"const COMMON = `(.*?)`;", SRC, re.S)[1]
    body = re.search(rf"const {name} = (COMMON \+ )?`(.*?)`;", SRC, re.S)
    text = (common if body[1] else "") + body[2]
    return (
        text.replace("${STEP.toFixed(5)}", f"{STEP:.5f}")
        .replace("#version 300 es", "#version 330 core")
        .replace("precision highp float;", "")
    )


def thread():
    r, pts = math.sqrt(2) / 4, []

    def line(a, b):
        for i in range(60):
            u = i / 60
            pts.append(
                (
                    a[0] + (b[0] - a[0]) * u,
                    a[1] + (b[1] - a[1]) * u,
                    math.exp(-(((u - 0.25) / 0.13) ** 2)) - math.exp(-(((u - 0.75) / 0.13) ** 2)),
                )
            )

    def around(cx, cy, deg):
        for i in range(110):
            a = math.radians(deg) - 1.5 * math.pi * i / 110
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), 0))

    line((0.75, -0.25), (-0.25, 0.75))
    around(0, 1, 225)
    line((0.25, 0.75), (-0.75, -0.25))
    around(-1, 0, 315)
    line((-0.75, 0.25), (0.25, -0.75))
    around(0, -1, 45)
    line((-0.25, -0.75), (0.75, 0.25))
    around(1, 0, 135)
    return pts + pts[:2]


PTS = thread()


class Gl(QOpenGLWidget):
    frames: list

    def initializeGL(self):
        p = QOpenGLVersionProfile()
        p.setVersion(3, 3)
        p.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        self.f = QOpenGLVersionFunctionsFactory.get(p, self.context())
        self.f.initializeOpenGLFunctions()
        self.name = self.f.glGetString(0x1F01)
        self.prog = {}
        for k, v, f in (("thread", "THREAD_V", "THREAD_F"), ("ball", "BALL_V", "BALL_F"), ("dot", "DOT_V", "DOT_F")):
            q = QOpenGLShaderProgram(self)
            for t, n in ((QOpenGLShader.ShaderTypeBit.Vertex, v), (QOpenGLShader.ShaderTypeBit.Fragment, f)):
                if not q.addShaderFromSourceCode(t, shader(n)):
                    sys.exit(q.log())
            if not q.link():
                sys.exit(q.log())
            self.prog[k] = q
        strip = []
        for i, (a, b) in enumerate(zip(PTS, PTS[1:])):
            for s in (-1, 1):
                strip += [*a, 0, *b, 0, i / (len(PTS) - 2), s]
        self.strip = self.buf(strip, (4, 4, 2))
        self.quad = self.buf([-1, -1, 1, -1, -1, 1, 1, 1], (2,))
        self.t0 = time.perf_counter()

    def buf(self, data, sizes):
        vao = QOpenGLVertexArrayObject(self)
        vao.create()
        vao.bind()
        b = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        b.create()
        b.bind()
        b.allocate(struct.pack(f"{len(data)}f", *data), len(data) * 4)
        q, at, n = self.prog["thread"], 0, sum(sizes)
        for i, s in enumerate(sizes):
            q.enableAttributeArray(i)
            q.setAttributeBuffer(i, 0x1406, at * 4, s, n * 4)
            at += s
        vao.release()
        self.keep = [*getattr(self, "keep", []), b]
        return vao, len(data) // n

    def paintGL(self):
        try:
            self.scene()
        except Exception as e:
            print("drawing failed:", repr(e), flush=True)
            QApplication.exit(1)
            raise

    def scene(self):
        t, f, w, h = time.perf_counter() - self.t0, self.f, self.width(), self.height()
        f.glClearColor(0.035, 0.05, 0.094, 1)
        f.glClear(0x4100)
        f.glEnable(0x0BE2)
        f.glBlendFunc(1, 0x0303)
        y = 0.13 * math.sin(t * 0.33)
        rot = QMatrix3x3([math.cos(y), 0, math.sin(y), 0, 1, 0, -math.sin(y), 0, math.cos(y)])
        lvl = 0.5 + 0.5 * math.sin(t * 7)

        def use(k, **u):
            q = self.prog[k]
            q.bind()
            u = (
                dict(
                    uView=QVector2D(w / h, 1),
                    uCenter=QVector2D(0, 0),
                    uScale=0.62,
                    uWrap=1.0,
                    uSquash=1.0,
                    uTime=t,
                    uLevel=lvl,
                    uAmp=1.2,
                    uPhase=1.0,
                    uA=QVector3D(0.66, 0.61, 0.96),
                    uB=QVector3D(0.36, 0.81, 0.9),
                    uRot=rot,
                )
                | u
            )
            for n, v in u.items():
                loc = q.uniformLocation(n)
                if loc >= 0:
                    q.setUniformValue1f(loc, v) if isinstance(v, float) else q.setUniformValue(loc, v)

        def paint(g):
            g[0].bind()
            f.glDrawArrays(5, 0, g[1])
            g[0].release()

        use("ball", uFront=0.0, uGlass=1.0, uGlow=0.9)
        paint(self.quad)
        f.glEnable(0x0B71)
        f.glClear(0x100)
        for side in (-1.0, 1.0):
            use(
                "thread",
                uWidth=0.038,
                uDraw=1.0,
                uGap=0.0,
                uGapAt=0.86,
                uBead=0.3,
                uBeadOn=0.0,
                uAlpha=1.0,
                uSide=side,
                uRough=0.0,
                uTubes=1.0,
                uReach=12.0,
                uCase=QVector3D(0.035, 0.05, 0.098),
            )
            paint(self.strip)
        f.glDisable(0x0B71)
        for x, z in ((0, 0), (1, 0), (0, 1), (-1, 0), (0, -1)):
            use("dot", uDot=QVector4D(x, z, 0, 0), uSize=0.15, uAlpha=1.0, uLit=1.0)
            paint(self.quad)
        use("ball", uFront=1.0, uGlass=1.0, uGlow=0.9)
        paint(self.quad)
        self.frames.append(time.perf_counter())


class Cpu(QWidget):
    frames: list
    name = "processor (QPainter)"

    def paintEvent(self, _):
        t = time.perf_counter()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#090d18"))
        c = QPointF(self.width() / 2, self.height() / 2)
        s = self.height() * 0.31
        g = QRadialGradient(c, s * 2.2)
        g.setColorAt(0, QColor(40, 60, 90))
        g.setColorAt(0.5, QColor(20, 30, 55))
        g.setColorAt(1, QColor(9, 13, 24, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, s * 2.2, s * 2.2)
        y = 0.13 * math.sin(t * 0.33)
        lvl = 0.5 + 0.5 * math.sin(t * 7)
        q = []
        for a, b, z in PTS:
            rho = math.hypot(a, b) + 1e-5
            an = rho * 0.7
            k = 1 + z * 0.05 + 0.1 * lvl * math.sin(rho * 4 - t * 7)
            X, Y, Z = math.sin(an) * a / rho * k, math.sin(an) * b / rho * k, math.cos(an) * k
            X, Z = X * math.cos(y) + Z * math.sin(y), Z * math.cos(y) - X * math.sin(y)
            f = 4.6 / (4.6 - Z)
            q.append((Z, QPointF(c.x() + X * f * s, c.y() - Y * f * s)))
        runs = [
            q[i : i + 21] for i in range(0, len(q) - 1, 20)
        ]  # short runs, farthest first, so crossings come out right
        p.setBrush(Qt.BrushStyle.NoBrush)
        for r in sorted(runs, key=lambda r: sum(z for z, _ in r) / len(r)):
            for w, col, cap in (
                (0.10, "#0a0f1c", Qt.PenCapStyle.FlatCap),
                (0.062, "#8f86dd", Qt.PenCapStyle.RoundCap),
                (0.02, "#d8d4ff", Qt.PenCapStyle.RoundCap),
            ):
                p.setPen(QPen(QColor(col), w * s, Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin))
                p.drawPolyline([e[1] for e in r])
        p.end()
        self.frames.append(time.perf_counter())


class Mem(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("faults", wintypes.DWORD),
        *((n, ctypes.c_size_t) for n in ("peak", "working", "a", "b", "c", "d", "e", "f")),
    ]


def memory():
    m = Mem()
    m.cb = ctypes.sizeof(m)
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = wintypes.HANDLE
    ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(k.GetCurrentProcess()), ctypes.byref(m), m.cb)
    return m.working / 1e6


def run(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


fmt = QSurfaceFormat()
fmt.setVersion(3, 3)
fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
fmt.setSamples(4)
fmt.setDepthBufferSize(24)
QSurfaceFormat.setDefaultFormat(fmt)
app = QApplication([])
if sys.argv[1] == "0":
    print(
        f"screen {app.primaryScreen().size().toTuple()} at {app.primaryScreen().devicePixelRatio():.2f}, {app.primaryScreen().refreshRate():.0f} Hz; memory before {memory():.0f} MB"
    )
kept, CASES = (
    [],
    (
        (Gl, (420, 420), 60),
        (Gl, (420, 420), 30),
        (Gl, None, 60),
        (Gl, None, 30),
        (Gl, (420, 420), 0),
        (Cpu, (420, 420), 60),
        (Cpu, (420, 420), 30),
        (Cpu, None, 30),
    ),
)
for kind, size, fps in [CASES[int(sys.argv[1])]]:
    w = kind()
    w.frames = []
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    w.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
    w.setWindowTitle("Eva drawing test")
    w.setGeometry(app.primaryScreen().availableGeometry()) if size is None else w.resize(*size)
    w.show()
    run(900)
    shot = len(sys.argv) > 2 and w.grab().save(f"{sys.argv[2]}/bench-{kind.__name__}-{size is None}.png")
    tick = QTimer()
    tick.setTimerType(Qt.TimerType.PreciseTimer)
    tick.timeout.connect(w.update)
    if fps:
        tick.start(round(1000 / fps))
    run(400)
    w.frames.clear()
    c, t = time.process_time(), time.perf_counter()
    run(4500)
    used, took = time.process_time() - c, time.perf_counter() - t
    tick.stop()
    gaps = [(b - a) * 1000 for a, b in zip(w.frames, w.frames[1:])]
    print(
        f"{kind.__name__:3} {'full screen' if size is None else '420x420':11} asked {fps:2} fps: got {len(w.frames) / took:5.1f}, slowest 5% {sorted(gaps)[int(len(gaps) * 0.95)] if gaps else 0:5.1f} ms, processor {100 * used / took:5.1f}% of one core, memory {memory():.0f} MB  [{w.name}]",
        flush=True,
    )
    w.hide()
    kept.append(w)
    run(100)
sys.stdout.flush()
os._exit(0)  # the widgets share one graphics context; skip tearing it down
