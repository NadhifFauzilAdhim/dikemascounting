from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CounterStatus(str, Enum):
    READY = "READY"
    COUNTED = "COUNTED"


@dataclass
class CounterState:
    total: int = 0
    status: CounterStatus = CounterStatus.READY


class ProductCounter:
    def __init__(self) -> None:
        self._state = CounterState()

    @property
    def state(self) -> CounterState:
        return self._state

    def update(self, object_present: bool) -> CounterState:
        if not object_present:
            self._state.status = CounterStatus.READY
            return self._state

        if self._state.status == CounterStatus.READY:
            self._state.total += 1
            self._state.status = CounterStatus.COUNTED

        return self._state

    def reset(self) -> None:
        self._state = CounterState()
