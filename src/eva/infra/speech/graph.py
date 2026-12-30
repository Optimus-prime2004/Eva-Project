"""The graph the Tamil recogniser listens against: every sentence of a grammar, and anything else.

It is written in the plain format of OpenFst that the engine reads. Labels are the recogniser's own
word pieces plus one; 0 means nothing. Every piece may last, and there may be silence after it.
Of two labels with no piece between them the engine tells only one, so the grammar must keep them
apart.
"""

from __future__ import annotations

import struct
from collections.abc import Iterable, Mapping

from eva.core.voice.grammar import Net

LABELS = 1000  # what a label of the grammar is written as, apart from the pieces
KNOWN = 2.5  # what every piece of a sentence Eva knows is worth, against anything else
NAMED = 2.2  # the same for a program, a day or a number: those must really have been said
_JOINED = 0.3  # a word run together with the one before it
_SPLIT = 0.9  # a break inside a word
_NONE = float("inf")
_PAIRS = ("லள", "ளழ", "ரற", "சஸ", "னண", "நன", "\u0bc0\u0bbf", "\u0bc2\u0bc1", "\u0bc7\u0bc6",
          "\u0bcb\u0bca")  # fmt: skip
_ALIKE = frozenset(_PAIRS) | {pair[::-1] for pair in _PAIRS}  # easily taken for one another
_NEAR = 0.4  # one of these for the other
_CONSONANTS = frozenset("கஙசஜஞடணதநனபமயரறலளழவஷஸஹஃ")


class Graph:
    def __init__(self, tokens: Mapping[str, int]) -> None:
        self._blank = tokens["<blk>"]
        self._pieces = {t: i for t, i in tokens.items() if t not in ("<blk>", "<unk>")}
        self._longest = max(map(len, self._pieces))
        self._arcs: list[list[tuple[int, int, float, int]]] = []
        self._final: list[float] = []
        self._known: dict[str, list[tuple[str, int, int, float]]] = {}

    def _node(self, final: float = _NONE) -> int:
        """A place between two pieces, where there may be silence."""
        here = len(self._arcs)
        self._arcs.append([(self._blank + 1, 0, 0.0, here)])
        self._final.append(final)
        return here

    def _go(self, a: int, b: int, cost: float = 0.0, label: int = 0) -> None:
        self._arcs[a].append((0, label, cost, b))

    def _say(self, a: int, b: int, piece: int, cost: float, label: int = 0) -> None:
        """One piece, as long as it lasts."""
        during = len(self._arcs)
        self._arcs.append([(piece + 1, 0, 0.0, during), (0, 0, 0.0, b)])
        self._final.append(_NONE)
        self._arcs[a].append((piece + 1, label, cost, during))

    def _open(self, a: int, b: int) -> None:
        """Anything at all: at least one piece, each told in the answer."""
        for piece in self._pieces.values():
            self._say(a, b, piece, 0.0, piece + 1)
        self._go(b, a)

    def _word(self, start: int, end: int, spellings: Iterable[str], worth: float) -> None:
        """Every spelling of one word. What is left to say is one place, however it got there."""
        places = {"": end}
        waiting = []

        def place(rest: str) -> int:
            if rest not in places:
                places[rest] = self._node()
                waiting.append(rest)
            return places[rest]

        said = set()
        for spelling in spellings:
            for piece, number, length, cost in self._pieces_at(spelling):
                key = (number, spelling[length:])
                if key not in said:
                    said.add(key)
                    joined = 0.0 if piece[0] == "\u2581" else _JOINED
                    self._say(start, place(spelling[length:]), number, cost + joined - worth)
        while waiting:
            rest = waiting.pop()
            for piece, number, length, cost in self._pieces_at(rest):
                split = _SPLIT if piece[0] == "\u2581" else 0.0
                self._say(places[rest], place(rest[length:]), number, cost + split - worth)

    def _pieces_at(self, word: str) -> list[tuple[str, int, int, float]]:
        """The pieces a word can begin with: each with its number, its length and its cost."""
        start = word[: self._longest]
        if start not in self._known:
            self._known[start] = self._beginning(start)
        return self._known[start]

    def _beginning(self, rest: str) -> list[tuple[str, int, int, float]]:
        found = []
        for piece, number in self._pieces.items():
            letters = piece.lstrip("\u2581")
            if not letters or len(letters) > len(rest):
                continue
            if piece != letters and rest[0] not in _CONSONANTS and not "அ" <= rest[0] <= "ஔ":
                continue  # a word can't begin with a sign
            cost = 0.0
            for a, b in zip(letters, rest, strict=False):
                if a != b:
                    if a + b not in _ALIKE:
                        break
                    cost += _NEAR
            else:
                found.append((piece, number, len(letters), cost))
        return found

    def build(self, net: Net) -> bytes:
        states = [self._node(0.0 if i == Net.END else _NONE) for i in range(len(net.edges))]
        for i, edges in enumerate(net.edges):
            for to, kind, what in edges:
                a, b = states[i], states[to]
                if kind in ("word", "name") and isinstance(what, tuple):
                    self._word(a, b, what, KNOWN if kind == "word" else NAMED)
                elif kind == "label" and isinstance(what, int):
                    self._go(a, b, label=LABELS + what)
                elif kind == "open":
                    here = self._node()
                    self._go(a, here)
                    self._open(here, b)
                else:
                    self._go(a, b)
        other, again = self._node(), self._node(0.0)
        self._go(states[Net.START], other)
        self._go(states[Net.START], states[Net.END])  # silence
        self._open(other, again)
        return self._bytes(states[Net.START])

    def _bytes(self, start: int) -> bytes:
        def text(value: bytes) -> bytes:
            return struct.pack("<i", len(value)) + value

        count = sum(map(len, self._arcs))
        out = [
            struct.pack("<i", 2125659606), text(b"vector"), text(b"standard"),
            struct.pack("<iiQqqq", 2, 0, 3, start, len(self._arcs), count),
        ]  # fmt: skip
        for final, arcs in zip(self._final, self._arcs, strict=True):
            out.append(struct.pack("<fq", final, len(arcs)))
            out += [struct.pack("<iifi", *arc) for arc in arcs]
        return b"".join(out)


def pieces(tokens: str) -> dict[str, int]:
    """The recogniser's own list, a piece and its number on each line."""
    found = (line.rsplit(" ", 1) for line in tokens.splitlines() if line)
    return {piece: int(number) for piece, number in found}


def told(labels: Iterable[int], names: Mapping[int, str], net: Net) -> list[tuple[str, str]]:
    """What the engine answered, as the grammar's labels, with the pieces between them as text."""
    found: list[tuple[str, str]] = []
    text = ""

    def heard() -> None:
        nonlocal text
        if words := " ".join(text.replace("\u2581", " ").split()):
            found.append(("text", words))
        text = ""

    for label in labels:
        if label >= LABELS:
            heard()
            if label - LABELS < len(net.labels):
                found.append(net.labels[label - LABELS])
        else:
            text += names.get(label - 1, "")
    heard()
    return found
