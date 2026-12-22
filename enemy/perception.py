"""ECHO's senses: sight cone + close presence, sound, never omniscience. Pure Python."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from player.player import PlayerSnapshot
from world.room_generator import WorldGrid, in_stair_region


@dataclass
class NoiseStimulus:
    x: float
    y: float
    z: float
    layer: int
    room_id: str
    loudness: float  # 0..1
    kind: str = "step"
    time: float = 0.0
    seq: int = 0

    @property
    def position(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)


@dataclass
class SightResult:
    seen: bool = False
    distance: float = 999.0
    within_fov: bool = False
    confidence: float = 0.0
    blocked_by: str = ""


@dataclass
class HearingResult:
    heard: bool = False
    stimulus: NoiseStimulus | None = None
    effective_radius: float = 0.0
    distance: float = 999.0


@dataclass
class PerceptionResult:
    sight: SightResult = field(default_factory=SightResult)
    hearing: HearingResult = field(default_factory=HearingResult)
    seen: bool = False
    heard: bool = False


class Perception:
    """Line-of-sight and hearing checks. It reads only what is explicitly passed."""

    def __init__(self, sight_range: float = 9.0, fov_deg: float = 100.0, close_range: float = 1.5,
                 hearing_range: float = 8.5) -> None:
        self.sight_range = float(sight_range)
        self.fov_deg = float(fov_deg)
        self.close_range = float(close_range)
        self.hearing_range = float(hearing_range)

    def configure(self, sight_range: float, fov_deg: float, close_range: float, hearing_range: float) -> None:
        self.sight_range = float(sight_range)
        self.fov_deg = float(fov_deg)
        self.close_range = float(close_range)
        self.hearing_range = float(hearing_range)

    def can_see(self, enemy_pos: tuple[float, float, float], enemy_layer: int, enemy_yaw: float,
                player: PlayerSnapshot, grid: WorldGrid, blocked_sight: set, extra_range: float = 0.0,
                darkness_bonus: bool = False) -> SightResult:
        dx = player.x - enemy_pos[0]
        dz = player.z - enemy_pos[2]
        dy = (player.y + 0.8) - (enemy_pos[1] + 1.3)
        flat = math.hypot(dx, dz)
        dist = math.sqrt(flat * flat + dy * dy)
        effective = self.sight_range + extra_range
        if darkness_bonus:
            effective += 1.5
        if player.crouching:
            effective *= 0.62
        if player.flashlight_on:
            effective *= 1.30
        if not player.moving and player.crouching:
            effective *= 0.84
        if dist > effective:
            return SightResult(False, dist, False, 0.0, "range")
        # Layer check: only the open stair region permits cross-layer sight.
        if enemy_layer != player.layer:
            if not (in_stair_region(player.x, player.z) and in_stair_region(enemy_pos[0], enemy_pos[2])):
                return SightResult(False, dist, False, 0.0, "layer")
        # Vertical separation (balcony/ceiling) is not part of this building's playable sight.
        if abs((player.y) - enemy_pos[1]) > 2.4 and player.layer == enemy_layer:
            return SightResult(False, dist, False, 0.0, "height")
        enemy_eye = (enemy_pos[0], enemy_pos[1] + 1.45, enemy_pos[2])
        player_eye = (player.x, player.y + (1.0 if player.crouching else 1.5), player.z)
        if not grid.line_of_sight(enemy_eye, player_eye, enemy_layer, player.layer, blocked_sight):
            return SightResult(False, dist, False, 0.0, "wall")
        if flat < 1e-4:
            within_fov = True
        else:
            fwd = (math.sin(enemy_yaw), math.cos(enemy_yaw))
            dot = (fwd[0] * dx + fwd[1] * dz) / flat
            half_fov = math.cos(math.radians(self.fov_deg) * 0.5)
            within_fov = dot >= half_fov
        seen = within_fov or dist <= self.close_range
        confidence = 0.0
        if seen:
            confidence = max(0.2, min(1.0, 1.0 - dist / max(1.0, effective) * 0.6))
            if player.flashlight_on:
                confidence = min(1.0, confidence + 0.15)
        return SightResult(seen, dist, within_fov, confidence, "" if seen else "fov")

    def can_hear(self, enemy_pos: tuple[float, float, float], enemy_layer: int, stimulus: NoiseStimulus,
                 grid: WorldGrid, blocked_sight: set, hearing_multiplier: float = 1.0) -> tuple[bool, float, float]:
        """Return (heard, distance, effective_radius). Walls muffle sound."""
        dx = stimulus.x - enemy_pos[0]
        dz = stimulus.z - enemy_pos[2]
        dy = stimulus.y - enemy_pos[1]
        flat = math.hypot(dx, dz)
        dist = math.sqrt(flat * flat + dy * dy)
        radius = self.hearing_range * max(0.0, min(1.2, stimulus.loudness)) * hearing_multiplier
        # Sound passes through floors with heavy muffling.
        if stimulus.layer != enemy_layer and not (in_stair_region(stimulus.x, stimulus.z) and in_stair_region(enemy_pos[0], enemy_pos[2])):
            radius *= 0.55
        if radius <= 0.0:
            return False, dist, radius
        if dist > radius:
            return False, dist, radius
        # A wall between source and listener muffles, but loud sounds still carry.
        if not grid.line_of_sight((enemy_pos[0], enemy_pos[1] + 1.4, enemy_pos[2]),
                                  (stimulus.x, stimulus.y + 1.0, stimulus.z), enemy_layer, stimulus.layer, blocked_sight):
            radius *= 0.66
            if dist > radius:
                return False, dist, radius
        return True, dist, radius

    def best_noise(self, enemy_pos: tuple[float, float, float], enemy_layer: int, noises: list[NoiseStimulus],
                   grid: WorldGrid, blocked_sight: set, hearing_multiplier: float = 1.0) -> HearingResult:
        best: NoiseStimulus | None = None
        best_score = -1e9
        best_dist = 999.0
        best_radius = 0.0
        for stimulus in noises:
            heard, dist, radius = self.can_hear(enemy_pos, enemy_layer, stimulus, grid, blocked_sight, hearing_multiplier)
            if not heard:
                continue
            score = stimulus.loudness * 4.0 - dist * 0.15 + stimulus.time * 0.02
            if score > best_score:
                best, best_score, best_dist, best_radius = stimulus, score, dist, radius
        return HearingResult(best is not None, best, best_radius, best_dist)

    def update(self, enemy_pos: tuple[float, float, float], enemy_layer: int, enemy_yaw: float,
               player: PlayerSnapshot, noises: list[NoiseStimulus], grid: WorldGrid, blocked_sight: set,
               extra_range: float = 0.0, hearing_multiplier: float = 1.0, darkness_bonus: bool = False) -> PerceptionResult:
        sight = self.can_see(enemy_pos, enemy_layer, enemy_yaw, player, grid, blocked_sight, extra_range, darkness_bonus)
        hearing = self.best_noise(enemy_pos, enemy_layer, noises, grid, blocked_sight, hearing_multiplier)
        return PerceptionResult(sight=sight, hearing=hearing, seen=sight.seen, heard=hearing.heard)
