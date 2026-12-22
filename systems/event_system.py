"""Event bus and the horror director that schedules environmental anomalies."""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable


class EventBus:
    """Small synchronous publish/subscribe bus. Pure Python."""

    def __init__(self) -> None:
        self._listeners: dict[str, list[tuple[Callable[..., Any], bool]]] = defaultdict(list)
        self.log: list[tuple[str, dict[str, Any]]] = []

    def subscribe(self, event: str, callback: Callable[..., Any], once: bool = False) -> None:
        entry = (callback, once)
        if entry not in self._listeners[event]:
            self._listeners[event].append(entry)

    def unsubscribe(self, event: str, callback: Callable[..., Any]) -> None:
        self._listeners[event] = [item for item in self._listeners.get(event, []) if item[0] is not callback]

    def emit(self, event: str, **payload: Any) -> list[Any]:
        self.log.append((event, dict(payload)))
        self.log = self.log[-200:]
        results = []
        for callback, once in list(self._listeners.get(event, [])):
            if once:
                try:
                    self._listeners[event].remove((callback, True))
                except ValueError:
                    pass
            try:
                results.append(callback(**payload))
            except Exception as exc:  # never let a UI listener stop the game loop
                print(f"[event:{event}] listener failed: {exc}")
        return results

    def clear_log(self) -> None:
        self.log.clear()


@dataclass
class DirectorConfig:
    first_delay: float = 7.0
    base_interval: dict[int, tuple[float, float]] = field(
        default_factory=lambda: {1: (22.0, 34.0), 2: (15.0, 27.0), 3: (11.0, 21.0), 4: (8.0, 16.0)}
    )


class HorrorDirector:
    """Schedules atmospheric events. It uses ECHO's memory to pick *what* happens.

    The director never moves ECHO and never reveals the player's position to it.
    """

    EVENT_WEIGHTS = {
        1: {"flicker": 2.0, "creak": 2.0, "distant_steps": 1.0},
        2: {"flicker": 2.0, "blackout": 1.1, "distant_steps": 1.5, "whisper": 1.2, "auto_door": 1.0, "haunt_object": 1.0, "lure": 1.0},
        3: {"flicker": 1.4, "blackout": 1.2, "distant_steps": 1.2, "whisper": 1.0, "auto_door": 1.2, "haunt_object": 1.2, "behind": 1.0, "lure": 1.1},
        4: {"flicker": 1.2, "blackout": 1.4, "distant_steps": 0.8, "whisper": 0.8, "auto_door": 0.9, "haunt_object": 1.0, "behind": 1.3, "lure": 0.8},
    }

    def __init__(self, bus: EventBus, rng: random.Random | None = None, config: DirectorConfig | None = None) -> None:
        self.bus = bus
        self.rng = rng or random.Random(1979)
        self.config = config or DirectorConfig()
        self.timer = self.config.first_delay
        self.enabled = True
        self.event_count = 0
        self.last_kind = ""

    def reset(self, chapter: int = 1) -> None:
        lo, hi = self.config.base_interval.get(chapter, (12.0, 22.0))
        self.timer = self.rng.uniform(lo * 0.55, hi * 0.7)
        self.event_count = 0
        self.last_kind = ""

    def on_chapter(self, chapter: int) -> None:
        lo, hi = self.config.base_interval.get(chapter, (12.0, 22.0))
        self.timer = max(self.timer, self.rng.uniform(lo * 0.35, hi * 0.5))

    def update(self, dt: float, chapter: int, snapshot: dict[str, Any], memory, echo_state: str = "OBSERVING") -> dict[str, Any] | None:
        """Advance timer; when due, choose, emit and return one event payload."""
        if not self.enabled or chapter < 1:
            return None
        self.timer -= dt
        if self.timer > 0:
            return None
        lo, hi = self.config.base_interval.get(chapter, (12.0, 22.0))
        self.timer = self.rng.uniform(lo, hi)
        if echo_state == "HUNTING":
            self.timer += self.rng.uniform(4.0, 8.0)
            return None
        if echo_state == "ATTACKING":
            return None
        kind = self._choose_kind(chapter, memory, echo_state)
        payload = self._build_payload(kind, chapter, snapshot, memory)
        payload["kind"] = kind
        self.event_count += 1
        self.last_kind = kind
        self.bus.emit("anomaly:" + kind, **payload)
        self.bus.emit("anomaly", **payload)
        return payload

    def _choose_kind(self, chapter: int, memory, echo_state: str) -> str:
        weights = dict(self.EVENT_WEIGHTS.get(chapter, self.EVENT_WEIGHTS[2]))
        profile = memory.profile() if memory is not None else {}
        if profile.get("looks_behind_rate", 0.0) > 0.15 or profile.get("looks_behind", 0) >= 5:
            weights["behind"] = weights.get("behind", 0.0) + 1.3
        if profile.get("run_ratio", 0.0) > 0.2:
            weights["distant_steps"] = weights.get("distant_steps", 0.0) + 1.0
        if profile.get("avoided_count", 0) > 0:
            weights["lure"] = weights.get("lure", 0.0) + 0.9
        if echo_state in ("SEARCHING", "STALKING"):
            weights["whisper"] = weights.get("whisper", 0.0) + 0.7
            weights["behind"] = weights.get("behind", 0.0) + 0.6
        kinds = [k for k, w in weights.items() if w > 0 and (chapter >= 2 or k in ("flicker", "creak", "distant_steps"))]
        if not kinds:
            return "flicker"
        # Avoid the same event twice in a row when alternatives exist.
        if len(kinds) > 1 and self.last_kind in kinds:
            kinds = [k for k in kinds if k != self.last_kind] or kinds
        values = [weights[k] for k in kinds]
        return self.rng.choices(kinds, weights=values, k=1)[0]

    def _build_payload(self, kind: str, chapter: int, snapshot: dict[str, Any], memory) -> dict[str, Any]:
        import math

        pos = snapshot.get("position", (0.0, 0.0, 0.0))
        px, py, pz = float(pos[0]), float(pos[1]), float(pos[2])
        yaw = float(snapshot.get("yaw", 0.0))
        fx, fz = math.sin(yaw), math.cos(yaw)
        room = snapshot.get("room_id", "")
        base: dict[str, Any] = {"chapter": chapter, "room_id": room}
        if kind == "flicker":
            base["room_id"] = room
        elif kind == "blackout":
            base["room_id"] = room
            base["duration"] = 2.5 if chapter < 4 else 3.5
        elif kind == "creak":
            base["position"] = (px + self.rng.uniform(-4, 4), py + 1.5, pz + self.rng.uniform(-4, 4))
        elif kind == "distant_steps":
            # Sounds come from behind or from an adjacent unseen side.
            side = -1.0 if self.last_kind != "behind" else 1.0
            dist = self.rng.uniform(3.5, 6.0) if profile_is_runner(memory) else self.rng.uniform(4.5, 7.5)
            base["position"] = (px - fx * dist + fz * side * 1.2, py, pz - fz * dist - fx * side * 1.2)
            base["count"] = self.rng.randint(3, 5)
        elif kind == "behind":
            base["position"] = (px - fx * 2.2, py, pz - fz * 2.2)
            base["room_id"] = room
        elif kind == "whisper":
            side = self.rng.choice((-1.0, 1.0))
            base["position"] = (px + fz * side * 2.0, py + 0.6, pz - fx * side * 2.0)
        elif kind == "auto_door":
            base["mode"] = "any"
            base["room_id"] = room
        elif kind == "haunt_object":
            base["exclude_room"] = room
        elif kind == "lure":
            avoided = []
            try:
                avoided = memory.avoided_rooms(limit=3)
            except Exception:
                avoided = []
            target = self.rng.choice(avoided) if avoided else ""
            base["target_room"] = target if isinstance(target, str) else (target[0] if isinstance(target, tuple) else "")
            base["used_memory"] = bool(base["target_room"])
        return base


def profile_is_runner(memory) -> bool:
    if memory is None:
        return False
    try:
        return memory.profile().get("run_ratio", 0.0) > 0.2
    except Exception:
        return False
