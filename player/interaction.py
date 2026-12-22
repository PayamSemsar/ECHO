"""Focus-based interaction selection over a list of 3D interactables. Pure Python."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Interactable:
    id: str
    kind: str
    name: str
    position: tuple[float, float, float]
    radius: float = 2.3
    room_id: str = ""
    target_id: str = ""
    enabled: bool = True
    meta: dict[str, Any] = field(default_factory=dict)

    def distance_to(self, eye: tuple[float, float, float]) -> float:
        return math.dist(eye, self.position)


class InteractionManager:
    """Finds the best interactable in front of the player.

    Selection uses reach (radius + small tolerance), aim alignment, and distance.
    Doors are slightly larger in reach so they are easy to use in dark corridors.
    """

    def __init__(self) -> None:
        self.items: dict[str, Interactable] = {}

    def add(self, item: Interactable) -> None:
        self.items[item.id] = item

    def remove(self, item_id: str) -> None:
        self.items.pop(item_id, None)

    def get(self, item_id: str) -> Interactable | None:
        return self.items.get(item_id)

    def set_enabled(self, item_id: str, enabled: bool) -> None:
        item = self.items.get(item_id)
        if item is not None:
            item.enabled = bool(enabled)

    def best(self, eye: tuple[float, float, float], forward: tuple[float, float, float],
             max_distance: float = 2.7, aim_assist: float = -0.25, up_penalty: float = 0.15) -> Interactable | None:
        best_item: Interactable | None = None
        best_score = -1e9
        flen = math.sqrt(forward[0] ** 2 + forward[1] ** 2 + forward[2] ** 2) or 1.0
        fx, fy, fz = forward[0] / flen, forward[1] / flen, forward[2] / flen
        for item in self.items.values():
            if not item.enabled:
                continue
            dx = item.position[0] - eye[0]
            dy = item.position[1] - eye[1]
            dz = item.position[2] - eye[2]
            dist = math.sqrt(dx * dx + dy * dy + dz * dz)
            reach = max(0.9, min(max_distance + 0.6, item.radius))
            if dist > reach:
                continue
            if dist < 1e-4:
                dot = 1.0
            else:
                dot = (dx * fx + dy * fy + dz * fz) / dist
            if dot < aim_assist:
                continue
            # Rooms separated by a floor should not steal focus. The y term does most of it;
            # a small extra penalty keeps interactions vertical-aware.
            score = dot * 1.45 - dist * 0.22 - abs(dy) * up_penalty
            if dist < 0.75:
                score += 0.25
            if score > best_score:
                best_score = score
                best_item = item
        return best_item
