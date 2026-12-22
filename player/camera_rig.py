"""First-person camera rig: mouse look, head bob, breathing and FOV. Ursina-facing."""
from __future__ import annotations

import math


class CameraRig:
    def __init__(self, settings) -> None:
        from ursina import camera
        self.camera = camera
        self.settings = settings
        self._roll = 0.0
        self._fov = float(settings.fov)
        self.downed = 0.0
        self.shake = 0.0
        self._breath = 0.0
        try:
            camera.clip_plane_near = 0.045
            camera.clip_plane_far = 85.0
        except Exception:
            pass

    def apply_settings(self, settings) -> None:
        self.settings = settings

    def snap(self, player, now: float = 0.0) -> None:
        self._fov = float(self.settings.fov)
        self.update_camera(player, now, dt=0.0, bob_offset=(0.0, 0.0))

    def update(self, player, now: float, dt: float, mouse_velocity: tuple[float, float], mouse_locked: bool) -> tuple[float, float]:
        """Apply mouse look and return (dyaw_deg, dpitch_deg) for observation tracking."""
        dyaw = dpitch = 0.0
        if mouse_locked and player is not None:
            sens = float(self.settings.mouse_sensitivity)
            dx, dy = float(mouse_velocity[0]), float(mouse_velocity[1])
            # Clamp extreme spikes from alt-tab or lock transitions.
            dx = max(-0.6, min(0.6, dx))
            dy = max(-0.6, min(0.6, dy))
            dyaw = dx * sens
            dpitch = dy * sens * (-1.0 if self.settings.invert_y else 1.0)
            player.turn(math.radians(dyaw), math.radians(dpitch))
            self._roll += (-dx * sens * 0.045 - self._roll) * min(1.0, dt * 8.0)
        else:
            self._roll += (0.0 - self._roll) * min(1.0, dt * 6.0)
        if player is None:
            return dyaw, dpitch
        self._breath += dt * (1.15 + (0.45 if getattr(player, "running", False) else 0.0))
        bob_x = bob_y = 0.0
        if self.settings.head_bob and dt > 0.0:
            amount = player.bob_amount
            bob_y = math.sin(player.bob_phase * 2.0) * 0.024 * amount
            bob_x = math.cos(player.bob_phase) * 0.014 * amount
        breath_y = math.sin(self._breath) * 0.006
        self.update_camera(player, now, dt, (bob_x, bob_y + breath_y))
        return dyaw, dpitch

    def update_camera(self, player, now: float, dt: float, bob_offset: tuple[float, float]) -> None:
        target_fov = float(self.settings.fov) + (3.5 if getattr(player, "running", False) else 0.0)
        if dt > 0.0:
            self._fov += (target_fov - self._fov) * min(1.0, dt * 5.0)
        else:
            self._fov = target_fov
        yaw = player.yaw
        pitch = player.pitch
        right_x, right_z = math.cos(yaw), -math.sin(yaw)
        # Slight extra camera shake from recent damage or a close attack.
        self.shake = max(0.0, self.shake - dt * 2.5) if dt > 0 else self.shake
        shake_x = math.sin(now * 53.0) * 0.018 * self.shake
        shake_y = math.cos(now * 47.0) * 0.016 * self.shake
        bob_x, bob_y = bob_offset
        eye = player.y + player.eye_height
        down = getattr(self, "downed", 0.0)
        eye -= down * 1.25
        px = player.x + right_x * (bob_x + shake_x)
        pz = player.z + right_z * (bob_x + shake_x)
        py = eye + bob_y + shake_y
        cam = self.camera
        cam.position = (px, py, pz)
        cam.rotation_x = -math.degrees(pitch) + math.sin(now * 1.1) * 0.15 + down * 35.0
        cam.rotation_y = math.degrees(yaw) + (math.sin(now * 0.7) * 0.1 if player.stability < 35.0 else 0.0)
        cam.rotation_z = self._roll + math.sin(now * 0.9) * 0.35 * max(0.0, (40.0 - player.stability) / 40.0) * -1.0
        try:
            cam.fov = self._fov
        except Exception:
            pass
