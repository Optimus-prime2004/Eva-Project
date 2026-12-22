"""Pause and lock. Both persist across restarts.

Lock is enforced here and in EvaCore, not by the widgets: while locked, private data cannot be
read or changed. In this build unlocking needs no proof of identity (local demo); Windows Hello
arrives in milestone E1.
"""

from __future__ import annotations

from eva.core.clock import Clock
from eva.core.ports import Store
from eva.core.services.activity import ActivityRecorder

PAUSED_KEY = "control.paused"
LOCKED_KEY = "control.locked"


class LockedError(PermissionError):
    """Eva is locked: private data cannot be read or changed until it is unlocked."""

    def __init__(self) -> None:
        super().__init__("Eva is locked")


class ControlState:
    def __init__(self, store: Store, clock: Clock, recorder: ActivityRecorder) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        with store.transaction() as tx:
            self._paused = tx.get_setting(PAUSED_KEY) is True
            self._locked = tx.get_setting(LOCKED_KEY) is True

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def locked(self) -> bool:
        return self._locked

    def require_unlocked(self) -> None:
        if self._locked:
            raise LockedError

    def set_paused(self, paused: bool) -> None:
        with self._store.transaction() as tx:
            tx.set_setting(PAUSED_KEY, paused)
            action = "control.pause" if paused else "control.resume"
            self._recorder.record(tx, self._clock.now(), "security", action_type=action)
        self._paused = paused

    def set_locked(self, locked: bool) -> None:
        with self._store.transaction() as tx:
            tx.set_setting(LOCKED_KEY, locked)
            action = "control.lock" if locked else "control.unlock"
            self._recorder.record(tx, self._clock.now(), "security", action_type=action)
        self._locked = locked
