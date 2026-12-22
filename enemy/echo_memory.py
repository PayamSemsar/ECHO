"""ECHO's structured behavioural memory. Pure Python and JSON-serialisable."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


DEFAULT_LURE_EXCLUDES = {"ramp", "core", "vault", "stairtop"}


class EchoMemory:
    """Stores observations about the player and derives predictions from them.

    Nothing in this class reads the player's live position. It only knows what
    was explicitly recorded through the observe_* / record_* methods.
    """

    def __init__(self) -> None:
        self.clock: float = 0.0
        self.total_time: float = 0.0
        self.room_visits: dict[str, int] = defaultdict(int)
        self.room_time: dict[str, float] = defaultdict(float)
        self.last_enter: dict[str, float] = {}
        # Hiding
        self.hide_rooms: dict[str, int] = defaultdict(int)
        self.hide_cells: dict[str, int] = defaultdict(int)  # key "layer:x:z"
        self.hide_events: list[dict[str, Any]] = []
        # Attention
        self.looks_behind: int = 0
        self.look_behind_times: list[float] = []
        self.look_behind_rooms: dict[str, int] = defaultdict(int)
        # Movement
        self.run_time: float = 0.0
        self.walk_time: float = 0.0
        self.crouch_time: float = 0.0
        # Doors and routes
        self.door_usage: dict[str, int] = defaultdict(int)
        self.door_after_room: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.transitions: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.recent_doors: deque[str] = deque(maxlen=10)
        self.escape_routes: dict[str, int] = defaultdict(int)  # "from>to|door"
        # Interactions
        self.interactions: dict[str, int] = defaultdict(int)
        self.interaction_kinds: dict[str, int] = defaultdict(int)
        self.recent_interactions: deque[str] = deque(maxlen=12)
        # Optional story/difficulty weights. ECHO's memory can decay on easier modes.
        self.retention: float = 1.0

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------
    def tick(self, dt: float, room_id: str = "") -> None:
        dt = max(0.0, float(dt))
        self.clock += dt
        self.total_time += dt
        if room_id:
            self.room_time[room_id] = self.room_time.get(room_id, 0.0) + dt

    def record_room_enter(self, room_id: str, t: float | None = None) -> None:
        when = self.clock if t is None else float(t)
        self.room_visits[room_id] = self.room_visits.get(room_id, 0) + 1
        self.last_enter[room_id] = when

    def observe_look_behind(self, room_id: str, t: float | None = None) -> None:
        when = self.clock if t is None else float(t)
        self.looks_behind += 1
        self.look_behind_times.append(when)
        self.look_behind_times = self.look_behind_times[-60:]
        if room_id:
            self.look_behind_rooms[room_id] = self.look_behind_rooms.get(room_id, 0) + 1

    def observe_movement(self, mode: str, dt: float) -> None:
        dt = max(0.0, float(dt))
        if mode == "run":
            self.run_time += dt
        elif mode == "crouch":
            self.crouch_time += dt
        elif mode == "walk":
            self.walk_time += dt

    def record_hide(self, room_id: str, cell: tuple[int, int, int], t: float | None = None) -> None:
        when = self.clock if t is None else float(t)
        self.hide_rooms[room_id] = self.hide_rooms.get(room_id, 0) + 1
        key = f"{cell[0]}:{cell[1]}:{cell[2]}"
        self.hide_cells[key] = self.hide_cells.get(key, 0) + 1
        self.hide_events.append({"room_id": room_id, "cell": list(cell), "t": when})
        self.hide_events = self.hide_events[-40:]

    def record_door_use(self, door_id: str, from_room: str, to_room: str, t: float | None = None, fleeing: bool = False) -> None:
        _ = t
        self.door_usage[door_id] = self.door_usage.get(door_id, 0) + 1
        if from_room:
            self.door_after_room[from_room][door_id] = self.door_after_room[from_room].get(door_id, 0) + 1
            if to_room:
                self.transitions[from_room][to_room] = self.transitions[from_room].get(to_room, 0) + 1
        self.recent_doors.append(door_id)
        if fleeing and from_room and to_room:
            key = f"{from_room}>{to_room}|{door_id}"
            # Escape routes count double so they outrank ordinary wandering.
            self.escape_routes[key] = self.escape_routes.get(key, 0) + 2

    def record_interaction(self, target_id: str, kind: str, t: float | None = None) -> None:
        _ = t
        self.interactions[target_id] = self.interactions.get(target_id, 0) + 1
        self.interaction_kinds[kind] = self.interaction_kinds.get(kind, 0) + 1
        self.recent_interactions.append(target_id)

    # ------------------------------------------------------------------
    # Derived knowledge
    # ------------------------------------------------------------------
    def look_behind_rate(self, window: float = 180.0) -> float:
        """Look-behinds in the recent window, normalised so a frequent looker approaches 1."""
        if not self.look_behind_times:
            return 0.0
        cutoff = self.clock - window
        recent = sum(1 for t in self.look_behind_times if t >= cutoff)
        return min(1.0, recent / max(6.0, window / 30.0))

    def run_ratio(self) -> float:
        total = self.run_time + self.walk_time + self.crouch_time
        if total <= 0.01:
            return 0.0
        return self.run_time / total

    def favorite_rooms(self, n: int = 3, by: str = "visits") -> list[tuple[str, float]]:
        keys = set(self.room_visits) | set(self.room_time)
        if by == "time":
            ranked = sorted(keys, key=lambda r: (-self.room_time.get(r, 0.0), -self.room_visits.get(r, 0), r))
            return [(r, float(self.room_time.get(r, 0.0))) for r in ranked[:n]]
        ranked = sorted(keys, key=lambda r: (-self.room_visits.get(r, 0), -self.room_time.get(r, 0.0), r))
        return [(r, float(self.room_visits.get(r, 0))) for r in ranked[:n]]

    def favorite_hide_rooms(self, n: int = 3) -> list[tuple[str, int]]:
        ranked = sorted(self.hide_rooms.items(), key=lambda kv: (-kv[1], kv[0]))
        return [(r, int(count)) for r, count in ranked[:n] if count > 0]

    def favorite_hide_cells(self, n: int = 4) -> list[tuple[str, tuple[int, int, int], int]]:
        result: list[tuple[str, tuple[int, int, int], int]] = []
        for entry in reversed(self.hide_events):
            try:
                room = entry["room_id"]
                cell = tuple(int(v) for v in entry["cell"])
            except Exception:
                continue
            if len(cell) != 3:
                continue
            if any(existing[1] == cell for existing in result):
                continue
            result.append((room, cell, int(self.hide_cells.get(f"{cell[0]}:{cell[1]}:{cell[2]}", 1))))
            if len(result) >= n:
                break
        return result

    def favorite_door(self, from_room: str = "") -> str | None:
        if from_room and self.door_after_room.get(from_room):
            return max(self.door_after_room[from_room].items(), key=lambda kv: (kv[1], kv[0]))[0]
        return None

    def predicted_next_rooms(self, from_room: str, n: int = 3) -> list[str]:
        """Most likely rooms the player goes to next after `from_room`."""
        if not from_room:
            return [r for r, _ in self.favorite_rooms(n)]
        transitions = dict(self.transitions.get(from_room, {}))
        # Escape routes carry extra predictive weight.
        for key, count in self.escape_routes.items():
            try:
                pair, _door = key.split("|", 1)
                src, dst = pair.split(">", 1)
            except ValueError:
                continue
            if src == from_room:
                transitions[dst] = transitions.get(dst, 0) + count
        # Small prior from rooms the player likes overall.
        for room, visits in self.favorite_rooms(5):
            if room != from_room:
                transitions[room] = transitions.get(room, 0) + visits * 0.05
        ranked = sorted(transitions.items(), key=lambda kv: (-kv[1], kv[0]))
        return [room for room, _ in ranked[:n] if room != from_room]

    def favorite_route(self) -> tuple[str, str, str] | None:
        if not self.escape_routes:
            return None
        best = max(self.escape_routes.items(), key=lambda kv: (kv[1], kv[0]))
        try:
            pair, door = best[0].split("|", 1)
            src, dst = pair.split(">", 1)
            return src, dst, door
        except ValueError:
            return None

    def avoided_rooms(self, limit: int = 3, candidates: list[str] | None = None, exclude: set[str] | None = None) -> list[str]:
        """Rooms that have been available but where the player has spent almost no time."""
        excludes = set(exclude) if exclude is not None else set(DEFAULT_LURE_EXCLUDES)
        if candidates is None:
            from world.building_layout import ALL_ROOM_IDS
            candidates = [r for r in ALL_ROOM_IDS if r not in excludes]
        ranked = [r for r in candidates if self.room_visits.get(r, 0) == 0 and self.room_time.get(r, 0.0) < 1.0]
        # Least visited rooms first, deterministic.
        ranked.sort(key=lambda r: (self.room_visits.get(r, 0), self.room_time.get(r, 0.0), r))
        return ranked[:limit]

    def is_looker(self) -> bool:
        return self.looks_behind >= 5 and self.look_behind_rate() >= 0.18

    def is_runner(self) -> bool:
        return (self.run_time + self.walk_time + self.crouch_time) > 6.0 and self.run_ratio() > 0.22

    # ------------------------------------------------------------------
    # Profile and persistence
    # ------------------------------------------------------------------
    def profile(self) -> dict[str, Any]:
        top_rooms = self.favorite_rooms(4)
        hide_rooms = self.favorite_hide_rooms(3)
        top_door = max(self.door_usage.values(), default=0)
        return {
            "looks_behind": int(self.looks_behind),
            "looks_behind_rate": round(self.look_behind_rate(), 3),
            "hide_events": int(sum(self.hide_rooms.values())),
            "hide_rooms": [{"room": r, "count": int(c)} for r, c in hide_rooms],
            "run_ratio": round(self.run_ratio(), 3),
            "run_time": round(self.run_time, 1),
            "walk_time": round(self.walk_time, 1),
            "crouch_time": round(self.crouch_time, 1),
            "top_rooms": [{"room": r, "value": round(v, 1)} for r, v in top_rooms],
            "top_door": self.favorite_door() or "",
            "top_door_uses": int(top_door),
            "interactions": int(sum(self.interactions.values())),
            "unique_rooms": len(self.room_visits),
            "avoided_count": len(self.avoided_rooms(limit=8)),
            "total_time": round(self.total_time, 1),
            "favorite_route": self.favorite_route() or (),
            "total_evidence": round(sum(self.room_visits.values()) + self.looks_behind + sum(self.hide_rooms.values()) + top_door, 1),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "clock": self.clock,
            "total_time": self.total_time,
            "room_visits": dict(self.room_visits),
            "room_time": {k: round(float(v), 3) for k, v in self.room_time.items()},
            "last_enter": dict(self.last_enter),
            "hide_rooms": dict(self.hide_rooms),
            "hide_cells": dict(self.hide_cells),
            "hide_events": list(self.hide_events),
            "looks_behind": self.looks_behind,
            "look_behind_times": list(self.look_behind_times),
            "look_behind_rooms": dict(self.look_behind_rooms),
            "run_time": self.run_time,
            "walk_time": self.walk_time,
            "crouch_time": self.crouch_time,
            "door_usage": dict(self.door_usage),
            "door_after_room": {k: dict(v) for k, v in self.door_after_room.items()},
            "transitions": {k: dict(v) for k, v in self.transitions.items()},
            "recent_doors": list(self.recent_doors),
            "escape_routes": dict(self.escape_routes),
            "interactions": dict(self.interactions),
            "interaction_kinds": dict(self.interaction_kinds),
            "recent_interactions": list(self.recent_interactions),
            "retention": self.retention,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "EchoMemory":
        mem = cls()
        if not isinstance(data, dict):
            return mem
        try:
            mem.clock = float(data.get("clock", 0.0))
            mem.total_time = float(data.get("total_time", 0.0))
            mem.looks_behind = int(data.get("looks_behind", 0))
            mem.run_time = float(data.get("run_time", 0.0))
            mem.walk_time = float(data.get("walk_time", 0.0))
            mem.crouch_time = float(data.get("crouch_time", 0.0))
            mem.retention = max(0.0, min(1.0, float(data.get("retention", 1.0))))
        except Exception:
            pass
        for key in ("room_visits", "hide_rooms", "hide_cells", "look_behind_rooms", "door_usage",
                    "interactions", "interaction_kinds", "last_enter"):
            raw = data.get(key)
            if isinstance(raw, dict):
                target = getattr(mem, key)
                for k, v in raw.items():
                    try:
                        target[str(k)] = int(v) if key != "last_enter" else float(v)
                    except Exception:
                        continue
        raw = data.get("room_time")
        if isinstance(raw, dict):
            for k, v in raw.items():
                try:
                    mem.room_time[str(k)] = float(v)
                except Exception:
                    continue
        for key in ("door_after_room", "transitions"):
            raw = data.get(key)
            target = getattr(mem, key)
            if isinstance(raw, dict):
                for room, sub in raw.items():
                    if isinstance(sub, dict):
                        for k, v in sub.items():
                            try:
                                target[str(room)][str(k)] = int(v)
                            except Exception:
                                continue
        raw = data.get("escape_routes")
        if isinstance(raw, dict):
            for k, v in raw.items():
                try:
                    mem.escape_routes[str(k)] = int(v)
                except Exception:
                    continue
        for key in ("look_behind_times", "recent_doors", "recent_interactions"):
            raw = data.get(key)
            if isinstance(raw, list):
                if key == "look_behind_times":
                    for v in raw[-60:]:
                        try:
                            mem.look_behind_times.append(float(v))
                        except Exception:
                            pass
                else:
                    target = getattr(mem, key)
                    for v in raw:
                        target.append(str(v))
        raw = data.get("hide_events")
        if isinstance(raw, list):
            for entry in raw[-40:]:
                if isinstance(entry, dict) and isinstance(entry.get("cell"), list) and len(entry["cell"]) == 3:
                    try:
                        mem.hide_events.append({
                            "room_id": str(entry.get("room_id", "")),
                            "cell": [int(v) for v in entry["cell"]],
                            "t": float(entry.get("t", 0.0)),
                        })
                    except Exception:
                        continue
        return mem
