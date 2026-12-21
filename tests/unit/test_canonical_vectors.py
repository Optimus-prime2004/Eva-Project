"""Frozen canonical-JSON vectors shared with the Java client (E3). The expected strings are
written by hand from RFC 8785 rules, and digests are plain SHA-256 of those bytes, so this
checks the implementation against an independent statement of the format."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from eva.core.canonical import canonical_json, content_digest

VECTORS = Path(__file__).resolve().parents[2] / "contracts" / "v1" / "canonical-vectors.json"


def test_vectors_file_is_well_formed() -> None:
    data = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert data["version"] == 1 and len(data["vectors"]) >= 8
    for vector in data["vectors"]:
        expected = vector["canonical"].encode("utf-8")
        assert vector["sha256"] == hashlib.sha256(expected).hexdigest(), vector["name"]


def test_python_matches_every_vector() -> None:
    for vector in json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]:
        assert canonical_json(vector["input"]).decode("utf-8") == vector["canonical"], vector[
            "name"
        ]
        assert content_digest(vector["input"]).hex() == vector["sha256"], vector["name"]
