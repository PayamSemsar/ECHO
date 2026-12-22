"""Finite state machine shared by ECHO. Pure Python."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum


class EchoState(str, Enum):
    DORMANT = "DORMANT"
    OBSERVING = "OBSERVING"
    INVESTIGATING = "INVESTIGATING"
    SEARCHING = "SEARCHING"
    STALKING = "STALKING"
    HUNTING = "HUNTING"
    ATTACKING = "ATTACKING"
    RETREATING = "RETREATING"


ALLOWED_TRANSITIONS: dict[EchoState, set[EchoState]] = {
    EchoState.DORMANT: {EchoState.OBSERVING},
    EchoState.OBSERVING: {EchoState.INVESTIGATING, EchoState.SEARCHING, EchoState.STALKING, EchoState.RETREATING, EchoState.DORMANT},
    EchoState.INVESTIGATING: {EchoState.OBSERVING, EchoState.SEARCHING, EchoState.STALKING, EchoState.HUNTING, EchoState.RETREATING},
    EchoState.SEARCHING: {EchoState.OBSERVING, EchoState.INVESTIGATING, EchoState.STALKING, EchoState.HUNTING, EchoState.RETREATING},
    EchoState.STALKING: {EchoState.OBSERVING, EchoState.SEARCHING, EchoState.INVESTIGATING, EchoState.HUNTING, EchoState.RETREATING, EchoState.ATTACKING},
    EchoState.HUNTING: {EchoState.OBSERVING, EchoState.SEARCHING, EchoState.STALKING, EchoState.ATTACKING, EchoState.RETREATING},
    EchoState.ATTACKING: {EchoState.HUNTING, EchoState.STALKING, EchoState.RETREATING},
    EchoState.RETREATING: {EchoState.OBSERVING, EchoState.SEARCHING, EchoState.DORMANT, EchoState.STALKING},
}


@dataclass(frozen=True)
class StateChange:
    old: EchoState
    new: EchoState
    reason: str
    time: float


class EchoStateMachine:
    def __init__(self, initial: EchoState = EchoState.DORMANT) -> None:
        self.state = initial
        self.previous = initial
        self.time_in_state = 0.0
        self.clock = 0.0
        self.history: deque[StateChange] = deque(maxlen=80)

    def update(self, dt: float) -> None:
        dt = max(0.0, float(dt))
        self.clock += dt
        self.time_in_state += dt

    def can_transition(self, new_state: EchoState) -> bool:
        if new_state == self.state:
            return True
        return new_state in ALLOWED_TRANSITIONS.get(self.state, set())

    def change(self, new_state: EchoState, reason: str = "", force: bool = False) -> bool:
        new_state = EchoState(new_state)
        if new_state == self.state:
            return False
        if not force and not self.can_transition(new_state):
            return False
        old = self.state
        self.previous = old
        self.state = new_state
        self.time_in_state = 0.0
        self.history.append(StateChange(old, new_state, reason, self.clock))
        return True

    def force(self, new_state: EchoState, reason: str = "") -> None:
        self.change(new_state, reason, force=True)

    @property
    def last_change(self) -> StateChange | None:
        return self.history[-1] if self.history else None
