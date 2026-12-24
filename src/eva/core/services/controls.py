"""Pause, lock, Private and Lockdown. All of them persist across restarts.

They are enforced here and in EvaCore, not by the widgets: while Eva is locked, private data
cannot be read or changed. Each of them only takes something away, so switching one on never needs
the owner to be verified. Undoing one does; EvaCore checks that before it calls here.
"""

from __future__ import annotations

from eva.core.clock import Clock
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder

PAUSED_KEY = "control.paused"
LOCKED_KEY = "control.locked"
PRIVATE_KEY = "control.private"
LOCKDOWN_KEY = "control.lockdown"


class LockedError(PermissionError):
    """Private data cannot be read or changed until Eva is unlocked."""

    def __init__(self) -> None:
        super().__init__("Eva is locked")


class ControlState:
    def __init__(
        self, store: Store, clock: Clock, recorder: ActivityRecorder, *, start_locked: bool = False
    ) -> None:
        """``start_locked``: this process has not verified anyone yet."""
        self._store = store
        self._clock = clock
        self._recorder = recorder
        with store.transaction() as tx:
            self._paused = tx.get_setting(PAUSED_KEY) is True
            self._locked = tx.get_setting(LOCKED_KEY) is True or start_locked
            self._private = tx.get_setting(PRIVATE_KEY) is True
            self._lockdown = tx.get_setting(LOCKDOWN_KEY) is True
        self._watched = True

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def locked(self) -> bool:
        return self._locked or self._lockdown or not self._watched

    @property
    def watched(self) -> bool:
        """Whether Windows tells Eva when it locks. If not, Eva can't close itself in time."""
        return self._watched

    @property
    def private(self) -> bool:
        return self._private

    @property
    def lockdown(self) -> bool:
        return self._lockdown

    def require_unlocked(self) -> None:
        if self.locked:
            raise LockedError

    def set_paused(self, paused: bool) -> None:
        if paused:  # first, like the others below: a full disk must not keep Eva working
            self._paused = True
        self._save({PAUSED_KEY: paused}, "control.pause" if paused else "control.resume")
        self._paused = paused

    def set_locked(self, locked: bool, *, by_windows: bool = False) -> None:
        # Hidden first: a disk that is full must not keep Eva open.
        if locked:
            self._locked = True
        action = "control.unlock"
        if locked:
            action = "control.lock_windows" if by_windows else "control.lock"
        self._save({LOCKED_KEY: locked}, action)
        self._locked = locked

    def set_watched(self, watched: bool, *, lock: bool) -> None:
        """In memory only, so it can't fail. ``lock``: stay locked when Windows agrees again."""
        self._watched = watched
        self._locked = self._locked or lock

    def write_open(self, tx: Tx) -> None:
        """The owner was verified while setting up: open Eva, also after a Lockdown, in the same
        transaction that stores their credential. ``opened`` follows once it is committed. While
        Windows is not watched, setting up opens nothing."""
        if not self._watched:
            return
        if self._lockdown:
            self.write(tx, {LOCKDOWN_KEY: False, LOCKED_KEY: False}, "control.lockdown_off")
        elif self._locked:
            self.write(tx, {LOCKED_KEY: False}, "control.unlock")

    def opened(self) -> None:
        if self._watched:
            self._locked = self._lockdown = False
        else:
            self._locked = True  # there is an owner now, so it takes them to open Eva later

    def set_private(self, private: bool) -> None:
        if private:
            self._private = True
        self._save({PRIVATE_KEY: private}, f"control.private_{'on' if private else 'off'}")
        self._private = private

    def set_lockdown(self, on: bool) -> None:
        """Ending Lockdown also unlocks: it took the same verification, for this very thing."""
        if on:
            self._locked = self._lockdown = True
        self._save({LOCKDOWN_KEY: on, LOCKED_KEY: on}, f"control.lockdown_{'on' if on else 'off'}")
        self._locked = self._lockdown = on

    def _save(self, values: dict[str, bool], action: str) -> None:
        with self._store.transaction() as tx:
            self.write(tx, values, action)

    def write(self, tx: Tx, values: dict[str, bool], action: str) -> None:
        for key, value in values.items():
            tx.set_setting(key, value)
        self._recorder.record(tx, self._clock.now(), "security", action_type=action)
