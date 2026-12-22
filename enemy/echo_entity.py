"""Procedural ECHO entity: a tall, thin silhouette with a pale mask and luminous eye slits."""
from __future__ import annotations

import math

from enemy.state_machine import EchoState
from world.mesh_builder import MeshBuilder, shade


class EchoEntity:
    def __init__(self, lit_shader, unlit_shader, color) -> None:
        from ursina import Entity
        self.color = color
        self._Entity = Entity
        self._unlit_shader = unlit_shader
        self._build_mesh()
        self.body = Entity(model=self._body_mesh, shader=lit_shader, color=color.white, eternal=False, name="echo_body")
        self.eyes = Entity(model=self._eye_mesh, shader=unlit_shader, color=color.rgb(0.86, 0.92, 1.0), eternal=False,
                           name="echo_eyes", parent=self.body)
        self.mask = Entity(model=self._mask_mesh, shader=lit_shader, color=color.white, eternal=False, name="echo_mask",
                           parent=self.body)
        self.body.enabled = False
        self.visible = False
        self.state = EchoState.DORMANT.value
        self._phase = 0.0
        self._twitch = 0.0

    # ------------------------------------------------------------------
    def _build_mesh(self) -> None:
        b = MeshBuilder()
        skin = (0.036, 0.042, 0.052)
        dark = (0.022, 0.026, 0.034)
        bone = (0.30, 0.31, 0.33)
        # Long legs.
        for sign in (-1, 1):
            b.add_box((sign * 0.135, 0.56, 0.0), (0.115, 1.10, 0.13), dark)
            b.add_box((sign * 0.135, 0.08, 0.05), (0.13, 0.16, 0.27), dark)
            b.add_box((sign * 0.135, 0.59, 0.068), (0.08, 0.42, 0.022), skin)
        # Narrow torso.
        b.add_box((0, 1.52, 0.0), (0.42, 0.80, 0.24), skin)
        b.add_box((0, 1.88, 0.0), (0.64, 0.12, 0.25), skin)
        b.add_box((0, 1.18, 0.0), (0.34, 0.12, 0.23), skin)
        # Rib-like ridges on the chest.
        for i in range(3):
            b.add_box((0, 1.62 - i * 0.12, 0.126), (0.30 - i * 0.025, 0.028, 0.022), bone)
        # Hungry hollow stomach.
        b.add_box((0, 1.26, 0.123), (0.25, 0.2, 0.02), dark)
        # Long arms hanging below the knees.
        for sign in (-1, 1):
            b.add_box((sign * 0.36, 1.53, 0.02), (0.09, 0.72, 0.10), skin)
            b.add_box((sign * 0.385, 0.86, 0.075), (0.075, 0.68, 0.085), dark)
            b.add_box((sign * 0.39, 0.78, 0.075), (0.082, 0.08, 0.092), bone)
            # Long fingers.
            for f in (-1, 0, 1):
                b.add_box((sign * 0.39 + f * 0.024, 0.45 + abs(f) * 0.02, 0.085), (0.016, 0.25, 0.024), bone)
        # Neck and elongated head.
        b.add_box((0, 2.00, 0.01), (0.09, 0.2, 0.09), dark)
        b.add_box((0, 2.20, 0.0), (0.26, 0.34, 0.26), skin)
        b.add_box((0, 2.39, -0.03), (0.32, 0.09, 0.22), dark)  # flattened crown / hood
        # Distortion shards behind the shoulders.
        b.add_box((-0.22, 2.02, -0.17), (0.04, 0.46, 0.04), dark, yaw=14)
        b.add_box((0.27, 1.98, -0.16), (0.035, 0.36, 0.035), dark, yaw=-18)
        b.add_box((0.06, 2.10, -0.2), (0.03, 0.58, 0.03), dark, yaw=5)
        self._body_mesh = b.to_mesh()

        # Pale mask + dark sockets on a separate lit surface so it catches light eerily.
        m = MeshBuilder()
        m.add_box((0, 2.20, 0.128), (0.205, 0.27, 0.045), (0.60, 0.585, 0.54))
        m.add_box((0, 2.30, 0.154), (0.16, 0.035, 0.02), (0.26, 0.25, 0.23))
        for sign in (-1, 1):
            m.add_box((sign * 0.055, 2.23, 0.158), (0.062, 0.052, 0.02), (0.012, 0.012, 0.015))
        m.add_box((0, 2.10, 0.158), (0.014, 0.095, 0.02), (0.03, 0.025, 0.03))
        self._mask_mesh = m.to_mesh()

        # Luminous eye slits inside the sockets.
        e = MeshBuilder()
        for sign in (-1, 1):
            e.add_box((sign * 0.055, 2.232, 0.172), (0.042, 0.011, 0.012), (1.0, 1.0, 1.0))
        for i in range(3):
            e.add_box((0, 1.72 - i * 0.11, 0.152), (0.016, 0.012, 0.012), (0.55, 0.55, 0.55))
        self._eye_mesh = e.to_mesh()

    # ------------------------------------------------------------------
    def set_visible(self, visible: bool) -> None:
        self.visible = bool(visible)
        try:
            self.body.enabled = self.visible
        except Exception:
            pass

    def update_from_ai(self, dt: float, now: float, ai, player=None) -> None:
        state = ai.sm.state
        state_value = state.value
        if state_value == EchoState.DORMANT.value or not ai.active:
            self.set_visible(False)
            self.state = state_value
            return
        if not self.visible:
            self.set_visible(True)
        self.state = state_value
        self._phase += dt
        px, py, pz = ai.pos
        self.body.position = (px, py - 0.02, pz)
        self.body.rotation_y = math.degrees(ai.yaw)
        bob = 0.0
        sway = 0.0
        lean_z = 0.0
        lean_x = 0.0
        lunge = 0.0
        jitter_x = 0.0
        brightness = 0.86
        if state == EchoState.OBSERVING:
            bob = math.sin(now * 1.15) * 0.012
            sway = math.sin(now * 0.63) * 0.022
            lean_z = math.sin(now * 0.83) * 2.4
            brightness = 0.80 + 0.12 * math.sin(now * 1.7)
        elif state in (EchoState.INVESTIGATING, EchoState.SEARCHING):
            if ai.moving:
                bob = abs(math.sin(now * 7.5)) * 0.045
                sway = math.sin(now * 3.7) * 0.022
                lean_x = 4.0
            else:
                sway = math.sin(now * 0.9) * 0.02
                lean_z = math.sin(now * 2.1) * 6.0
            brightness = 0.92
        elif state == EchoState.STALKING:
            bob = math.sin(now * 2.1) * 0.01
            sway = math.sin(now * 1.45) * 0.035
            lean_z = math.sin(now * 0.9) * 3.6
            if ai.ambush_mode and ai.moving:
                bob = abs(math.sin(now * 6.6)) * 0.04
                lean_x = 6.0
            brightness = 0.92 + 0.16 * math.sin(now * 3.1)
        elif state == EchoState.HUNTING:
            bob = abs(math.sin(now * 13.0)) * 0.055 if ai.moving else 0.012
            lean_x = 9.0 if ai.moving else 3.0
            lean_z = math.sin(now * 23.0) * 2.0
            jitter_x = math.sin(now * 61.0) * 0.011
            brightness = 1.05 + 0.25 * math.sin(now * 17.0)
        elif state == EchoState.ATTACKING:
            phase = min(1.0, ai.attack_timer / 0.66)
            attack_curve = math.sin(math.pi * min(1.0, phase / 0.82)) ** 0.7
            lunge = 0.62 * attack_curve
            lean_x = -17.0 * attack_curve
            jitter_x = math.sin(now * 71.0) * 0.018 * (1.0 - phase)
            brightness = 1.4
        elif state == EchoState.RETREATING:
            bob = abs(math.sin(now * 11.0)) * 0.045 if ai.moving else 0.01
            lean_x = 5.0
            sway = math.sin(now * 5.0) * 0.045
            brightness = 0.70 + 0.2 * math.sin(now * 9.0)
        self.body.y = py - 0.02 + bob
        self.body.x = px + jitter_x
        # Local tilt uses rotation_x (pitch) and rotation_z (lean). Keep rotation_y from AI.
        self.body.rotation_x = lean_x
        self.body.rotation_z = lean_z
        # Lunge is along the entity's local +Z, so move a dedicated child? The mask/eyes follow the body;
        # applying the offset to body position in world space keeps everything aligned.
        fx, fz = math.sin(ai.yaw), math.cos(ai.yaw)
        self.body.x += fx * lunge
        self.body.z = pz + fz * lunge
        try:
            if state == EchoState.ATTACKING:
                self.eyes.color = self.color.rgb(1.0, 0.20, 0.16)
            elif state == EchoState.HUNTING:
                self.eyes.color = self.color.rgb(1.0, 0.42, 0.30)
            elif state == EchoState.STALKING:
                self.eyes.color = self.color.rgb(0.72, 0.86, 1.0)
            else:
                self.eyes.color = self.color.rgb(0.62 * brightness, 0.78 * brightness, 0.90 * brightness)
            # Subtle scaling glitch in aggressive states.
            if state in (EchoState.HUNTING, EchoState.ATTACKING):
                scale = 1.0 + 0.02 * math.sin(now * 39.0)
                self.body.scale = (scale, 1.0 + 0.03 * math.sin(now * 27.0), scale)
            else:
                self.body.scale = (1.0, 1.0, 1.0)
        except Exception:
            pass

    def set_pose_for_menu(self, position: tuple[float, float, float], yaw_deg: float) -> None:
        self.body.position = position
        self.body.rotation_y = yaw_deg
        self.body.scale = (1.0, 1.0, 1.0)
        self.body.rotation_x = 0.0
        self.body.rotation_z = 0.0
        self.set_visible(True)

    def destroy(self) -> None:
        self.visible = False
        try:
            from ursina import destroy
            destroy(self.body)
        except Exception:
            try:
                self.body.enabled = False
                self.mask.enabled = False
                self.eyes.enabled = False
            except Exception:
                pass
