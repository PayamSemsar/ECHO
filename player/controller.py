"""Kinematic first-person character controller. Pure Python."""
from __future__ import annotations

import math
from dataclasses import dataclass

from world.room_generator import CollisionWorld, WorldGrid


@dataclass
class MoveControls:
    move_x: float = 0.0      # strafe: +1 right, -1 left
    move_z: float = 0.0      # forward: +1 forward, -1 back
    run: bool = False
    crouch: bool = False
    jump: bool = False       # edge-triggered by GameManager


class CharacterController:
    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> None:
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
        self.vy = 0.0
        self.grounded = True
        self.radius = 0.27
        self.walk_speed = 2.35
        self.run_speed = 4.35
        self.crouch_speed = 1.25
        self.jump_speed = 3.55
        self.gravity = 11.5
        self.crouch_blend = 0.0  # 0 standing, 1 fully crouched
        self.speed = 0.0
        self.moved_distance = 0.0
        self.target_speed = 0.0
        self.eye_height = 1.62
        self.stand_eye = 1.62
        self.crouch_eye = 0.98

    def update(self, dt: float, controls: MoveControls, yaw: float, collision: CollisionWorld, grid: WorldGrid,
               can_run: bool = True, layer: int = 0) -> dict:
        dt = max(0.0, min(dt, 0.08))
        if dt == 0.0:
            return {"moved": 0.0, "jumped": False, "landed": False, "speed": 0.0, "hit_wall": False}
        # Crouch blend.
        goal = 1.0 if controls.crouch else 0.0
        rate = 7.5 * dt
        self.crouch_blend += max(-rate, min(rate, goal - self.crouch_blend))
        self.eye_height = self.stand_eye + (self.crouch_eye - self.stand_eye) * self.crouch_blend

        # Desired movement in world space.
        local_x = max(-1.0, min(1.0, float(controls.move_x)))
        local_z = max(-1.0, min(1.0, float(controls.move_z)))
        length = math.hypot(local_x, local_z)
        if length > 1.0:
            local_x /= length
            local_z /= length
            length = 1.0
        sin_y, cos_y = math.sin(yaw), math.cos(yaw)
        world_x = sin_y * local_z + cos_y * local_x
        world_z = cos_y * local_z - sin_y * local_x

        crouching = controls.crouch or self.crouch_blend > 0.55
        if crouching:
            target = self.crouch_speed
        elif controls.run and can_run and length > 0.1:
            target = self.run_speed
        else:
            target = self.walk_speed
        if local_z < -0.1 and not crouching:
            target *= 0.82  # walking backwards is slower
        self.target_speed = target
        desired_dx = world_x * target * dt
        desired_dz = world_z * target * dt
        old_x, old_z = self.x, self.z
        nx, nz, hit_x, hit_z = collision.move(self.x, self.z, desired_dx, desired_dz, self.radius, layer=layer)
        self.x, self.z = nx, nz
        self.moved_distance = math.hypot(self.x - old_x, self.z - old_z)
        self.speed = self.moved_distance / dt

        # Jump + gravity.
        jumped = False
        landed = False
        if controls.jump and self.grounded:
            # Do not allow jumping when the ceiling space above is blocked by a solid cell layer.
            self.vy = self.jump_speed
            self.grounded = False
            jumped = True
        fall_speed = self.vy
        if not self.grounded:
            self.vy -= self.gravity * dt
            self.y += self.vy * dt
            floor = grid.floor_at(self.x, self.z, self.y, tolerance=0.62)
            if floor is not None and self.y <= floor + 0.001 and self.vy <= 0.0:
                self.y = floor
                self.vy = 0.0
                self.grounded = True
                landed = True
        else:
            floor = grid.floor_at(self.x, self.z, self.y, tolerance=0.62)
            if floor is None:
                # Stepped into a void (should not happen in the building). Fall safely.
                self.grounded = False
            elif floor < self.y - 0.7:
                self.grounded = False
            else:
                self.y = floor
                self.vy = 0.0
        return {
            "moved": self.moved_distance,
            "jumped": jumped,
            "landed": landed,
            "fall_speed": max(0.0, -fall_speed),
            "speed": self.speed,
            "hit_wall": bool(hit_x or hit_z),
        }

    def set_position(self, x: float, y: float, z: float) -> None:
        self.x, self.y, self.z = float(x), float(y), float(z)
        self.vy = 0.0
        self.grounded = True
        self.speed = 0.0
        self.target_speed = 0.0
        self.crouch_blend = 0.0
        self.eye_height = self.stand_eye
