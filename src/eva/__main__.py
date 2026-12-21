"""Run Eva: python -m eva [--minimized]"""

from __future__ import annotations

import sys

from eva.app import run_app

if __name__ == "__main__":
    raise SystemExit(run_app(sys.argv))
