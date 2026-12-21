"""Write contracts/v1/*.schema.json from eva.contracts.v1. Run after changing a contract.

.venv\\Scripts\\python.exe scripts\\export_contracts.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from eva.contracts.v1 import export_schemas  # noqa: E402


def main() -> int:
    out = ROOT / "contracts" / "v1"
    out.mkdir(parents=True, exist_ok=True)
    schemas = export_schemas()
    for stale in out.glob("*.schema.json"):
        if stale.name.removesuffix(".schema.json") not in schemas:
            stale.unlink()
    for name, schema in schemas.items():
        text = json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        (out / f"{name}.schema.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote contracts/v1/{name}.schema.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
