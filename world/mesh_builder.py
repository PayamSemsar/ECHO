"""Accumulating procedural mesh builder (boxes, quads, cylinders) on pure Python + Ursina Mesh."""
from __future__ import annotations

import math
from typing import Iterable

Color = tuple[float, float, float] | tuple[float, float, float, float]


def clamp_color(color: Iterable[float]) -> tuple[float, float, float, float]:
    vals = list(color)
    if len(vals) == 3:
        vals.append(1.0)
    return tuple(max(0.0, min(1.0, float(v))) for v in vals[:4])  # type: ignore[return-value]


def shade(color: Iterable[float], factor: float) -> tuple[float, float, float, float]:
    r, g, b, a = clamp_color(color)
    return (max(0.0, min(1.0, r * factor)), max(0.0, min(1.0, g * factor)), max(0.0, min(1.0, b * factor)), a)


def rot_y(x: float, y: float, z: float, angle_rad: float) -> tuple[float, float, float]:
    c, s = math.cos(angle_rad), math.sin(angle_rad)
    return (x * c + z * s, y, -x * s + z * c)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(v):
    length = math.sqrt(_dot(v, v))
    if length < 1e-9:
        return (0.0, 1.0, 0.0)
    return (v[0] / length, v[1] / length, v[2] / length)


class MeshBuilder:
    def __init__(self) -> None:
        self.vertices: list[tuple[float, float, float]] = []
        self.normals: list[tuple[float, float, float]] = []
        self.colors: list[tuple[float, float, float, float]] = []
        self.triangles: list[tuple[int, int, int]] = []

    def __len__(self) -> int:
        return len(self.vertices)

    @property
    def box_count(self) -> int:
        return len(self.vertices) // 24

    def add_face(self, points: list[tuple[float, float, float]], color, normal_hint, origin=(0.0, 0.0, 0.0), yaw: float = 0.0) -> None:
        """Add a triangle or quad. `points` are local to origin; yaw is in degrees."""
        ang = math.radians(yaw)
        pts = []
        for px, py, pz in points:
            rx, ry, rz = rot_y(px, py, pz, ang)
            pts.append((rx + origin[0], ry + origin[1], rz + origin[2]))
        hint = _norm(rot_y(normal_hint[0], normal_hint[1], normal_hint[2], ang))
        n = _norm(_cross(_sub(pts[1], pts[0]), _sub(pts[2], pts[0])))
        if _dot(n, hint) < 0.0:
            pts.reverse()
            n = (-n[0], -n[1], -n[2])
        col = clamp_color(color)
        base = len(self.vertices)
        for p in pts:
            self.vertices.append(p)
            self.normals.append(n)
            self.colors.append(col)
        if len(pts) == 3:
            self.triangles.append((base, base + 1, base + 2))
        else:
            self.triangles.append((base, base + 1, base + 2))
            self.triangles.append((base, base + 2, base + 3))

    def add_quad(self, points: list[tuple[float, float, float]], color, normal_hint, origin=(0.0, 0.0, 0.0), yaw: float = 0.0) -> None:
        self.add_face(points[:4], color, normal_hint, origin, yaw)

    def add_box(self, center: tuple[float, float, float], size: tuple[float, float, float], color, yaw: float = 0.0,
                skip: set[str] | None = None) -> None:
        skip = skip or set()
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        c = center
        # Local corner positions around origin then offset by center through add_face origin.
        faces = {
            "+x": ([(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)], (1, 0, 0), 0.86),
            "-x": ([(-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), (-hx, -hy, -hz)], (-1, 0, 0), 0.76),
            "+y": ([(-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz)], (0, 1, 0), 1.0),
            "-y": ([(-hx, -hy, hz), (-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz)], (0, -1, 0), 0.55),
            "+z": ([(hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz), (-hx, -hy, hz)], (0, 0, 1), 0.94),
            "-z": ([(-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz)], (0, 0, -1), 0.70),
        }
        for name, (pts, hint, factor) in faces.items():
            if name in skip:
                continue
            col = shade(color, factor) if isinstance(color, (tuple, list)) else color
            self.add_face(pts, col, hint, origin=c, yaw=yaw)

    def add_cylinder(self, center: tuple[float, float, float], radius: float, height: float, color, segments: int = 10,
                     axis: str = "y", yaw: float = 0.0, caps: bool = True, cap_color=None) -> None:
        segments = max(3, int(segments))
        hh = height * 0.5
        rings = []
        for i in range(segments):
            a = 2 * math.pi * i / segments
            ca, sa = math.cos(a), math.sin(a)
            if axis == "y":
                p0 = (radius * ca, -hh, radius * sa)
                p1 = (radius * ca, hh, radius * sa)
                out = (ca, 0.0, sa)
            elif axis == "z":
                p0 = (radius * ca, radius * sa, -hh)
                p1 = (radius * ca, radius * sa, hh)
                out = (ca, sa, 0.0)
            else:  # x
                p0 = (-hh, radius * sa, radius * ca)
                p1 = (hh, radius * sa, radius * ca)
                out = (0.0, sa, ca)
            rings.append((p0, p1, out))
        for i in range(segments):
            p0, p1, out0 = rings[i]
            q0, q1, out1 = rings[(i + 1) % segments]
            hint = _norm((out0[0] + out1[0], out0[1] + out1[1], out0[2] + out1[2]))
            self.add_face([p0, p1, q1, q0], shade(color, 0.88), hint, origin=center, yaw=yaw)
        if caps:
            cap_col = cap_color if cap_color is not None else shade(color, 1.03)
            for sign in (-1, 1):
                if axis == "y":
                    hint = (0.0, sign, 0.0)
                    ring = [(radius * math.cos(2 * math.pi * i / segments), sign * hh, radius * math.sin(2 * math.pi * i / segments)) for i in range(segments)]
                elif axis == "z":
                    hint = (0.0, 0.0, sign)
                    ring = [(radius * math.cos(2 * math.pi * i / segments), radius * math.sin(2 * math.pi * i / segments), sign * hh) for i in range(segments)]
                else:
                    hint = (sign, 0.0, 0.0)
                    ring = [(sign * hh, radius * math.sin(2 * math.pi * i / segments), radius * math.cos(2 * math.pi * i / segments)) for i in range(segments)]
                for i in range(1, segments - 1):
                    self.add_face([ring[0], ring[i], ring[i + 1]], cap_col, hint, origin=center, yaw=yaw)

    def add_flat_quad(self, x0: float, z0: float, x1: float, z1: float, y: float, color, upward: bool = True) -> None:
        hint = (0, 1, 0) if upward else (0, -1, 0)
        self.add_face([(x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)], color, hint)

    def to_mesh(self, static: bool = True):
        """Create an Ursina Mesh. Imports Ursina lazily so geometry can be inspected headlessly."""
        from ursina import Mesh
        if not self.vertices:
            return None
        return Mesh(
            vertices=self.vertices,
            triangles=self.triangles,
            colors=self.colors,
            normals=self.normals,
            static=static,
            mode="triangle",
        )
