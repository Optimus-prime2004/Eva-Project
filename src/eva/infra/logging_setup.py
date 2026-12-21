"""Allow-list JSON logging (SECURITY.md §10).

Log lines hold an event name and a fixed set of fields with short, code-like values. Message
text, format arguments, exception messages and file paths are never written: an exception is
reduced to its type and a list of file:function:line frames.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from eva.core.timeutil import utc_iso

LOG_FILE = "eva.log"
MAX_BYTES = 1_000_000
BACKUPS = 3

ALLOWED_FIELDS = frozenset(
    {
        "action_type",
        "code",
        "count",
        "duration_ms",
        "error_type",
        "hotkey",
        "lateness",
        "outcome",
        "platform",
        "python_version",
        "qt_version",
        "receipt_id",
        "state",
        "version",
    }
)
_EVENT_RE = re.compile(r"[a-z][a-z0-9_.]{0,63}")
_LOGGER_RE = re.compile(r"[a-z][a-z0-9_.]{0,63}")
_SAFE_VALUE_RE = re.compile(r"[A-Za-z0-9_.:+-]{0,64}")
REDACTED = "[redacted]"


def _safe(value: object) -> object:
    if isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return round(value, 3)
    if isinstance(value, str) and _SAFE_VALUE_RE.fullmatch(value):
        return value
    return REDACTED


class AllowListFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = record.msg
        event = (
            msg if isinstance(msg, str) and not record.args and _EVENT_RE.fullmatch(msg) else None
        )
        out: dict[str, object] = {
            "ts": utc_iso(datetime.fromtimestamp(record.created, UTC)),
            "level": record.levelname,
            "logger": record.name if _LOGGER_RE.fullmatch(record.name) else "other",
            "event": event or "redacted",
        }
        fields: dict[str, object] = {}
        extra = getattr(record, "eva_fields", None)
        if isinstance(extra, dict):
            fields.update(extra)
        for name in ALLOWED_FIELDS:
            if name not in fields and name in record.__dict__:
                fields[name] = record.__dict__[name]
        for name, value in fields.items():
            if name in ALLOWED_FIELDS:
                out[name] = _safe(value)
        if record.exc_info and record.exc_info[0] is not None:
            out["error_type"] = record.exc_info[0].__name__
            frames = traceback.extract_tb(record.exc_info[2])
            out["trace"] = [f"{Path(f.filename).name}:{f.name}:{f.lineno}" for f in frames]
        return json.dumps(out, ensure_ascii=False, sort_keys=True)


ExceptHook = Callable[[type[BaseException], BaseException, TracebackType | None], object]
_previous_hooks: dict[int, ExceptHook] = {}


def _log_unhandled(
    kind: type[BaseException], error: BaseException, tb: TracebackType | None
) -> None:
    # The message may hold personal text, so only the type and frames are written.
    logging.getLogger("eva.app").error("app.unhandled_error", exc_info=(kind, error, tb))


def configure_logging(
    log_dir: Path,
    *,
    level: int = logging.INFO,
    capture_warnings: bool = False,
    capture_unhandled: bool = False,
) -> logging.Handler:
    """Send the "eva" and "py.warnings" loggers to logs/eva.log. Returns the handler.

    capture_unhandled routes uncaught errors, including errors raised in Qt callbacks, to the
    log. Under pythonw there is no console, so without it they would leave no trace.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(AllowListFormatter())
    for name in ("eva", "py.warnings"):
        logger = logging.getLogger(name)
        logger.setLevel(level)
        logger.addHandler(handler)
        logger.propagate = False
    if capture_warnings:
        logging.captureWarnings(True)
    if capture_unhandled:
        _previous_hooks[id(handler)] = sys.excepthook
        sys.excepthook = _log_unhandled
    return handler


def close_logging(handler: logging.Handler) -> None:
    previous = _previous_hooks.pop(id(handler), None)
    if previous is not None:
        sys.excepthook = previous
    for name in ("eva", "py.warnings"):
        logging.getLogger(name).removeHandler(handler)
    handler.close()


def log_event(name: str, **fields: object) -> None:
    """Log a named event. Only allow-listed fields with short code-like values are written."""
    logging.getLogger("eva.app").info(name, extra={"eva_fields": fields})
