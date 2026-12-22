"""File removal that survives Windows holding a file for a moment."""

from __future__ import annotations

import time
from pathlib import Path

ATTEMPTS = 5
WAIT = 0.05  # seconds before the first retry; doubles each time (about 0.75 s in all)


def remove_file(path: Path, *, attempts: int = ATTEMPTS, wait: float = WAIT) -> bool:
    """Delete ``path``, retrying while another process (an antivirus scan, an indexer) holds it.
    True when the file is gone, including when it was never there."""
    for attempt in range(attempts):
        try:
            path.unlink(missing_ok=True)
            return True
        except PermissionError:
            if attempt + 1 < attempts and wait > 0:
                time.sleep(wait * 2**attempt)
        except OSError:
            break
    return not path.exists()
