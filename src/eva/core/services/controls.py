"""Pause and lock. Pause persists across restarts; lock lasts until unlocked or Eva restarts."""

from __future__ import annotations

from eva.core.clock import Clock
from eva.core.ports import Store
from eva.core.services.activity import ActivityRecorder

PAUSED_KEY = "control.paused"


class ControlState:
    def __init__(self, store: Store, clock: Clock, recorder: ActivityRecorder) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        with store.transaction() as tx:
            self._paused = tx.get_setting(PAUSED_KEY) is True
        self._locked = False

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def locked(self) -> bool:
        return self._locked

    def set_paused(self, paused: bool) -> None:
        with self._store.transaction() as tx:
            tx.set_setting(PAUSED_KEY, paused)
            action = "control.pause" if paused else "control.resume"
            self._recorder.record(tx, self._clock.now(), "security", action_type=action)
        self._paused = paused

    def set_locked(self, locked: bool) -> None:
        with self._store.transaction() as tx:
            action = "control.lock" if locked else "control.unlock"
            self._recorder.record(tx, self._clock.now(), "security", action_type=action)
        self._locked = locked
