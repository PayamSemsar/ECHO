"""Player simulation: movement, stamina, vitals, flashlight, footsteps and observation events."""
from __future__ import annotations

import math
from dataclasses import dataclass

from player.controller import CharacterController, MoveControls
from player.inventory import Inventory
from world.room_generator import CollisionWorld, WorldGrid, WorldRuntime


def angle_delta(target: float, current: float) -> float:
    """Shortest signed angle from current to target in radians."""
    return (target - current + math.pi) % (2 * math.pi) - math.pi


def _as_float(value, default: float = 0.0) -> float:
    """Convert a saved value to a finite float, or return the default."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if result != result or result in (float("inf"), float("-inf")):
        return default
    return result


def _as_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class PlayerSnapshot:
    x: float
    y: float
    z: float
    yaw: float
    pitch: float
    layer: int
    room_id: str
    crouching: bool
    running: bool
    moving: bool
    flashlight_on: bool
    hidden: bool
    speed: float
    health: float
    stability: float


class Player:
    WALK_STEP = 1.52
    RUN_STEP = 1.95
    CROUCH_STEP = 2.15

    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> None:
        self.controller = CharacterController(x, y, z)
        self.yaw = 0.0
        self.pitch = 0.0
        self.inventory = Inventory()
        self.health = 100.0
        self.stability = 100.0
        self.max_health = 100.0
        self.max_stability = 100.0
        self.stamina = 100.0
        self.max_stamina = 100.0
        self.exhausted = False
        self.flashlight_on = False
        self.flashlight_battery = 100.0
        self.flashlight_battery_max = 100.0
        self.step_accum = 0.0
        self.bob_phase = 0.0
        self.bob_amount = 0.0
        self.noise_level = 0.0
        self.room_id = ""
        self.layer = 0
        self.hidden = False
        self.hide_timer = 0.0
        self.hide_recorded_here = False
        self.moving = False
        self.running = False
        self.crouching = False
        self.speed = 0.0
        # Look-behind detector
        self._turn_direction = 0
        self._turn_accum = 0.0
        self._look_cooldown = 0.0
        self._look_rest = 0.0
        self._tracked_yaw = 0.0
        self.look_events = 0

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def x(self) -> float:
        return self.controller.x

    @property
    def y(self) -> float:
        return self.controller.y

    @property
    def z(self) -> float:
        return self.controller.z

    @property
    def position(self) -> tuple[float, float, float]:
        return self.controller.x, self.controller.y, self.controller.z

    @property
    def eye_height(self) -> float:
        return self.controller.eye_height

    @property
    def eye_position(self) -> tuple[float, float, float]:
        return self.controller.x, self.controller.y + self.controller.eye_height, self.controller.z

    def set_position(self, x: float, y: float, z: float, grid: WorldGrid | None = None) -> None:
        floor = None
        if grid is not None:
            floor = grid.floor_at(x, z, y + 0.8)
        if floor is None:
            floor = y
        self.controller.set_position(x, floor, z)
        self.step_accum = 0.0
        self.hide_timer = 0.0
        self.hidden = False

    def set_look(self, yaw: float, pitch: float) -> None:
        self.yaw = float(yaw)
        self.pitch = max(-1.35, min(1.35, pitch))
        self._tracked_yaw = self.yaw
        self._turn_accum = 0.0
        self._turn_direction = 0

    def turn(self, delta_yaw: float, delta_pitch: float) -> None:
        self.yaw = (self.yaw + delta_yaw + math.pi) % (2 * math.pi) - math.pi
        self.pitch = max(-1.35, min(1.35, self.pitch + delta_pitch))

    def forward_vector(self) -> tuple[float, float, float]:
        cp = math.cos(self.pitch)
        return (math.sin(self.yaw) * cp, math.sin(self.pitch), math.cos(self.yaw) * cp)

    def flat_forward(self) -> tuple[float, float]:
        return (math.sin(self.yaw), math.cos(self.yaw))

    # ------------------------------------------------------------------
    # Main update
    # ------------------------------------------------------------------
    def update(self, dt: float, controls: MoveControls, runtime: WorldRuntime, collision: CollisionWorld, grid: WorldGrid) -> dict:
        dt = max(0.0, min(dt, 0.08))
        events: dict = {"footsteps": [], "jumped": False, "landed": False, "flashlight_toggled": None, "hide_spot": False}
        if dt <= 0.0:
            return events
        was_grounded = self.controller.grounded
        can_run = (not self.exhausted) and self.stamina > 0.5 and not controls.crouch
        cell = grid.cell_at(self.controller.x, self.controller.z, self.controller.y)
        layer = cell.layer if cell is not None else self.layer
        result = self.controller.update(dt, controls, self.yaw, collision, grid, can_run=can_run, layer=layer)
        moved = result["moved"]
        self.speed = result["speed"]
        self.moving = moved > 0.015
        self.crouching = controls.crouch or self.controller.crouch_blend > 0.55
        self.running = bool(controls.run and not self.crouching and self.moving and moved / dt > self.controller.walk_speed * 1.15)
        if result["jumped"]:
            events["jumped"] = True
        if result["landed"] and not was_grounded:
            events["landed"] = True
            self._emit_footstep(events, 0.85, "land")
            self.step_accum = 0.0

        # Stamina.
        if self.running:
            self.stamina = max(0.0, self.stamina - 17.0 * dt)
            if self.stamina <= 0.0:
                self.exhausted = True
        else:
            self.stamina = min(self.max_stamina, self.stamina + 11.0 * dt)
            if self.exhausted and self.stamina >= 22.0:
                self.exhausted = False

        # Footsteps and head bob.
        if self.controller.grounded and moved > 0.0:
            self.step_accum += moved
            self.bob_phase += moved * (7.2 if self.running else (5.8 if self.crouching else 6.3))
            if self.running:
                step_len = self.RUN_STEP
            elif self.crouching:
                step_len = self.CROUCH_STEP
            else:
                step_len = self.WALK_STEP
            if self.step_accum >= step_len:
                self.step_accum %= step_len
                if self.running:
                    self._emit_footstep(events, 1.0, "run")
                elif self.crouching:
                    self._emit_footstep(events, 0.14, "crouch")
                else:
                    self._emit_footstep(events, 0.48, "walk")
        else:
            self.step_accum = min(self.step_accum, 0.6)
        target_bob = 1.0 if (self.moving and self.controller.grounded and not self.crouching) else (0.35 if self.crouching and self.moving else 0.0)
        self.bob_amount += (target_bob - self.bob_amount) * min(1.0, dt * 6.0)

        # Flashlight battery.
        self.flashlight_on = bool(self.flashlight_on and self.inventory.has_item("flashlight") and self.flashlight_battery > 0.0)
        if self.flashlight_on:
            self.flashlight_battery = max(0.0, self.flashlight_battery - 0.34 * dt)
            if self.flashlight_battery <= 0.0:
                self.flashlight_on = False
                events["flashlight_toggled"] = False

        # Hidden state (crouched, motionless, flashlight off) and hide memory.
        self.hidden = bool(self.crouching and not self.moving and self.controller.grounded and not self.flashlight_on)
        if self.hidden:
            self.hide_timer += dt
            if self.hide_timer >= 4.0 and not self.hide_recorded_here:
                self.hide_recorded_here = True
                events["hide_spot"] = True
        else:
            self.hide_timer = 0.0
            self.hide_recorded_here = False

        self.noise_level = self._current_noise()
        return events

    def _emit_footstep(self, events: dict, loudness: float, kind: str) -> None:
        # Crouching footsteps are audible only at very short range.
        if kind == "walk" and self.controller.grounded and not self.moving:
            return
        events["footsteps"].append({"loudness": loudness, "kind": kind})

    def _current_noise(self) -> float:
        if not self.moving:
            return 0.0
        if self.crouching:
            return 0.14
        if self.running:
            return 1.0
        return 0.48

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def toggle_flashlight(self) -> bool:
        if not self.inventory.has_item("flashlight"):
            return False
        if not self.flashlight_on and self.flashlight_battery <= 0.0:
            return False
        self.flashlight_on = not self.flashlight_on
        return self.flashlight_on

    def use_battery(self) -> str:
        if not self.inventory.has_item("battery"):
            return "no_battery"
        if self.flashlight_battery >= self.flashlight_battery_max - 1.0:
            return "full"
        self.inventory.remove_item("battery", 1)
        self.flashlight_battery = min(self.flashlight_battery_max, self.flashlight_battery + 45.0)
        return "used"

    def flashlight_instability(self, now: float) -> float:
        """0..1 extra flicker amount. Low battery causes occasional dropouts."""
        battery = self.flashlight_battery
        if battery > 18.0:
            return 0.0
        t = 1.0 - battery / 18.0
        pulse = 0.5 + 0.5 * math.sin(now * (9.0 + 17.0 * t))
        dropout = 0.5 if math.sin(now * 27.3 + math.sin(now * 3.1)) > 0.72 else 0.0
        return min(1.0, t * (0.35 + 0.35 * pulse + 0.5 * dropout))

    # ------------------------------------------------------------------
    # Vitals
    # ------------------------------------------------------------------
    def apply_damage(self, health_loss: float = 0.0, stability_loss: float = 0.0) -> None:
        self.health = max(0.0, self.health - max(0.0, health_loss))
        self.stability = max(0.0, self.stability - max(0.0, stability_loss))

    def drain_stability(self, amount: float) -> None:
        self.stability = max(0.0, self.stability - max(0.0, amount))

    def recover_stability(self, dt: float, in_light: bool, calm: bool = True) -> None:
        if calm and in_light:
            self.stability = min(self.max_stability, self.stability + 1.1 * dt)

    def add_darkness_drain(self, dt: float) -> None:
        self.stability = max(0.0, self.stability - 0.28 * dt)

    @property
    def dead(self) -> bool:
        return self.health <= 0.0 or self.stability <= 0.0

    # ------------------------------------------------------------------
    # Observation helpers
    # ------------------------------------------------------------------
    def update_look_tracking(self, dt: float, yaw_now: float) -> bool:
        """Detect a deliberate quick turn of roughly 100+ degrees. Returns True once per turn."""
        old = self._tracked_yaw
        delta = angle_delta(yaw_now, old)
        self._tracked_yaw = yaw_now
        self._look_cooldown = max(0.0, self._look_cooldown - dt)
        if self._look_cooldown > 0.0:
            self._turn_accum = 0.0
            self._turn_direction = 0
            return False
        if abs(delta) > 0.22:
            self._turn_accum = 0.0
            self._turn_direction = 0
            self._look_rest = 0.0
            return False
        if abs(delta) > 0.012:
            direction = 1 if delta > 0 else -1
            if self._turn_direction != 0 and direction != self._turn_direction:
                self._turn_accum = 0.0
            self._turn_direction = direction
            self._turn_accum += delta
            self._look_rest = 0.0
            if abs(self._turn_accum) >= math.radians(105.0):
                self._turn_accum = 0.0
                self._turn_direction = 0
                self._look_cooldown = 2.4
                self.look_events += 1
                return True
        else:
            self._look_rest += dt
            if self._look_rest > 1.1:
                self._turn_accum = 0.0
                self._turn_direction = 0
        return False

    def snapshot(self, grid: WorldGrid) -> PlayerSnapshot:
        feet = self.controller.y
        cell = grid.cell_at(self.controller.x, self.controller.z, feet)
        layer = cell.layer if cell else 0
        room = cell.room_id if cell else self.room_id
        self.layer = layer
        self.room_id = room
        return PlayerSnapshot(
            x=self.controller.x, y=self.controller.y, z=self.controller.z,
            yaw=self.yaw, pitch=self.pitch, layer=layer, room_id=room,
            crouching=self.crouching, running=self.running, moving=self.moving,
            flashlight_on=self.flashlight_on, hidden=self.hidden, speed=self.speed,
            health=self.health, stability=self.stability,
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "position": [self.controller.x, self.controller.y, self.controller.z],
            "yaw": self.yaw,
            "pitch": self.pitch,
            "health": self.health,
            "stability": self.stability,
            "stamina": self.stamina,
            "flashlight_on": self.flashlight_on,
            "flashlight_battery": self.flashlight_battery,
            "room_id": self.room_id,
            "layer": self.layer,
            "inventory": self.inventory.to_dict(),
        }

    def load_dict(self, data: dict, grid: WorldGrid) -> None:
        if not isinstance(data, dict):
            return
        pos = data.get("position", [0.0, 0.0, 0.0])
        if not (isinstance(pos, (list, tuple)) and len(pos) == 3):
            pos = [0.0, 0.0, 0.0]
        try:
            x, y, z = float(pos[0]), float(pos[1]), float(pos[2])
        except Exception:
            x, y, z = 0.0, 0.0, 0.0
        self.set_position(x, y, z, grid)
        try:
            self.yaw = _as_float(data.get("yaw", 0.0))
            self.pitch = max(-1.35, min(1.35, _as_float(data.get("pitch", 0.0))))
            self._tracked_yaw = self.yaw
            self._turn_accum = 0.0
            self._turn_direction = 0
            self.health = max(1.0, min(self.max_health, _as_float(data.get("health", 100.0), 100.0)))
            self.stability = max(1.0, min(self.max_stability, _as_float(data.get("stability", 100.0), 100.0)))
            self.stamina = max(0.0, min(self.max_stamina, _as_float(data.get("stamina", 100.0), 100.0)))
            self.flashlight_battery = max(0.0, min(self.flashlight_battery_max, _as_float(data.get("flashlight_battery", 100.0), 100.0)))
            self.inventory = Inventory.from_dict(data.get("inventory"))
            self.flashlight_on = bool(data.get("flashlight_on", False)) and self.inventory.has_item("flashlight") and self.flashlight_battery > 0.0
            self.room_id = str(data.get("room_id", ""))
            self.layer = _as_int(data.get("layer", 0), 0)
        except Exception:
            # A damaged save must never stop the game from loading.
            self.yaw = 0.0
            self.pitch = 0.0
            self._tracked_yaw = 0.0
            self._turn_accum = 0.0
            self._turn_direction = 0
            self.health = self.max_health
            self.stability = self.max_stability
            self.stamina = self.max_stamina
            self.flashlight_battery = self.flashlight_battery_max
            self.inventory = Inventory()
            self.flashlight_on = False
            self.room_id = ""
            self.layer = 0
        self.bob_phase = 0.0
        self.step_accum = 0.0
        self.hide_timer = 0.0
        self.hidden = False
