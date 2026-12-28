"""Text out of DOCX and PDF files, with this PC's Python alone.

Both are read as data: nothing in them is run, linked files are not opened, and what a file claims
about its own size is not believed. A PDF can store text in many ways; this reads the common ones
and says so when it can't, rather than returning something half right.
"""

from __future__ import annotations

import io
import re
import time
import zipfile
import zlib
from collections.abc import Callable
from xml.etree import ElementTree

MAX_DOCUMENT = 15_000_000  # bytes of the file
MAX_UNPACKED = 30_000_000
MAX_TEXT = 1_000_000
SECONDS = 8.0
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocumentError(ValueError):
    """The message is for the owner."""


NO_TEXT = (
    "Eva can't read the text of that PDF. It may be a scan, protected, or stored in a way this "
    "version doesn't know."
)


# -- Word ----------------------------------------------------------------------------------------


def docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as box, box.open("word/document.xml") as part:
            raw = part.read(MAX_UNPACKED + 1)
    except zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError, zlib.error, OSError:
        raise DocumentError("Eva can't read that Word document.") from None
    if len(raw) > MAX_UNPACKED:
        raise DocumentError("That Word document is too large.")
    try:
        # Word writes UTF-8. Another encoding could hide a document type, whose entities can grow
        # without end or name other files; so could a declared one, which the parser then ignores.
        text = raw.decode("utf-8-sig")
        if any(sign in text for sign in ("\0", "<!DOCTYPE", "<!ENTITY")):
            raise DocumentError("Eva can't read that Word document.")
        parser = ElementTree.XMLParser(encoding="utf-8")  # noqa: S314 - see above
        root = ElementTree.fromstring(text.encode(), parser=parser)  # noqa: S314
    except UnicodeDecodeError, ElementTree.ParseError:
        raise DocumentError("Eva can't read that Word document.") from None
    lines: list[str] = []
    for paragraph in root.iter(f"{_W}p"):
        said: list[str] = []
        for node in paragraph.iter():
            if node.tag == f"{_W}t":
                said.append(node.text or "")
            elif node.tag == f"{_W}tab":
                said.append("\t")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                said.append("\n")
        lines.append("".join(said))
    return "\n".join(lines).strip()[:MAX_TEXT]


# -- PDF -----------------------------------------------------------------------------------------

_OBJECT = re.compile(rb"(?<!\d)(\d{1,8})\s+\d{1,5}\s+obj\b")
_REF = re.compile(rb"(\d{1,8})\s+\d{1,5}\s+R\b")
_TOKEN = re.compile(
    rb"\((?P<s>(?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*)\)|<(?P<h>[0-9A-Fa-f\s]*)>|/(?P<n>[^\s/<>\[\]()%]+)|"
    rb"(?P<x>[-+]?\d*\.?\d+)|(?P<o>[A-Za-z'\"*]+)|(?P<b>[\[\]])",
    re.S,
)
_RANGE = re.compile(
    rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f\s]+)>|\[(.*?)\])", re.S
)
_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


class _Pdf:
    def __init__(self, data: bytes, late: Callable[[], bool]) -> None:
        self._late = late
        self._left = MAX_UNPACKED
        self.objects: dict[int, bytes] = {}
        self._streams: dict[int, bytes] = {}
        found = list(_OBJECT.finditer(data))
        for here, following in zip(found, [*found[1:], None], strict=True):
            end = following.start() if following else len(data)
            self.objects[int(here[1])] = data[here.end() : end]
        for number in list(self.objects):
            head = self.objects[number][:400]
            if b"/ObjStm" in head:
                self._unpack(self.stream(number), head)

    def _unpack(self, body: bytes, head: bytes) -> None:
        """Objects kept inside another one."""
        first = re.search(rb"/First\s+(\d+)", head)
        if first is None:
            return
        start = int(first[1])
        numbers = [int(n) for n in re.findall(rb"\d+", body[:start])]
        pairs = list(zip(numbers[::2], numbers[1::2], strict=False))
        for i, (number, at) in enumerate(pairs):
            end = pairs[i + 1][1] if i + 1 < len(pairs) else len(body) - start
            self.objects.setdefault(number, body[start + at : start + end])

    def stream(self, number: int) -> bytes:
        if number in self._streams:
            return self._streams[number]
        body = self.objects.get(number, b"")
        at = body.find(b"stream")
        if at < 0 or self._late():
            return b""
        head = body[:at]
        raw = body[at + 6 :].lstrip(b"\r").removeprefix(b"\n")
        end = raw.rfind(b"endstream")
        raw = raw[: end if end >= 0 else len(raw)]
        if b"/FlateDecode" in head:
            if b"/Predictor" in head and re.search(rb"/Predictor\s+1[0-5]", head):
                return b""
            try:
                raw = zlib.decompressobj().decompress(raw, max(1, self._left))
            except zlib.error:
                raw = b""
        elif b"/Filter" in head:
            raw = b""  # pictures and rare kinds
        self._left -= len(raw)
        self._streams[number] = raw if self._left > 0 else b""
        return self._streams[number]

    def look(self, body: bytes, key: bytes) -> bytes:
        """The value of ``key``, following one reference."""
        match = re.search(rb"/" + key + rb"(?![A-Za-z])\s*", body)
        if match is None:
            return b""
        rest = body[match.end() :]
        if ref := _REF.match(rest):
            return self.objects.get(int(ref[1]), b"")
        if rest[:2] == b"<<":
            depth = 0
            for part in re.finditer(rb"<<|>>", rest):
                depth += 1 if part[0] == b"<<" else -1
                if depth == 0:
                    return rest[: part.end()]
        return rest.split(b"/", 2)[1][:80] if rest[:1] == b"/" else rest[:2000]

    def pages(self) -> list[bytes]:
        """In reading order when the page tree is whole, else as they come."""
        ordered: list[bytes] = []
        seen: set[int] = set()

        def walk(number: int, inherited: bytes) -> None:
            if number in seen or len(seen) > 5000:
                return
            seen.add(number)
            body = self.objects.get(number, b"")
            if re.search(rb"/Type\s*/Pages\b", body):
                kids = re.search(rb"/Kids\s*\[(.*?)\]", body, re.S)
                mine = body if b"/Resources" in body else inherited
                for ref in _REF.finditer(kids[1] if kids else b""):
                    walk(int(ref[1]), mine)
            elif re.search(rb"/Type\s*/Page\b", body):
                inherited = b"" if b"/Resources" in body else self.look(inherited, b"Resources")
                ordered.append(body + (b"/Resources " + inherited if inherited else b""))

        for body in self.objects.values():
            if re.search(rb"/Type\s*/Catalog\b", body) and (
                root := re.search(rb"/Pages\s+(\d+)\s+\d+\s+R", body)
            ):
                walk(int(root[1]), b"")
        return ordered or [b for b in self.objects.values() if re.search(rb"/Type\s*/Page\b", b)]


class _Font:
    def __init__(self, pdf: _Pdf, body: bytes) -> None:
        self.wide = b"/Type0" in body or b"/Identity-H" in body
        self.known: dict[int, str] = {}
        match = re.search(rb"/ToUnicode\s+(\d+)\s+\d+\s+R", body)
        if match:
            self._read(pdf.stream(int(match[1])))

    def _read(self, table: bytes) -> None:
        for block in re.findall(rb"beginbfchar(.*?)endbfchar", table, re.S):
            for code, text in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f\s]+)>", block):
                self.known[int(code, 16)] = _utf16(text)
        for block in re.findall(rb"beginbfrange(.*?)endbfrange", table, re.S):
            for low, high, text, many in _RANGE.findall(block):
                start, end = int(low, 16), min(int(high, 16), int(low, 16) + 65535)
                if many:
                    for i, one in enumerate(re.findall(rb"<([0-9A-Fa-f\s]+)>", many)):
                        self.known[start + i] = _utf16(one)
                    continue
                base = _utf16(text)
                for code in range(start, end + 1):
                    if base:
                        last = ord(base[-1]) + code - start
                        self.known[code] = base[:-1] + (chr(last) if last < 0x110000 else "")

    def text(self, raw: bytes) -> str:
        if self.wide:
            codes = [int.from_bytes(raw[i : i + 2]) for i in range(0, len(raw) - 1, 2)]
            return "".join(self.known.get(c, "\ufffd") for c in codes)
        plain = raw.decode("cp1252", "replace")
        return "".join(self.known.get(b, p) for b, p in zip(raw, plain, strict=True))


def _utf16(text: bytes) -> str:
    digits = re.sub(rb"\s", b"", text)
    try:
        raw = bytes.fromhex(digits.decode())
    except ValueError:
        return ""
    return raw.decode("utf-16-be", "replace") if len(raw) > 1 else raw.decode("latin-1")


def _string(raw: bytes) -> bytes:
    def one(match: re.Match[bytes]) -> bytes:
        said = match[1]
        if said[:1].isdigit():
            return bytes([int(said, 8) & 255])
        return b"" if said in (b"\n", b"\r\n", b"\r") else _ESCAPES.get(said, said)

    return re.sub(rb"\\([0-7]{1,3}|\r\n|.)", one, raw, flags=re.S)


def _page_text(content: bytes, fonts: dict[bytes, _Font], late: Callable[[], bool]) -> str:
    out: list[str] = []
    font: _Font | None = None
    stack: list[tuple[str, bytes]] = []
    row = 0.0

    def newline() -> None:
        if out and out[-1] != "\n":
            out.append("\n")

    for index, token in enumerate(_TOKEN.finditer(content)):
        if index % 5000 == 0 and late():
            break
        kind = token.lastgroup or ""
        if kind != "o":
            stack.append((kind, token[kind]))
            del stack[:-4000]
            continue
        operator = token["o"]
        numbers = [float(v) for k, v in stack if k == "x"]
        if operator == b"Tf":
            names = [v for k, v in stack if k == "n"]
            font = fonts.get(names[-1]) if names else None
        elif operator in (b"Tj", b"TJ", b"'", b'"'):
            if operator in (b"'", b'"'):
                newline()
            for k, value in stack:
                if k in "sh":
                    raw = _string(value) if k == "s" else bytes.fromhex(
                        (lambda d: d + "0" * (len(d) % 2))(re.sub(rb"\s", b"", value).decode())
                    )  # fmt: skip
                    out.append(font.text(raw) if font else raw.decode("cp1252", "replace"))
                elif k == "x" and operator == b"TJ" and float(value) < -180:
                    out.append(" ")
        elif operator in (b"Td", b"TD") and len(numbers) >= 2:
            if abs(numbers[-1]) > 0.5:
                newline()
            elif numbers[-2] > 0 and out and not out[-1].endswith((" ", "\n")):
                out.append(" ")
        elif operator == b"Tm" and len(numbers) >= 6:
            if abs(numbers[-1] - row) > 0.5:
                newline()
            elif out and not out[-1].endswith((" ", "\n")):
                out.append(" ")
            row = numbers[-1]
        elif operator in (b"T*", b"ET"):
            newline()
        stack.clear()
    return "".join(out)


def pdf_text(data: bytes, seconds: float = SECONDS) -> str:
    if b"%PDF-" not in data[:1024]:
        raise DocumentError("That isn't a PDF.")
    if re.search(rb"/Encrypt\s+\d+\s+\d+\s+R|/Encrypt\s*<<", data):
        raise DocumentError("That PDF is protected, so Eva can't read it.")
    end = time.monotonic() + seconds

    def late() -> bool:
        return time.monotonic() > end

    pdf = _Pdf(data, late)
    pages: list[str] = []
    size = 0
    for page in pdf.pages():
        if late() or size > MAX_TEXT:
            break
        resources = pdf.look(page, b"Resources")
        listed = pdf.look(resources, b"Font")
        fonts = {
            m[1]: _Font(pdf, pdf.objects.get(int(m[2]), b""))
            for m in re.finditer(rb"/([^\s/<>\[\]()]+)\s+(\d+)\s+\d+\s+R", listed)
        }
        where = re.search(rb"/Contents\s*(\[.*?\]|\d+\s+\d+\s+R)", page, re.S)
        streams = [pdf.stream(int(r[1])) for r in _REF.finditer(where[1] if where else b"")]
        text = _page_text(b"\n".join(streams), fonts, late)
        pages.append(text)
        size += len(text)
    whole = re.sub(r"[ \t]+\n", "\n", "\n\n".join(p.strip() for p in pages)).strip()
    readable = sum(c.isalnum() or c in " \n.,;:-()\u200c\u200d" or ord(c) > 0x900 for c in whole)
    if len(re.sub(r"\s", "", whole)) < 3 or whole.count("\ufffd") > len(whole) * 0.1:
        raise DocumentError(NO_TEXT)
    if readable < len(whole) * 0.7:
        raise DocumentError(NO_TEXT)
    return whole[:MAX_TEXT]
