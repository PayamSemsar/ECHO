"""Procedural 3D world renderer for Halden House.

Turns the pure data in building_layout.py and the WorldGrid into Ursina meshes:
one lit architecture mesh, one lit decor mesh, one unlit glow mesh, plus
dynamic doors, pickups, screens, fixtures and hauntable props.
"""
from __future__ import annotations

import math
import random
from typing import Any

from player.interaction import Interactable, InteractionManager
from world import building_layout as L
from world.mesh_builder import MeshBuilder, shade
from world.objects import build_haunt_prop, build_prop
from world.room_generator import Cell, CollisionWorld, WorldGrid, WorldRuntime, edge_key


def _side_vectors(side: str) -> tuple[int, int, str, str]:
    """Return (dx, dz, boundary axis, tangent axis) for a cell side."""
    if side == "E":
        return 1, 0, "x", "z"
    if side == "W":
        return -1, 0, "x", "z"
    if side == "N":
        return 0, 1, "z", "x"
    return 0, -1, "z", "x"


def _rotate_local(ox: float, oz: float, rot_deg: float) -> tuple[float, float]:
    r = math.radians(rot_deg)
    c, s = math.cos(r), math.sin(r)
    return ox * c + oz * s, -ox * s + oz * c


class DoorVisual:
    """Hinged door panel driven by WorldRuntime door state."""

    def __init__(self, world: "WorldGenerator", spec: L.DoorSpec, center: tuple[float, float], base_y: float,
                 width: float, panels: list[Any], rot_y: float, swing: float,
                 collider_half: tuple[float, float], thickness: float = 0.17) -> None:
        self.world = world
        self.spec = spec
        self.id = spec.id
        self.center = center
        self.base_y = base_y
        self.width = width
        self.panels = panels  # list of (entity, closed_center)
        self.rot_y = rot_y
        self.swing = swing
        self.collider_half = collider_half
        self.collider_id = f"door_{spec.id}"
        self.progress = 0.0
        self.collider_active = False
        self.initialized = False
        # Hinge sits at one edge of the closed panel so it turns instead of
        # sliding sideways through the wall.
        self._hinges: list[tuple[float, float]] = []
        rad = math.radians(self.rot_y)
        ox = self.width / 2.0 * math.cos(rad)
        oz = -self.width / 2.0 * math.sin(rad)
        for _entity, pos in panels:
            self._hinges.append((pos[0] - ox, pos[2] - oz))

    def _target(self) -> float:
        return 1.0 if self.world.runtime.door_open(self.id) else 0.0

    def sync(self) -> None:
        self.progress = self._target()
        self._apply()
        self._sync_collider()
        self.initialized = True

    def _apply(self) -> None:
        angle = self.rot_y + self.swing * self.progress
        rad = math.radians(angle)
        ox = self.width / 2.0 * math.cos(rad)
        oz = -self.width / 2.0 * math.sin(rad)
        for index, (entity, _pos) in enumerate(self.panels):
            hx, hz = self._hinges[index]
            entity.x = hx + ox
            entity.z = hz + oz
            try:
                entity.rotation_y = angle
            except Exception:
                pass

    def _sync_collider(self) -> None:
        should_block = self.progress < 0.5
        cx, cz = self.center
        hx, hz = self.collider_half
        if should_block and not self.collider_active:
            self.world.collision.add(self.collider_id, cx - hx, cz - hz, cx + hx, cz + hz, layer=self.spec.layer)
            self.collider_active = True
        elif not should_block and self.collider_active:
            self.world.collision.remove(self.collider_id)
            self.collider_active = False

    def update(self, dt: float) -> None:
        target = self._target()
        if abs(target - self.progress) < 1e-4:
            return
        speed = 3.2 if target > self.progress else 4.2
        step = speed * dt
        if self.progress < target:
            self.progress = min(target, self.progress + step)
        else:
            self.progress = max(target, self.progress - step)
        self._apply()
        if (target >= 0.5) != self.collider_active:
            self._sync_collider()


class WorldGenerator:
    def __init__(self, grid: WorldGrid, runtime: WorldRuntime, settings, lighting, clock: float = 0.0) -> None:
        self.grid = grid
        self.runtime = runtime
        self.settings = settings
        self.lighting = lighting
        self.clock = clock
        self.collision = CollisionWorld(bucket_size=2.0)
        self.interaction = InteractionManager()
        self.entities: list[Any] = []
        self.doors: dict[str, DoorVisual] = {}
        self.pickup_entities: dict[str, Any] = {}
        self.pickup_visible: dict[str, bool] = {}
        self.haunt_entities: dict[str, Any] = {}
        self.haunt_specs: dict[str, L.HauntSpec] = {h.id: h for h in L.HAUNT_LIST}
        self.screens: dict[str, Any] = {}
        self.front_panels: list[tuple[Any, tuple[float, float, float]]] = []
        self.front_collider_added = False
        self.panel_indicator: Any = None
        self.lever_entity: Any = None
        self._unlit_entities: list[Any] = []
        self._built = False
        self._collider_counter = 0

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------
    def build(self) -> None:
        from ursina import Entity, color
        from world.lighting import get_unlit_shader
        unlit_with_fog_shader = get_unlit_shader()

        self.Entity = Entity
        self.color = color
        self.unlit_shader = unlit_with_fog_shader

        arch = MeshBuilder()
        decor = MeshBuilder()
        glow = MeshBuilder()
        self._arch, self._decor, self._glow = arch, decor, glow

        self._build_shell(arch, glow)
        self._build_doors(arch)
        self._build_front_door(arch)
        self._build_special_geometry(arch, decor, glow)
        self._build_fixtures(arch)
        self._build_props(decor, glow)
        self._build_interactables()
        self._build_pickups()
        self._build_haunts()
        self._build_screens()

        lit_shader = self.lighting.lit_shader
        arch_entity = Entity(model=arch.to_mesh(), shader=lit_shader, color=color.white, eternal=False, name="architecture")
        self.entities.append(arch_entity)
        self.lighting.register_entity(arch_entity)
        self.arch_entity = arch_entity

        if len(decor):
            decor_entity = Entity(model=decor.to_mesh(), shader=lit_shader, color=color.white, eternal=False, name="decor")
            self.entities.append(decor_entity)
            self.lighting.register_entity(decor_entity)
        if len(glow):
            glow_entity = Entity(model=glow.to_mesh(), shader=unlit_with_fog_shader, color=color.white, eternal=False, name="glow")
            self.entities.append(glow_entity)
            self._unlit_entities.append(glow_entity)

        # Initial dynamic state.
        for door in self.doors.values():
            door.sync()
        self.apply_runtime_state()
        self._built = True

    # ------------------------------------------------------------------
    # Architecture: floors, ceilings, walls, windows, doors frames
    # ------------------------------------------------------------------
    def _build_shell(self, arch: MeshBuilder, glow: MeshBuilder) -> None:
        floors_b = arch
        windows = set(L.WINDOWS)
        windows_handled: set[tuple[int, int, int, str]] = set()
        open_boundaries = L.OPEN_BOUNDARIES
        door_edges = set(self.grid.door_by_edge.keys())
        front_cells = set(L.FRONT_DOOR_CELLS)

        for cell in self.grid.cells.values():
            room = L.ROOMS[cell.room_id]
            base = L.BASEMENT_Y if cell.layer == 1 else 0.0
            parity = ((cell.x + cell.z) & 1)
            # Floors (ramp gets a sloped surface below).
            if not cell.ramp:
                fcol = shade(room.floor_color, 1.04 if parity else 0.95)
                arch.add_flat_quad(cell.x, cell.z, cell.x + 1, cell.z + 1, base, fcol, upward=True)
                ccol = shade(room.ceiling_color, 0.92 if parity else 1.0)
                arch.add_flat_quad(cell.x, cell.z, cell.x + 1, cell.z + 1, base + L.FLOOR_HEIGHT, ccol, upward=False)
            for side in ("E", "W", "N", "S"):
                dx, dz, baxis, taxis = _side_vectors(side)
                nx, nz = cell.x + dx, cell.z + dz
                neighbor = self.grid.cells_on_layer.get((cell.layer, nx, nz))
                if neighbor is not None and neighbor.room_id == cell.room_id:
                    continue
                if neighbor is not None:
                    key = edge_key(cell.node, neighbor.node)
                    if key in door_edges:
                        continue
                if (cell.layer, cell.x, cell.z, side) in open_boundaries:
                    continue
                if (cell.layer, cell.x, cell.z, side) in windows:
                    windows_handled.add((cell.layer, cell.x, cell.z, side))
                    self._add_window(arch, glow, cell, room, side, base)
                    continue
                if (cell.layer, cell.x, cell.z, side) in front_cells:
                    # The lobby front entrance is built separately.
                    continue
                self._add_wall_segment(arch, cell, room, side, neighbor, base)

        # Ramp floor, ceiling, steps and railing.
        self._build_ramp(arch, glow)

        # Any window specs that did not match a wall boundary are ignored safely.
        _ = windows_handled

    def _wall_geometry(self, cell: Cell, side: str) -> tuple[tuple[float, float], str]:
        if side == "E":
            return (cell.x + 1.0, cell.z + 0.5), "x"
        if side == "W":
            return (cell.x, cell.z + 0.5), "x"
        if side == "N":
            return (cell.x + 0.5, cell.z + 1.0), "z"
        return (cell.x + 0.5, cell.z), "z"

    def _add_wall_segment(self, arch: MeshBuilder, cell: Cell, room: L.RoomSpec, side: str, neighbor: Cell | None, base: float) -> None:
        (bx, bz), axis = self._wall_geometry(cell, side)
        is_ramp = cell.ramp
        center_y = base + 0.0 if not is_ramp else self.grid.center_height(cell)
        height = L.FLOOR_HEIGHT if not is_ramp else L.FLOOR_HEIGHT + 0.9
        mid_y = center_y + height / 2.0 if not is_ramp else center_y + height / 2.0 - 0.42
        tint = shade(room.wall_color, 0.96 + 0.07 * (((cell.x * 7 + cell.z * 13) % 5) / 4.0))
        thickness = 0.08 if neighbor is not None else 0.16
        # Offset inward from the boundary so the room side gets its own colour.
        inward = thickness / 2.0
        if side == "E":
            cx, cz = bx - inward, bz
            size = (thickness, height, 1.0)
            col = (bx - thickness, bz - 0.5, bx, bz + 0.5)
        elif side == "W":
            cx, cz = bx + inward, bz
            size = (thickness, height, 1.0)
            col = (bx, bz - 0.5, bx + thickness, bz + 0.5)
        elif side == "N":
            cx, cz = bx, bz - inward
            size = (1.0, height, thickness)
            col = (bx - 0.5, bz - thickness, bx + 0.5, bz)
        else:
            cx, cz = bx, bz + inward
            size = (1.0, height, thickness)
            col = (bx - 0.5, bz, bx + 0.5, bz + thickness)
        arch.add_box((cx, mid_y, cz), size, tint)
        # Painted lower wall / dado band in a slightly darker tone for visual depth.
        if not is_ramp:
            band_color = shade(room.wall_color, 0.70)
            band_y = center_y + 0.52
            if axis == "x":
                arch.add_box((cx + (0.012 if side == "W" else -0.012), band_y, cz), (0.016, 0.95, 1.0), band_color)
            else:
                arch.add_box((cx, band_y, cz + (0.012 if side == "S" else -0.012)), (1.0, 0.95, 0.016), band_color)
            # Baseboard.
            trim_col = (0.11, 0.085, 0.065)
            base_y = center_y + 0.065
            if axis == "x":
                arch.add_box((cx + (0.025 if side == "W" else -0.025), base_y, cz), (0.035, 0.13, 1.0), trim_col)
            else:
                arch.add_box((cx, base_y, cz + (0.025 if side == "S" else -0.025)), (1.0, 0.13, 0.035), trim_col)
        self._collider(f"wall_{cell.layer}_{cell.x}_{cell.z}_{side}", *col, layer=cell.layer)

    def _add_window(self, arch: MeshBuilder, glow: MeshBuilder, cell: Cell, room: L.RoomSpec, side: str, base: float) -> None:
        (bx, bz), axis = self._wall_geometry(cell, side)
        # Solid pieces below and above the window opening.
        thickness = 0.18
        inward = thickness / 2.0
        lower_h = 0.95
        upper_start = 2.35
        mid_y = base
        wall_tint = shade(room.wall_color, 0.94)
        if axis == "x":
            cx = bx + inward if side == "W" else bx - inward
            cz = bz
            arch.add_box((cx, base + lower_h / 2, cz), (thickness, lower_h, 1.0), wall_tint)
            arch.add_box((cx, base + (upper_start + L.FLOOR_HEIGHT) / 2, cz), (thickness, L.FLOOR_HEIGHT - upper_start, 1.0), wall_tint)
            col = (bx, cz - 0.5, bx + thickness, cz + 0.5) if side == "W" else (bx - thickness, cz - 0.5, bx, cz + 0.5)
            # Frame: posts at each end, sill and header.
            frame_col = (0.11, 0.09, 0.075)
            for oz in (-0.46, 0.46):
                arch.add_box((cx, base + 1.65, cz + oz), (0.22, 1.42, 0.08), frame_col)
            arch.add_box((cx, base + 2.38, cz), (0.26, 0.07, 1.0), frame_col)
            arch.add_box((cx, base + 0.93, cz), (0.28, 0.07, 1.0), frame_col)
            glass_x = bx - 0.02 if side == "W" else bx + 0.02
            glass = (0.10, 0.15, 0.22) if cell.layer == 0 else (0.07, 0.10, 0.15)
            glow.add_box((glass_x, base + 1.65, cz), (0.03, 1.34, 0.82), glass)
            glow.add_box((glass_x + (0.012 if side == "W" else -0.012), base + 1.9, cz - 0.13), (0.01, 0.72, 0.11), (0.20, 0.27, 0.36))
            arch.add_box((cx, base + 1.65, cz), (0.07, 1.36, 0.045), frame_col)
            arch.add_box((cx, base + 1.65, cz), (0.07, 0.045, 0.86), frame_col)
        else:
            cx = bx
            cz = bz + inward if side == "S" else bz - inward
            arch.add_box((cx, base + lower_h / 2, cz), (1.0, lower_h, thickness), wall_tint)
            arch.add_box((cx, base + (upper_start + L.FLOOR_HEIGHT) / 2, cz), (1.0, L.FLOOR_HEIGHT - upper_start, thickness), wall_tint)
            col = (cx - 0.5, bz, cx + 0.5, bz + thickness) if side == "S" else (cx - 0.5, bz - thickness, cx + 0.5, bz)
            frame_col = (0.11, 0.09, 0.075)
            for ox in (-0.46, 0.46):
                arch.add_box((cx + ox, base + 1.65, cz), (0.08, 1.42, 0.22), frame_col)
            arch.add_box((cx, base + 2.38, cz), (1.0, 0.07, 0.26), frame_col)
            arch.add_box((cx, base + 0.93, cz), (1.0, 0.07, 0.28), frame_col)
            glass_z = bz - 0.02 if side == "S" else bz + 0.02
            glass = (0.10, 0.15, 0.22) if cell.layer == 0 else (0.07, 0.10, 0.15)
            glow.add_box((cx, base + 1.65, glass_z), (0.82, 1.34, 0.03), glass)
            glow.add_box((cx - 0.13, base + 1.9, glass_z + (0.012 if side == "S" else -0.012)), (0.11, 0.72, 0.01), (0.20, 0.27, 0.36))
            arch.add_box((cx, base + 1.65, cz), (0.045, 1.36, 0.07), frame_col)
            arch.add_box((cx, base + 1.65, cz), (0.86, 0.045, 0.07), frame_col)
        self._collider(f"window_{cell.layer}_{cell.x}_{cell.z}_{side}", *col, layer=cell.layer)

    def _build_ramp(self, arch: MeshBuilder, glow: MeshBuilder) -> None:
        x_top, x_bot, depth = L.RAMP_TOP_X, L.RAMP_BOTTOM_X, L.RAMP_DEPTH
        z0, z1 = 4.0, 6.0
        # Sloped floor and ceiling.
        arch.add_face([(x_bot, -depth, z0), (x_bot, -depth, z1), (x_top, 0.0, z1), (x_top, 0.0, z0)], (0.24, 0.245, 0.24), (0, 1, 0))
        arch.add_face([(x_bot, -depth + L.FLOOR_HEIGHT, z0), (x_bot, -depth + L.FLOOR_HEIGHT, z1), (x_top, L.FLOOR_HEIGHT, z1), (x_top, L.FLOOR_HEIGHT, z0)], (0.17, 0.17, 0.17), (0, -1, 0))
        # Dark void under the staircase.
        arch.add_box((26.5, -3.3, 5.0), (5.0, 0.35, 2.0), (0.07, 0.065, 0.06))
        steps = 18
        run = (x_top - x_bot) / steps
        rise = depth / steps
        for i in range(steps):
            x_front = x_top - i * run  # eastern/high edge of this tread
            top = -depth * (x_top - x_front) / (x_top - x_bot)
            cx = x_front - run / 2.0
            col = shade((0.27, 0.265, 0.25), 0.92 + 0.06 * (i % 3) / 2.0)
            arch.add_box((cx, top - 0.085, 5.0), (run + 0.012, 0.17, 1.96), col)
            # Nosing strip at the front edge for readable steps.
            arch.add_box((x_front - 0.015, top - 0.012, 5.0), (0.035, 0.025, 1.96), (0.20, 0.19, 0.17))
        # Handrail (stair-stepped along the south side at z=4.22).
        rail_col = (0.16, 0.13, 0.10)
        posts = [28.8, 27.5, 26.2, 24.9, 24.2]
        for px in posts:
            h = -depth * (x_top - px) / (x_top - x_bot)
            arch.add_box((px, h + 0.48, 4.24), (0.055, 0.96, 0.055), rail_col)
        for i in range(10):
            xa = x_top - i * 0.5
            xm = xa - 0.25
            hm = -depth * (x_top - xm) / (x_top - x_bot)
            arch.add_box((xm, hm + 0.94, 4.24), (0.53, 0.055, 0.07), rail_col)
            arch.add_box((xm, hm + 0.52, 4.24), (0.53, 0.04, 0.04), shade(rail_col, 0.9))

    # ------------------------------------------------------------------
    # Doors
    # ------------------------------------------------------------------
    def _door_plane(self, spec: L.DoorSpec) -> tuple[tuple[float, float], str, float]:
        (ax, az), (bx, bz) = spec.edge
        base_y = L.BASEMENT_Y if spec.layer == 1 else 0.0
        if ax != bx:
            boundary_x = max(ax, bx)
            return (float(boundary_x), az + 0.5), "x", base_y
        boundary_z = max(az, bz)
        return (ax + 0.5, float(boundary_z)), "z", base_y

    def _panel_mesh(self, width: float, height: float, color, kind: str = "wood", seed: int = 0) -> Any:
        b = MeshBuilder()
        thickness = 0.06
        # Door slab, origin at bottom centre of the closed panel.
        b.add_box((0, height / 2 + 0.015, 0), (width, height, thickness), color)
        # Recessed panels on both faces.
        for side in (-1, 1):
            zf = side * (thickness / 2 + 0.009)
            upper_h = height * 0.42
            lower_h = height * 0.3
            b.add_box((0, height * 0.70, zf), (width * 0.64, upper_h, 0.018), shade(color, 0.86 if side > 0 else 0.82))
            b.add_box((0, height * 0.27, zf), (width * 0.64, lower_h, 0.018), shade(color, 0.86 if side > 0 else 0.82))
            b.add_box((width * 0.36, height * 0.48, side * (thickness / 2 + 0.03)), (0.035, 0.035, 0.05), (0.66, 0.53, 0.26))
            b.add_cylinder((width * 0.36, height * 0.48, side * (thickness / 2 + 0.05)), 0.035, 0.025, (0.66, 0.53, 0.26), segments=8, axis="z")
        if kind == "metal":
            # Rivets and a hazard band.
            b.add_box((0, height * 0.86, thickness / 2 + 0.012), (width * 0.9, 0.06, 0.022), (0.55, 0.42, 0.18))
            for ox in (-width * 0.38, width * 0.38):
                for oy in (0.25, height * 0.5, height * 0.78):
                    b.add_cylinder((ox, oy, thickness / 2 + 0.03), 0.018, 0.02, (0.28, 0.30, 0.32), segments=6, axis="z")
        if kind == "metal":
            b.add_box((width * 0.32, height * 0.52, -thickness / 2 - 0.035), (0.16, 0.22, 0.025), (0.06, 0.07, 0.08))
            b.add_box((width * 0.32, height * 0.57, -thickness / 2 - 0.052), (0.045, 0.045, 0.012), (0.82, 0.22, 0.16))
        return b.to_mesh()

    def _build_doors(self, arch: MeshBuilder) -> None:
        frame_col = (0.13, 0.10, 0.075)
        for spec in L.REAL_DOORS:
            (cx, cz), axis, base_y = self._door_plane(spec)
            if spec.kind == "secret":
                self._build_secret_door(arch, spec, (cx, cz), base_y, axis)
                continue
            # Frame: jambs + lintel.
            door_h = 2.16
            if axis == "x":
                for oz in (-0.49, 0.49):
                    arch.add_box((cx, base_y + door_h / 2, cz + oz), (0.15, door_h, 0.045), frame_col)
                arch.add_box((cx, base_y + (door_h + L.FLOOR_HEIGHT) / 2, cz), (0.16, L.FLOOR_HEIGHT - door_h, 1.0), shade(frame_col, 0.92))
            else:
                for ox in (-0.49, 0.49):
                    arch.add_box((cx + ox, base_y + door_h / 2, cz), (0.045, door_h, 0.15), frame_col)
                arch.add_box((cx, base_y + (door_h + L.FLOOR_HEIGHT) / 2, cz), (1.0, L.FLOOR_HEIGHT - door_h, 0.16), shade(frame_col, 0.92))
            # Door style per door.
            if spec.id == "d_core":
                col = (0.22, 0.26, 0.30)
                kind = "metal"
            elif spec.id == "d_vault":
                col = (0.25, 0.29, 0.32)
                kind = "metal"
            elif spec.id in ("d_apt1a", "d_apt101", "d_apt102", "d_manager"):
                col = (0.27, 0.19, 0.13)
                kind = "wood"
            else:
                col = (0.24, 0.29, 0.25)
                kind = "wood"
            width = float(spec.width)
            mesh = self._panel_mesh(width, door_h - 0.04, col, kind)
            if axis == "x":
                # Panel local X must align with world Z. Ursina yaw rotates local +X toward -Z at +90.
                rot_y = 90.0
                half = (0.12, 0.5)
            else:
                rot_y = 0.0
                half = (0.5, 0.12)
            panel_pos = (cx, base_y + 0.015, cz)
            swing = self._door_swing(spec, rot_y, (cx, cz), width)
            entity = self.Entity(model=mesh, position=panel_pos, rotation_y=rot_y, shader=self.lighting.lit_shader,
                                 color=self.color.white, eternal=False, name=f"door_{spec.id}")
            self.entities.append(entity)
            self.lighting.register_entity(entity)
            visual = DoorVisual(self, spec, (cx, cz), base_y, width, [(entity, panel_pos)], rot_y, swing, half)
            self.doors[spec.id] = visual

    def _door_swing(self, spec: L.DoorSpec, rot_y: float, center: tuple[float, float], width: float) -> float:
        """Pick the hinge swing direction that opens toward the larger side of the door."""
        a, b = spec.nodes()
        ca, cb = self.grid.cells.get(a), self.grid.cells.get(b)
        if ca is None or cb is None:
            return float(spec.open_angle)
        target = cb if len(self.grid.cells_in_room(cb.room_id)) >= len(self.grid.cells_in_room(ca.room_id)) else ca
        tx, _ty, tz = self.grid.world_center(target.node)
        rad = math.radians(rot_y)
        hinge_x = center[0] - width / 2.0 * math.cos(rad)
        hinge_z = center[1] + width / 2.0 * math.sin(rad)
        best_sign = 1.0
        best_dist = None
        for sign in (1.0, -1.0):
            angle = math.radians(rot_y + sign * spec.open_angle)
            px = hinge_x + width / 2.0 * math.cos(angle)
            pz = hinge_z - width / 2.0 * math.sin(angle)
            dist = (px - tx) ** 2 + (pz - tz) ** 2
            if best_dist is None or dist < best_dist:
                best_dist = dist
                best_sign = sign
        return best_sign * float(spec.open_angle)

    def _build_secret_door(self, arch: MeshBuilder, spec: L.DoorSpec, center: tuple[float, float], base_y: float, axis: str) -> None:
        # Lintel above the bookcase passage.
        cx, cz = center
        door_h = 2.34
        if axis == "x":
            arch.add_box((cx, base_y + (door_h + L.FLOOR_HEIGHT) / 2, cz), (0.16, L.FLOOR_HEIGHT - door_h, 1.0), (0.17, 0.14, 0.11))
        else:
            arch.add_box((cx, base_y + (door_h + L.FLOOR_HEIGHT) / 2, cz), (1.0, L.FLOOR_HEIGHT - door_h, 0.16), (0.17, 0.14, 0.11))
        # A rotating bookcase panel built as its own mesh.
        b = MeshBuilder()
        wood = (0.17, 0.125, 0.09)
        w, h, d = 1.0, door_h, 0.36
        b.add_box((0, h / 2, 0), (w, h, 0.09), shade(wood, 0.82))
        for ox in (-w / 2 + 0.04, w / 2 - 0.04):
            b.add_box((ox, h / 2, 0), (0.08, h, d), wood)
        for i in range(6):
            sy = 0.16 + i * 0.4
            b.add_box((0, sy, 0), (w, 0.045, d), shade(wood, 0.95))
        palette = [(0.35, 0.15, 0.13), (0.17, 0.24, 0.29), (0.30, 0.28, 0.17), (0.28, 0.20, 0.15), (0.18, 0.28, 0.24)]
        rng = random.Random(77)
        for row in range(5):
            sy = 0.16 + row * 0.4
            cursor = -w / 2 + 0.12
            while cursor < w / 2 - 0.14:
                bw = rng.uniform(0.04, 0.085)
                bh = rng.uniform(0.2, 0.31)
                b.add_box((cursor + bw / 2, sy + 0.025 + bh / 2, 0.0), (bw * 0.9, bh, 0.24), rng.choice(palette))
                cursor += bw + 0.012
        if axis == "x":
            rot_y = 90.0
            half = (0.12, 0.5)
        else:
            rot_y = 0.0
            half = (0.5, 0.12)
        pos = (cx, base_y + 0.01, cz)
        entity = self.Entity(model=b.to_mesh(), position=pos, rotation_y=rot_y, shader=self.lighting.lit_shader,
                             color=self.color.white, eternal=False, name="door_secret")
        self.entities.append(entity)
        self.lighting.register_entity(entity)
        swing = self._door_swing(spec, rot_y, center, 1.0)
        self.doors[spec.id] = DoorVisual(self, spec, center, base_y, 1.0, [(entity, pos)], rot_y, swing, half)

    def _build_front_door(self, arch: MeshBuilder) -> None:
        fx, _, fz = L.FRONT_DOOR_CENTER
        frame_col = (0.10, 0.11, 0.115)
        base_y = 0.0
        # Jambs and lintel around the double entrance.
        half_open = 1.0
        for ox in (-half_open + 0.07, half_open - 0.07):
            arch.add_box((fx + ox, 1.2, fz + 0.0), (0.14, 2.4, 0.24), frame_col)
        arch.add_box((fx, (L.FRONT_DOOR_HEIGHT + L.FLOOR_HEIGHT) / 2, fz), (2.1, L.FLOOR_HEIGHT - L.FRONT_DOOR_HEIGHT, 0.22), frame_col)
        self.collision.add("front_door", fx - 1.0, fz - 0.12, fx + 1.0, fz + 0.12, layer=0)
        panel_w = L.FRONT_DOOR_WIDTH / 2 - 0.02
        panel_h = L.FRONT_DOOR_HEIGHT - 0.03
        for index, sign in enumerate((-1, 1)):
            b = MeshBuilder()
            col = (0.20, 0.25, 0.24)
            b.add_box((0, panel_h / 2, 0), (panel_w, panel_h, 0.07), col)
            for inset_sign in (-1, 1):
                zf = inset_sign * 0.046
                b.add_box((0, panel_h * 0.68, zf), (panel_w * 0.66, panel_h * 0.42, 0.022), shade(col, 0.82))
                b.add_box((0, panel_h * 0.25, zf), (panel_w * 0.66, panel_h * 0.3, 0.022), shade(col, 0.82))
            # Push bar handles.
            handle_x = -sign * (panel_w * 0.34)
            for face in (-1, 1):
                b.add_box((handle_x, 1.02, face * 0.065), (0.045, 0.42, 0.035), (0.58, 0.48, 0.26))
            b.add_box((0, panel_h * 0.8, 0.052), (panel_w * 0.5, 0.085, 0.02), (0.50, 0.40, 0.20))
            px = fx + sign * (panel_w / 2 + 0.005)
            entity = self.Entity(model=b.to_mesh(), position=(px, base_y, fz), shader=self.lighting.lit_shader,
                                 color=self.color.white, eternal=False, name=f"front_door_{index}")
            self.entities.append(entity)
            self.lighting.register_entity(entity)
            self.front_panels.append((entity, (sign, px)))
        # "EXIT" style lamp above the doors (unlit crimson strip).
        strip_b = MeshBuilder()
        strip_b.add_box((fx, 2.56, fz + 0.16), (0.56, 0.12, 0.04), (0.55, 0.10, 0.08))
        strip = self.Entity(model=strip_b.to_mesh(), shader=self.unlit_shader, color=self.color.white, eternal=False, name="exit_lamp")
        self.entities.append(strip)
        self._unlit_entities.append(strip)

    def _build_special_geometry(self, arch: MeshBuilder, decor: MeshBuilder, glow: MeshBuilder) -> None:
        # Fuse panel casing on the east wall of the electrical room.
        panel_x, panel_z = 28.82, 12.8
        decor.add_box((panel_x, 1.38, panel_z), (0.16, 1.28, 0.86), (0.26, 0.28, 0.29))
        decor.add_box((panel_x - 0.085, 1.38, panel_z), (0.025, 1.12, 0.72), (0.19, 0.21, 0.22))
        for i in range(4):
            decor.add_box((panel_x - 0.105, 1.72 - i * 0.2, panel_z - 0.2), (0.035, 0.09, 0.12), (0.13, 0.14, 0.15))
            decor.add_box((panel_x - 0.105, 1.72 - i * 0.2, panel_z + 0.14), (0.035, 0.09, 0.2), (0.10, 0.11, 0.12))
        for i in range(3):
            decor.add_box((panel_x - 0.085, 0.86, panel_z - 0.24 + i * 0.24), (0.05, 0.16, 0.12), (0.36, 0.27, 0.16))
        # Warning stripe.
        decor.add_box((panel_x - 0.1, 2.0, panel_z), (0.015, 0.09, 0.78), (0.56, 0.44, 0.16))
        # Panel indicator lamp (dynamic colour).
        ind_b = MeshBuilder()
        ind_b.add_box((0, 0, 0), (0.025, 0.07, 0.07), (1, 1, 1))
        ind = self.Entity(model=ind_b.to_mesh(), position=(panel_x - 0.125, 1.9, panel_z + 0.28), shader=self.unlit_shader,
                          color=self.color.rgb(0.7, 0.15, 0.12), eternal=False, name="panel_indicator")
        self.entities.append(ind)
        self._unlit_entities.append(ind)
        self.panel_indicator = ind

        # Lever behind the painting in the manager's office.
        lever_b = MeshBuilder()
        lever_base = (18.84, 1.32, 14.0)
        lever_b.add_box((0, 0, 0), (0.05, 0.24, 0.13), (0.36, 0.29, 0.16))
        lever_b.add_cylinder((0, 0.02, -0.05), 0.028, 0.16, (0.70, 0.56, 0.25), segments=8, axis="z")
        lever_b.add_box((0.02, -0.1, -0.09), (0.045, 0.2, 0.045), (0.70, 0.56, 0.25), yaw=22)
        lever = self.Entity(model=lever_b.to_mesh(), position=lever_base, shader=self.lighting.lit_shader, color=self.color.white,
                            eternal=False, name="secret_lever")
        self.entities.append(lever)
        self.lighting.register_entity(lever)
        self.lever_entity = lever

    # ------------------------------------------------------------------
    # Lights and fixtures
    # ------------------------------------------------------------------
    def _build_fixtures(self, arch: MeshBuilder) -> None:
        fixture_mesh = MeshBuilder()
        fixture_mesh.add_box((0, 0, 0), (1, 1, 1), (1, 1, 1))
        fixture_geom = fixture_mesh.to_mesh()
        for spec in L.LIGHT_LIST:
            base_y = (L.BASEMENT_Y if spec.layer == 1 else 0.0)
            y = base_y + L.LIGHT_HEIGHT
            if spec.fixture:
                housing_col = (0.13, 0.13, 0.12) if not spec.emergency else (0.20, 0.10, 0.08)
                arch.add_box((spec.x, y + 0.16, spec.z), (0.68, 0.09, 0.30), housing_col)
                arch.add_box((spec.x, y + 0.26, spec.z), (0.12, 0.12, 0.12), shade(housing_col, 0.8))
                # Glow panel entity, tinted each frame by LightingManager.
                ent = self.Entity(model=fixture_geom, position=(spec.x, y + 0.10, spec.z), scale=(0.52, 0.035, 0.20),
                                  shader=self.unlit_shader, color=self.color.rgb(1, 1, 1), eternal=False, name=f"fixture_{spec.id}")
                self.entities.append(ent)
                self._unlit_entities.append(ent)
                self.lighting.register_fixture(spec.id, ent)
            else:
                # Terminal glow: a small ceiling/wall strip near the screen.
                if spec.id == "l_archive_term":
                    arch.add_box((spec.x - 0.42, y - 0.45, spec.z), (0.06, 0.06, 0.9), (0.08, 0.09, 0.10))
                elif spec.id == "l_core_screen":
                    arch.add_box((spec.x, y + 0.1, spec.z + 0.55), (1.8, 0.07, 0.14), (0.09, 0.10, 0.12))

    # ------------------------------------------------------------------
    # Props, pickups, interactables, hauntables, screens
    # ------------------------------------------------------------------
    def _collider(self, collider_id: str, x0: float, z0: float, x1: float, z1: float, layer: int = 0) -> None:
        self.collision.add(collider_id, x0, z0, x1, z1, layer=layer)

    def _build_props(self, decor: MeshBuilder, glow: MeshBuilder) -> None:
        for index, prop in enumerate(L.PROP_LIST):
            if prop.kind == "sign":
                continue
            room = L.ROOMS[prop.room_id]
            base_y = L.BASEMENT_Y if room.layer == 1 else 0.0
            layer = room.layer
            build_prop(prop.kind, prop.x, base_y, prop.z, prop.rot, prop.params, decor, glow,
                       lambda cid, x0, z0, x1, z1, _layer=layer: self._collider(cid, x0, z0, x1, z1, layer=_layer),
                       f"{index}_{prop.kind}")
        # The electrical panel itself also blocks movement along the wall.
        self.collision.add("prop_fuse_panel", 28.68, 12.34, 29.0, 13.26, layer=0)

    def _build_pickups(self) -> None:
        for pickup in L.PICKUP_LIST:
            room = L.ROOMS[pickup.room_id]
            base_y = L.BASEMENT_Y if room.layer == 1 else 0.0
            b = MeshBuilder()
            self._pickup_geometry(b, pickup)
            entity = self.Entity(model=b.to_mesh(), position=(pickup.x, base_y + pickup.y_offset, pickup.z),
                                 shader=self.unlit_shader, color=self.color.rgb(0.72, 0.72, 0.70), eternal=False, name=f"pickup_{pickup.id}")
            self.entities.append(entity)
            self._unlit_entities.append(entity)
            self.pickup_entities[pickup.id] = entity
            self.pickup_visible[pickup.id] = True

    def _pickup_geometry(self, b: MeshBuilder, pickup: L.PickupSpec) -> None:
        col = pickup.color
        v = pickup.visual
        if v == "flashlight":
            b.add_cylinder((0, 0.045, -0.03), 0.05, 0.22, col, segments=10, axis="z")
            b.add_cylinder((0, 0.045, 0.105), 0.068, 0.075, shade(col, 0.75), segments=10, axis="z")
            b.add_cylinder((0, 0.045, 0.145), 0.055, 0.012, (0.9, 0.88, 0.78), segments=10, axis="z")
            b.add_box((0, 0.095, -0.01), (0.035, 0.022, 0.07), (0.10, 0.10, 0.10))
        elif v == "key":
            b.add_cylinder((0, 0.018, -0.06), 0.045, 0.014, col, segments=10)
            b.add_box((0, 0.018, 0.03), (0.024, 0.018, 0.15), col)
            b.add_box((0.028, 0.018, 0.085), (0.034, 0.018, 0.022), col)
            b.add_box((0.024, 0.018, 0.055), (0.026, 0.018, 0.018), col)
        elif v == "fuse":
            b.add_cylinder((0, 0.045, 0), 0.038, 0.16, col, segments=10, axis="z")
            b.add_cylinder((0, 0.045, 0.07), 0.043, 0.03, (0.62, 0.64, 0.62), segments=10, axis="z")
            b.add_cylinder((0, 0.045, -0.07), 0.043, 0.03, (0.62, 0.64, 0.62), segments=10, axis="z")
            b.add_box((0, 0.048, 0.095), (0.05, 0.03, 0.065), (0.72, 0.67, 0.54))  # paper sleeve
        elif v == "battery":
            b.add_cylinder((0, 0.06, 0), 0.034, 0.12, col, segments=10)
            b.add_cylinder((0, 0.125, 0), 0.018, 0.018, (0.72, 0.58, 0.28), segments=8)
            b.add_cylinder((0, 0.06, 0), 0.035, 0.035, (0.72, 0.62, 0.30), segments=10)
        elif v == "journal":
            b.add_box((0, 0.022, 0), (0.22, 0.046, 0.30), col)
            b.add_box((0, 0.047, 0.01), (0.2, 0.012, 0.25), (0.70, 0.66, 0.55))
            b.add_box((-0.102, 0.025, 0), (0.022, 0.055, 0.30), shade(col, 0.70))
            b.add_box((0.02, 0.05, 0.05), (0.11, 0.008, 0.03), (0.68, 0.61, 0.43))
        elif v == "folder":
            b.add_box((0, 0.02, 0), (0.24, 0.04, 0.31), shade(col, 0.82))
            b.add_box((0.01, 0.044, 0.03), (0.21, 0.01, 0.25), (0.78, 0.76, 0.68))
            b.add_box((-0.03, 0.05, -0.06), (0.12, 0.008, 0.05), (0.62, 0.60, 0.48))
        elif v == "letter":
            b.add_box((0, 0.014, 0), (0.24, 0.028, 0.32), col)
            b.add_box((0.02, 0.017, 0.02), (0.21, 0.03, 0.27), (0.80, 0.77, 0.66), yaw=-6)
            b.add_cylinder((0.0, 0.04, 0.03), 0.032, 0.012, (0.46, 0.12, 0.11), segments=10)
        else:  # paper
            b.add_box((0, 0.012, 0), (0.21, 0.022, 0.29), shade(col, 0.86))
            b.add_box((0.025, 0.026, 0.015), (0.2, 0.012, 0.275), col, yaw=7)
            for i in range(4):
                b.add_box((0.02, 0.034, -0.075 + i * 0.045), (0.13 - i * 0.012, 0.006, 0.012), shade(col, 0.55), yaw=7)

    def _build_interactables(self) -> None:
        for spec in L.REAL_DOORS:
            (cx, cz), axis, base_y = self._door_plane(spec)
            self.interaction.add(Interactable(
                id="door:" + spec.id, kind="door" if spec.kind != "secret" else "secret_panel",
                name=spec.name, position=(cx, base_y + 1.08, cz), radius=2.45,
                target_id=spec.id, meta={"axis": axis},
            ))
        for pickup in L.PICKUP_LIST:
            room = L.ROOMS[pickup.room_id]
            base_y = L.BASEMENT_Y if room.layer == 1 else 0.0
            self.interaction.add(Interactable(
                id=pickup.id, kind="pickup", name=pickup.name,
                position=(pickup.x, base_y + pickup.y_offset, pickup.z), radius=2.25,
                room_id=pickup.room_id, target_id=pickup.id, meta={"pickup_kind": pickup.kind},
            ))
        for special in L.SPECIAL_INTERACTABLES:
            room = L.ROOMS[special["room_id"]]
            base_y = L.BASEMENT_Y if room.layer == 1 else 0.0
            self.interaction.add(Interactable(
                id=special["id"], kind=special["kind"], name=special["name"],
                position=(special["x"], base_y + special["y_offset"], special["z"]), radius=2.65,
                room_id=special["room_id"], target_id=special["id"],
            ))
        for flavor in L.FLAVOR_LIST:
            room = L.ROOMS[flavor.room_id]
            base_y = L.BASEMENT_Y if room.layer == 1 else 0.0
            self.interaction.add(Interactable(
                id=flavor.id, kind="flavor", name=flavor.name,
                position=(flavor.x, base_y + flavor.y_offset, flavor.z), radius=2.15,
                room_id=flavor.room_id, target_id=flavor.id, meta={"text": flavor.text},
            ))

    def _build_haunts(self) -> None:
        for haunt in L.HAUNT_LIST:
            b = MeshBuilder()
            build_haunt_prop(haunt.kind, b)
            mesh = b.to_mesh()
            if mesh is None:
                continue
            room = L.ROOMS[haunt.room_id]
            base_y = L.BASEMENT_Y if room.layer == 1 else 0.0
            x, z, rot = haunt.start
            entity = self.Entity(model=mesh, position=(x, base_y, z), rotation_y=rot, shader=self.lighting.lit_shader,
                                 color=self.color.white, eternal=False, name=f"haunt_{haunt.id}")
            self.entities.append(entity)
            self.lighting.register_entity(entity)
            self.haunt_entities[haunt.id] = entity

    def _build_screens(self) -> None:
        panel_mesh_b = MeshBuilder()
        panel_mesh_b.add_box((0, 0, 0), (1, 1, 1), (1, 1, 1))
        unit = panel_mesh_b.to_mesh()
        # Archive terminal: desk at (10.42, 8.5), rot -90, monitor front is local +z (world -x).
        sw, sh = 0.92 - 0.16, 0.54 - 0.16
        dx, dz = _rotate_local(0.0, -0.075, -90.0)
        arch_screen = self.Entity(model=unit, position=(10.42 + dx, L.BASEMENT_Y + 1.27, 8.5 + dz), rotation_y=-90.0,
                                  scale=(sw, sh, 0.012), shader=self.unlit_shader, color=self.color.rgb(0.035, 0.04, 0.045),
                                  eternal=False, name="archive_screen")
        self.entities.append(arch_screen)
        self._unlit_entities.append(arch_screen)
        self.screens["archive"] = arch_screen
        # Core terminal: desk at (19.5, 12.34), rot 180, big screen.
        sw2, sh2 = 1.18 - 0.16, 0.62 - 0.16
        dx, dz = _rotate_local(0.0, -0.075, 180.0)
        core_screen = self.Entity(model=unit, position=(19.5 + dx, L.BASEMENT_Y + 1.27, 12.34 + dz), rotation_y=180.0,
                                  scale=(sw2, sh2, 0.012), shader=self.unlit_shader, color=self.color.rgb(0.20, 0.34, 0.46),
                                  eternal=False, name="core_screen")
        self.entities.append(core_screen)
        self._unlit_entities.append(core_screen)
        self.screens["core"] = core_screen

    # ------------------------------------------------------------------
    # Runtime state helpers
    # ------------------------------------------------------------------
    def apply_runtime_state(self) -> None:
        # Doors and panels snap to their saved runtime state.
        for visual in self.doors.values():
            visual.sync()
        # Front door panels and collider.
        self._apply_front_door(snap=True)
        # Pickups.
        for pickup in L.PICKUP_LIST:
            picked = pickup.id in self.runtime.picked
            ent = self.pickup_entities.get(pickup.id)
            if ent is not None:
                ent.enabled = not picked
            self.pickup_visible[pickup.id] = not picked
            self.interaction.set_enabled(pickup.id, not picked)
        # Hauntable props.
        for haunt_id, entity in self.haunt_entities.items():
            self._place_haunt(haunt_id)
        # Panel indicator and lever tint depend on state.
        self._update_specials()

    def _place_haunt(self, haunt_id: str) -> None:
        spec = self.haunt_specs.get(haunt_id)
        entity = self.haunt_entities.get(haunt_id)
        if spec is None or entity is None:
            return
        moved = bool(self.runtime.haunt_moved.get(haunt_id, False))
        x, z, rot = spec.alternate if moved else spec.start
        base_y = L.BASEMENT_Y if L.ROOMS[spec.room_id].layer == 1 else 0.0
        entity.x, entity.y, entity.z = x, base_y + 0.01, z
        entity.rotation_y = rot

    def toggle_haunt(self, haunt_id: str) -> bool:
        if haunt_id not in self.haunt_entities:
            return False
        self.runtime.haunt_moved[haunt_id] = not self.runtime.haunt_moved.get(haunt_id, False)
        self._place_haunt(haunt_id)
        return True

    def hauntable_in_room(self, room_id: str) -> str | None:
        for spec in L.HAUNT_LIST:
            if spec.room_id == room_id:
                return spec.id
        return None

    def _apply_front_door(self, snap: bool = False) -> None:
        unlocked = bool(self.runtime.front_unlocked)
        target = 1.0 if unlocked else 0.0
        # Use an attribute for smooth animation state.
        if not hasattr(self, "_front_progress"):
            self._front_progress = target
        self._front_target = target
        if snap:
            self._front_progress = target
            self._move_front_panels(target)

    def _move_front_panels(self, progress: float) -> None:
        fx = L.FRONT_DOOR_CENTER[0]
        slide = 0.80
        for entity, (sign, base_x) in self.front_panels:
            entity.x = base_x + sign * slide * progress

    def _update_specials(self) -> None:
        if self.panel_indicator is not None:
            if self.runtime.power_restored:
                self.panel_indicator.color = self.color.rgb(0.30, 0.85, 0.48)
            else:
                self.panel_indicator.color = self.color.rgb(0.75, 0.16, 0.12)
        if self.lever_entity is not None:
            try:
                self.lever_entity.rotation_z = -28.0 if self.runtime.lever_used else 0.0
            except Exception:
                pass

    def set_pickup_picked(self, pickup_id: str) -> None:
        self.runtime.mark_picked(pickup_id)
        ent = self.pickup_entities.get(pickup_id)
        if ent is not None:
            ent.enabled = False
        self.pickup_visible[pickup_id] = False
        self.interaction.set_enabled(pickup_id, False)

    def door_is_visible_open(self, door_id: str) -> bool:
        visual = self.doors.get(door_id)
        return bool(visual and visual.progress > 0.5)

    def update(self, dt: float, now: float) -> None:
        if not self._built:
            return
        for visual in self.doors.values():
            visual.update(dt)
        # Front entrance panels slide apart once ECHO releases the lock.
        target = 1.0 if self.runtime.front_unlocked else 0.0
        progress = getattr(self, "_front_progress", target)
        if abs(target - progress) > 1e-4:
            step = dt * 1.8
            progress = min(target, progress + step) if target > progress else max(target, progress - step)
            self._front_progress = progress
            self._move_front_panels(progress)
        # Terminal screens.
        arch_screen = self.screens.get("archive")
        if arch_screen is not None:
            if self.runtime.power_restored:
                pulse = 0.88 + 0.12 * math.sin(now * 2.2)
                arch_screen.color = self.color.rgb(0.26 * pulse, 0.48 * pulse, 0.66 * pulse)
            else:
                arch_screen.color = self.color.rgb(0.030, 0.034, 0.040)
        core_screen = self.screens.get("core")
        if core_screen is not None:
            pulse = 0.82 + 0.18 * math.sin(now * 3.1) * math.sin(now * 0.7)
            if self.runtime.extra.get("final_choice") in ("purge", "rewrite"):
                core_screen.color = self.color.rgb(0.10, 0.12, 0.14)
            else:
                core_screen.color = self.color.rgb(0.46 * pulse, 0.22 * pulse, 0.24 * pulse)
        self._update_specials()

    def destroy(self) -> None:
        """Free every entity and mesh owned by this world (called between sessions)."""
        try:
            from ursina import destroy as ursina_destroy
        except Exception:
            ursina_destroy = None
        for entity in list(self.entities):
            if entity is None:
                continue
            try:
                self.lighting.unregister_entity(entity)
            except Exception:
                pass
            if ursina_destroy is not None:
                try:
                    ursina_destroy(entity)
                    continue
                except Exception:
                    pass
            try:
                entity.enabled = False
            except Exception:
                pass
        try:
            self.lighting.clear_fixtures()
        except Exception:
            pass
        self.entities.clear()
        self._unlit_entities.clear()
        self.doors.clear()
        self.pickup_entities.clear()
        self.pickup_visible.clear()
        self.haunt_entities.clear()
        self.screens.clear()
        self.front_panels.clear()
        self.panel_indicator = None
        self.lever_entity = None
        self._built = False
