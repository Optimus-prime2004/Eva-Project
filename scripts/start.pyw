"""Start Eva from source without a console: what "Start with Windows" runs.

    pythonw start.pyw [--minimized] [--demo] [--data-dir FOLDER]
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
arguments = sys.argv[1:]
if "--data-dir" in arguments:
    at = arguments.index("--data-dir")
    os.environ["EVA_DATA_DIR"] = arguments[at + 1]
    del arguments[at : at + 2]

from eva.app import run_app  # noqa: E402 - the path comes first

sys.exit(run_app([sys.argv[0], *arguments]))
