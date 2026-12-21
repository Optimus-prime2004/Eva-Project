"""Activity recording: allow-listed events appended to the keyed MAC chain (SECURITY.md §9)."""

from __future__ import annotations

from datetime import datetime

from eva.core.audit.events import GENESIS, ActivityEvent, MacFn, chain
from eva.core.ports import Tx

# Settings key holding the MAC of the last purged row, so a purged history still verifies.
ANCHOR_KEY = "activity.anchor"


class ActivityRecorder:
    def __init__(self, mac: MacFn, device_id: str) -> None:
        self._mac = mac
        self._device_id = device_id

    @staticmethod
    def anchor(tx: Tx) -> bytes:
        raw = tx.get_setting(ANCHOR_KEY)
        return bytes.fromhex(raw) if isinstance(raw, str) else GENESIS

    def record(
        self,
        tx: Tx,
        ts: datetime,
        category: str,
        *,
        action_type: str | None = None,
        decision: str | None = None,
        outcome: str | None = None,
        receipt_id: str | None = None,
        error_code: str | None = None,
    ) -> int:
        event = ActivityEvent(
            ts, self._device_id, category, action_type, decision, outcome, receipt_id, error_code
        )
        prev = tx.last_activity_mac() or self.anchor(tx)
        return tx.append_activity(chain(event, prev, self._mac))
