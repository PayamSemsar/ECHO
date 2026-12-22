"""Procedural furniture and prop geometry. Adds triangles to MeshBuilders; no external assets."""
from __future__ import annotations

import math
import random
from typing import Callable

from world.mesh_builder import MeshBuilder, shade

ColliderFn = Callable[[str, float, float, float, float], None]


def _seed_for(text: str, extra: int | None = None) -> int:
    if extra is not None:
        return int(extra)
    return sum((i + 3) * ord(ch) for i, ch in enumerate(text)) % 100003


def build_prop(kind: str, x: float, base_y: float, z: float, rot: float, params: dict | None,
               decor: MeshBuilder, glow: MeshBuilder, add_collider: ColliderFn, uid: str) -> None:
    p = dict(params or {})
    rng = random.Random(_seed_for(kind + uid, p.get("seed")))
    rad = math.radians(rot)
    c, s = math.cos(rad), math.sin(rad)

    def world(ox: float, oz: float) -> tuple[float, float]:
        return (x + ox * c + oz * s, z - ox * s + oz * c)

    def add(ox: float, oy: float, oz: float, sx: float, sy: float, sz: float, color, builder: MeshBuilder = decor,
            ry: float = 0.0) -> None:
        wx, wz = world(ox, oz)
        builder.add_box((wx, base_y + oy, wz), (sx, sy, sz), color, yaw=rot + ry)

    def col(ox: float, oz: float, hx: float, hz: float, tag: str = "") -> None:
        wx, wz = world(ox, oz)
        ex = abs(hx * c) + abs(hz * s)
        ez = abs(hx * s) + abs(hz * c)
        add_collider(f"prop_{uid}{tag}", wx - ex, wz - ez, wx + ex, wz + ez)

    def cyl(ox: float, oy: float, oz: float, radius: float, height: float, color, axis: str = "y", segments: int = 10,
            builder: MeshBuilder = decor, ry: float = 0.0, cap_color=None) -> None:
        wx, wz = world(ox, oz)
        builder.add_cylinder((wx, base_y + oy, wz), radius, height, color, segments=segments, axis=axis, yaw=rot + ry,
                             cap_color=cap_color)

    no_collide = kind in ("rug", "sign", "mirror", "painting", "mailboxes", "debris", "floor_lamp")

    # ------------------------------------------------------------------
    if kind == "rug":
        w, d = float(p.get("w", 2.4)), float(p.get("d", 1.8))
        color = p.get("color", (0.25, 0.18, 0.16))
        add(0, 0.010, 0, w, 0.018, d, color)
        add(0, 0.021, 0, w - 0.22, 0.006, d - 0.22, shade(color, 1.25))
        add(0, 0.026, 0, w - 0.5, 0.005, d - 0.5, shade(color, 0.82))

    elif kind == "bed":
        blanket = p.get("blanket", (0.32, 0.28, 0.24))
        add(0, 0.15, 0, 1.55, 0.26, 2.06, (0.17, 0.12, 0.09))
        add(0, 0.39, 0, 1.44, 0.22, 1.96, (0.58, 0.55, 0.48))
        add(0, 0.53, -0.31, 1.46, 0.07, 1.27, blanket)
        add(0, 0.565, 0.47, 1.47, 0.035, 0.16, shade(blanket, 1.3))
        add(-0.34, 0.55, 0.72, 0.54, 0.13, 0.34, (0.66, 0.63, 0.56))
        add(0.34, 0.55, 0.72, 0.54, 0.13, 0.34, (0.66, 0.63, 0.56))
        add(0, 0.58, 1.035, 1.62, 1.06, 0.08, (0.16, 0.12, 0.09))
        add(0, 0.99, 1.04, 1.68, 0.09, 0.12, (0.21, 0.15, 0.11))
        col(0, 0, 0.8, 1.05)

    elif kind == "nightstand":
        add(0, 0.28, 0, 0.5, 0.5, 0.42, (0.21, 0.15, 0.11))
        add(0, 0.55, 0, 0.58, 0.045, 0.5, (0.28, 0.21, 0.15))
        add(0, 0.38, 0.225, 0.43, 0.17, 0.025, (0.25, 0.18, 0.13))
        cyl(0, 0.38, 0.245, 0.026, 0.04, (0.66, 0.52, 0.25), axis="z", segments=8)
        add(-0.2, 0.02, -0.16, 0.06, 0.04, 0.06, (0.12, 0.09, 0.07))
        add(0.2, 0.02, -0.16, 0.06, 0.04, 0.06, (0.12, 0.09, 0.07))
        col(0, 0, 0.29, 0.25)

    elif kind == "sofa":
        w = float(p.get("w", 2.1))
        base = p.get("color", (0.28, 0.31, 0.27))
        dark = shade(base, 0.82)
        add(0, 0.22, 0, w - 0.36, 0.34, 0.9, dark)
        n = 3 if w >= 1.9 else 2
        cw = (w - 0.36) / n
        for i in range(n):
            ox = -w / 2 + 0.18 + cw * (i + 0.5)
            add(ox, 0.45, 0.08, cw - 0.04, 0.16, 0.62, base)
        # Slightly narrower than the arms so the side faces do not z-fight.
        add(0, 0.66, -0.37, w - 0.04, 0.64, 0.2, dark)
        add(-w / 2 + 0.09, 0.43, 0.0, 0.18, 0.58, 0.9, shade(base, 0.92))
        add(w / 2 - 0.09, 0.43, 0.0, 0.18, 0.58, 0.9, shade(base, 0.92))
        for ox in (-w / 2 + 0.12, w / 2 - 0.12):
            add(ox, 0.04, 0.32, 0.07, 0.08, 0.07, (0.09, 0.07, 0.06))
            add(ox, 0.04, -0.32, 0.07, 0.08, 0.07, (0.09, 0.07, 0.06))
        col(0, 0, w / 2, 0.48)

    elif kind == "armchair":
        base = p.get("color", (0.30, 0.25, 0.21))
        dark = shade(base, 0.82)
        add(0, 0.22, 0, 0.92, 0.34, 0.86, dark)
        add(0, 0.45, 0.07, 0.68, 0.16, 0.6, base)
        add(0, 0.64, -0.34, 0.92, 0.6, 0.2, dark)
        add(-0.39, 0.42, 0, 0.15, 0.56, 0.84, shade(base, 0.92))
        add(0.39, 0.42, 0, 0.15, 0.56, 0.84, shade(base, 0.92))
        for ox, oz in ((-0.36, 0.33), (0.36, 0.33), (-0.36, -0.33), (0.36, -0.33)):
            add(ox, 0.035, oz, 0.06, 0.07, 0.06, (0.08, 0.06, 0.05))
        col(0, 0, 0.5, 0.46)

    elif kind == "coffee_table":
        w, d = float(p.get("w", 1.1)), float(p.get("d", 0.6))
        wood = (0.22, 0.16, 0.12)
        add(0, 0.43, 0, w, 0.06, d, wood)
        add(0, 0.5, 0, w * 0.8, 0.012, d * 0.72, (0.26, 0.20, 0.15))
        add(0, 0.18, 0, w * 0.86, 0.04, d * 0.8, shade(wood, 0.82))
        for ox in (-w / 2 + 0.07, w / 2 - 0.07):
            for oz in (-d / 2 + 0.07, d / 2 - 0.07):
                add(ox, 0.225, oz, 0.06, 0.42, 0.06, shade(wood, 0.9))
        col(0, 0, w / 2, d / 2)

    elif kind == "table":
        w, d = float(p.get("w", 1.4)), float(p.get("d", 0.8))
        wood = p.get("color", (0.23, 0.17, 0.12))
        add(0, 0.78, 0, w, 0.065, d, wood)
        add(0, 0.735, 0, w - 0.16, 0.05, d - 0.14, shade(wood, 0.82))
        for ox in (-w / 2 + 0.08, w / 2 - 0.08):
            for oz in (-d / 2 + 0.08, d / 2 - 0.08):
                add(ox, 0.375, oz, 0.075, 0.75, 0.075, shade(wood, 0.88))
        col(0, 0, w / 2, d / 2)

    elif kind == "desk":
        w, d = float(p.get("w", 1.6)), float(p.get("d", 0.72))
        wood = p.get("color", (0.24, 0.17, 0.12))
        add(0, 0.775, 0, w, 0.07, d, wood)
        add(0, 0.72, 0, w - 0.12, 0.045, d - 0.1, shade(wood, 0.82))
        add(-w / 2 + 0.06, 0.37, 0, 0.09, 0.74, d - 0.08, shade(wood, 0.86))
        # Drawer pedestal on the right.
        px = w / 2 - 0.25
        add(px, 0.37, 0, 0.42, 0.72, d - 0.08, shade(wood, 0.9))
        for i in range(3):
            oy = 0.56 - i * 0.21
            add(px, oy, (d - 0.08) / 2 + 0.012, 0.36, 0.17, 0.025, shade(wood, 1.12))
            cyl(px, oy, (d - 0.08) / 2 + 0.035, 0.024, 0.035, (0.62, 0.50, 0.25), axis="z", segments=8)
        add(0, 0.56, -d / 2 + 0.055, w - 0.3, 0.36, 0.04, shade(wood, 0.8))
        col(0, 0, w / 2, d / 2)

    elif kind == "chair":
        wood = p.get("color", (0.20, 0.14, 0.10))
        add(0, 0.46, 0, 0.44, 0.055, 0.44, wood)
        add(0, 0.52, 0.02, 0.38, 0.035, 0.36, shade(wood, 1.15))
        add(0, 0.77, -0.20, 0.44, 0.5, 0.055, wood)
        add(0, 0.86, -0.17, 0.32, 0.22, 0.035, shade(wood, 0.85))
        for ox in (-0.19, 0.19):
            for oz in (-0.19, 0.19):
                add(ox, 0.23, oz, 0.045, 0.46, 0.045, shade(wood, 0.9))
        col(0, 0, 0.24, 0.24)

    elif kind == "wardrobe":
        w = float(p.get("w", 1.1))
        wood = p.get("color", (0.20, 0.145, 0.105))
        add(0, 1.0, 0, w, 1.9, 0.54, shade(wood, 0.86))
        add(0, 1.99, 0, w + 0.1, 0.09, 0.62, wood)
        add(0, 0.06, 0, w - 0.08, 0.12, 0.5, shade(wood, 0.65))
        door_w = w / 2 - 0.055
        for sign in (-1, 1):
            ox = sign * (door_w / 2 + 0.02)
            add(ox, 1.03, 0.278, door_w, 1.72, 0.03, shade(wood, 1.12))
            add(ox, 1.03, 0.297, door_w - 0.1, 1.5, 0.015, shade(wood, 1.04))
            cyl(sign * 0.055, 1.03, 0.32, 0.026, 0.04, (0.64, 0.51, 0.24), axis="z", segments=8)
        col(0, 0, w / 2, 0.3)

    elif kind == "cabinet":
        w = float(p.get("w", 1.2))
        wood = p.get("color", (0.25, 0.19, 0.14))
        add(0, 0.69, 0, w, 1.24, 0.46, shade(wood, 0.9))
        add(0, 1.335, 0, w + 0.06, 0.055, 0.52, wood)
        n = max(1, int(round(w / 0.65)))
        dw = (w - 0.08) / n
        for i in range(n):
            ox = -w / 2 + 0.04 + dw * (i + 0.5)
            for j in range(3):
                oy = 1.04 - j * 0.36
                add(ox, oy, 0.236, dw - 0.05, 0.3, 0.025, shade(wood, 1.08))
                cyl(ox, oy, 0.258, 0.022, 0.035, (0.6, 0.49, 0.25), axis="z", segments=8)
        add(0, 0.035, 0, w - 0.08, 0.07, 0.4, shade(wood, 0.65))
        col(0, 0, w / 2, 0.27)

    elif kind == "dresser":
        # Same silhouette as a cabinet but with slight colour change.
        p2 = dict(p)
        p2.setdefault("color", (0.24, 0.19, 0.15))
        build_prop("cabinet", x, base_y, z, rot, p2, decor, glow, add_collider, uid)

    elif kind == "fridge":
        add(0, 0.92, 0, 0.66, 1.78, 0.68, (0.52, 0.55, 0.53))
        add(0, 1.0, 0.35, 0.6, 0.025, 0.02, (0.16, 0.17, 0.17))
        add(0.25, 1.22, 0.355, 0.035, 0.4, 0.035, (0.32, 0.34, 0.33))
        add(0.25, 0.68, 0.355, 0.035, 0.33, 0.035, (0.32, 0.34, 0.33))
        add(0, 0.05, 0, 0.5, 0.1, 0.5, (0.12, 0.13, 0.13))
        col(0, 0, 0.36, 0.36)

    elif kind == "kitchen_set":
        w = float(p.get("w", 2.2))
        cab = (0.33, 0.38, 0.34)
        top = (0.44, 0.43, 0.39)
        add(0, 0.45, 0, w, 0.86, 0.6, shade(cab, 0.86))
        add(0, 0.91, 0, w + 0.04, 0.065, 0.65, top)
        add(-w * 0.12, 0.945, 0, 0.58, 0.02, 0.4, (0.20, 0.23, 0.25))
        cyl(-w * 0.12, 1.02, -0.26, 0.022, 0.18, (0.55, 0.57, 0.56), segments=8)
        add(-w * 0.12, 1.1, -0.21, 0.035, 0.035, 0.12, (0.55, 0.57, 0.56))
        n = 4
        dw = (w - 0.08) / n
        for i in range(n):
            ox = -w / 2 + 0.04 + dw * (i + 0.5)
            add(ox, 0.45, 0.305, dw - 0.045, 0.78, 0.025, shade(cab, 1.08))
            cyl(ox, 0.74, 0.325, 0.02, 0.03, (0.6, 0.55, 0.4), axis="z", segments=8)
        # Upper cabinets on both sides of the window/sink.
        for sign in (-1, 1):
            add(sign * w * 0.33, 1.92, -0.02, w * 0.3, 0.62, 0.36, shade(cab, 0.95))
            add(sign * w * 0.33, 1.92, 0.165, w * 0.28, 0.55, 0.02, shade(cab, 1.08))
        col(0, 0, w / 2, 0.34)

    elif kind == "bookshelf":
        w = float(p.get("w", 1.35))
        tall = bool(p.get("tall", False))
        h = 2.45 if tall else 2.02
        wood = (0.19, 0.14, 0.10)
        zh = 0.30 if tall else 0.34
        add(-w / 2 + 0.035, h / 2, 0, 0.07, h, zh, wood)
        add(w / 2 - 0.035, h / 2, 0, 0.07, h, zh, wood)
        add(0, h - 0.035, 0, w, 0.07, zh, wood)
        add(0, 0.06, 0, w, 0.12, zh, shade(wood, 0.82))
        add(0, h / 2, -zh / 2 + 0.025, w - 0.06, h - 0.08, 0.045, shade(wood, 0.68))
        shelves = 5 if tall else 4
        spacing = (h - 0.2) / shelves
        palette = [(0.35, 0.15, 0.13), (0.17, 0.24, 0.29), (0.30, 0.28, 0.17), (0.28, 0.20, 0.15),
                   (0.18, 0.28, 0.24), (0.36, 0.31, 0.25), (0.16, 0.17, 0.21), (0.40, 0.28, 0.16)]
        for row in range(shelves):
            sy = 0.13 + row * spacing + spacing - 0.08
            add(0, sy, 0, w - 0.06, 0.045, zh - 0.04, shade(wood, 0.92))
            cursor = -w / 2 + 0.11
            limit = w / 2 - 0.10
            book_h_max = min(0.36, spacing - 0.14)
            while cursor < limit - 0.04:
                bw = rng.uniform(0.035, 0.085)
                if cursor + bw > limit:
                    break
                if rng.random() < 0.14:
                    cursor += bw * 0.9
                    continue
                bh = rng.uniform(book_h_max * 0.62, book_h_max)
                bd = rng.uniform(0.17, 0.23)
                color = rng.choice(palette)
                add(cursor + bw / 2, sy + 0.0225 + bh / 2, 0.03, bw * 0.92, bh, bd, color)
                if rng.random() < 0.22:
                    add(cursor + bw / 2, sy + 0.0225 + bh * 0.72, 0.03 + bd / 2 + 0.003, bw * 0.68, 0.025, 0.006,
                        shade(color, 1.5))
                cursor += bw + 0.006
        col(0, 0, w / 2, zh / 2 + 0.02)

    elif kind == "mirror":
        frame = (0.20, 0.16, 0.12)
        add(0, 1.42, 0.035, 0.96, 1.3, 0.05, frame)
        add(-0.44, 1.42, 0.07, 0.07, 1.34, 0.06, shade(frame, 1.25))
        add(0.44, 1.42, 0.07, 0.07, 1.34, 0.06, shade(frame, 1.25))
        add(0, 2.06, 0.07, 0.95, 0.07, 0.06, shade(frame, 1.25))
        add(0, 0.78, 0.07, 0.95, 0.07, 0.06, shade(frame, 1.25))
        add(0, 1.42, 0.066, 0.81, 1.18, 0.022, (0.25, 0.33, 0.37))
        add(0, 1.42, 0.08, 0.03, 1.18, 0.005, (0.34, 0.43, 0.47))

    elif kind == "floor_lamp":
        shade_col = p.get("shade", (0.72, 0.58, 0.36))
        cyl(0, 0.025, 0, 0.19, 0.05, (0.12, 0.11, 0.10), segments=12)
        cyl(0, 0.8, 0, 0.027, 1.52, (0.24, 0.20, 0.15), segments=8)
        cyl(0, 1.68, 0, 0.25, 0.34, shade_col, segments=12, cap_color=shade(shade_col, 0.6))
        wx, wz = world(0.0, 0.0)
        # Glow disc just under the shade so it is visible from below.
        glow.add_box((wx, base_y + 1.49, wz), (0.2, 0.02, 0.2), shade(shade_col, 1.35))

    elif kind == "painting":
        seed = rng.randint(0, 2)
        canvas_cols = [(0.20, 0.19, 0.17), (0.19, 0.16, 0.16), (0.17, 0.19, 0.20)]
        add(0, 1.56, 0.035, 0.98, 1.24, 0.05, (0.17, 0.13, 0.09))
        add(0, 1.56, 0.068, 0.82, 1.08, 0.025, canvas_cols[seed])
        if seed == 0:
            # Abstract portrait: pale oval with dark shoulders.
            add(0, 1.28, 0.085, 0.48, 0.28, 0.02, (0.10, 0.09, 0.09))
            cyl(0, 1.58, 0.09, 0.16, 0.03, (0.45, 0.42, 0.37), axis="z", segments=12)
            add(0, 1.70, 0.087, 0.25, 0.05, 0.025, (0.12, 0.11, 0.10))
        elif seed == 1:
            for i in range(4):
                add(-0.25 + i * 0.17, 1.35 + (i % 2) * 0.3, 0.085, 0.12, 0.36, 0.02, (0.26 - i * 0.03, 0.19, 0.14))
        else:
            add(-0.1, 1.52, 0.085, 0.42, 0.5, 0.02, (0.24, 0.28, 0.30))
            add(0.16, 1.66, 0.09, 0.24, 0.24, 0.02, (0.32, 0.26, 0.19))

    elif kind == "plant_dead":
        cyl(0, 0.18, 0, 0.21, 0.36, (0.24, 0.18, 0.14), segments=10, cap_color=(0.15, 0.11, 0.08))
        add(0, 0.36, 0, 0.34, 0.04, 0.34, (0.17, 0.13, 0.10))
        for i in range(4):
            ang = i * 1.7
            ox, oz = math.cos(ang) * 0.07, math.sin(ang) * 0.07
            add(ox, 0.78 + i * 0.07, oz, 0.035, 0.86, 0.035, (0.24, 0.17, 0.11), ry=rng.uniform(-14, 14))
            add(ox * 2.2, 0.95 + i * 0.13, oz * 2.2, 0.22, 0.012, 0.11, (0.29, 0.22, 0.12), ry=rng.uniform(-40, 40))
        col(0, 0, 0.22, 0.22)

    elif kind == "boxes":
        count = int(p.get("count", 2))
        max_hx = 0.0
        used = set()
        positions = [(0.0, 0.0), (0.36, 0.1), (0.08, -0.34), (-0.34, 0.12)]
        for i in range(min(count, 4)):
            bw = rng.uniform(0.46, 0.62)
            bh = rng.uniform(0.38, 0.52)
            bd = rng.uniform(0.42, 0.58)
            base = (0.0, 0.0) if i == 0 else positions[i]
            oy = bh / 2 if i != 2 else positions[1][1] * 0 + bh + 0.4
            ox = base[0] + (positions[i][0] if i > 1 else 0.0)
            oz = base[1] + (positions[i][1] if i > 1 else 0.0)
            if i == 2:
                ox, oz = 0.12, -0.06
            card = (0.34 + rng.uniform(-0.03, 0.04), 0.27 + rng.uniform(-0.02, 0.03), 0.18 + rng.uniform(-0.02, 0.02))
            ry = rng.uniform(-12, 12)
            add(ox, oy, oz, bw, bh, bd, card, ry=ry)
            add(ox, oy + bh / 2 + 0.004, oz, 0.07, 0.01, bd * 0.96, shade(card, 0.74), ry=ry)
            add(ox, oy + 0.05, oz + 0.0, bw + 0.004, 0.05, 0.02, shade(card, 0.85), ry=ry)
            max_hx = max(max_hx, abs(ox) + 0.31)
        col(0, 0, max(0.38, max_hx), 0.42)

    elif kind == "single_box":
        bw, bh, bd = 0.52, 0.42, 0.48
        card = (0.36, 0.29, 0.20)
        add(0, bh / 2, 0, bw, bh, bd, card)
        add(0, bh + 0.004, 0, 0.07, 0.01, bd * 0.96, shade(card, 0.74))
        add(0, 0.05, 0.0, bw + 0.004, 0.05, 0.02, shade(card, 0.85))

    elif kind == "washing_machine":
        add(0, 0.44, 0, 0.66, 0.88, 0.64, (0.52, 0.54, 0.53))
        add(0, 0.9, 0, 0.69, 0.045, 0.67, (0.60, 0.62, 0.60))
        add(0, 0.80, 0.332, 0.6, 0.14, 0.025, (0.36, 0.38, 0.38))
        cyl(0, 0.44, 0.35, 0.215, 0.06, (0.62, 0.64, 0.63), axis="z", segments=16)
        cyl(0, 0.44, 0.386, 0.155, 0.025, (0.07, 0.10, 0.12), axis="z", segments=16)
        cyl(-0.2, 0.8, 0.35, 0.035, 0.04, (0.24, 0.24, 0.23), axis="z", segments=8)
        cyl(0.02, 0.8, 0.35, 0.035, 0.04, (0.24, 0.24, 0.23), axis="z", segments=8)
        col(0, 0, 0.35, 0.34)

    elif kind == "shelf_metal":
        metal = (0.34, 0.37, 0.36)
        w, d, h = 1.05, 0.42, 1.95
        for ox in (-w / 2 + 0.03, w / 2 - 0.03):
            for oz in (-d / 2 + 0.03, d / 2 - 0.03):
                add(ox, h / 2, oz, 0.045, h, 0.045, metal)
        shelf_ys = (0.12, 0.55, 1.0, 1.45, 1.88)
        for sy in shelf_ys:
            add(0, sy, 0, w, 0.04, d, shade(metal, 0.92))
        for sy in shelf_ys[1:-1]:
            if rng.random() < 0.85:
                bx = rng.uniform(-0.28, 0.28)
                bw = rng.uniform(0.28, 0.42)
                bh = rng.uniform(0.2, 0.32)
                bd = rng.uniform(0.26, 0.34)
                add(bx, sy + 0.02 + bh / 2, rng.uniform(-0.02, 0.03), bw, bh, bd, (0.33 + rng.uniform(-0.04, 0.05), 0.26, 0.17))
        col(0, 0, w / 2, d / 2 + 0.02)

    elif kind == "laundry_cart":
        add(0, 0.42, 0, 0.9, 0.52, 0.6, (0.46, 0.46, 0.42))
        add(0, 0.70, 0, 0.94, 0.035, 0.64, (0.52, 0.52, 0.48))
        add(0, 0.74, 0.0, 0.6, 0.09, 0.42, (0.40, 0.39, 0.35))
        for ox in (-0.41, 0.41):
            for oz in (-0.25, 0.25):
                add(ox, 0.24, oz, 0.04, 0.44, 0.04, (0.22, 0.24, 0.24))
                cyl(ox, 0.05, oz, 0.05, 0.045, (0.08, 0.08, 0.08), axis="x", segments=8)
        col(0, 0, 0.48, 0.34)

    elif kind == "boiler":
        rust = (0.29, 0.21, 0.16)
        cyl(0, 1.15, 0, 0.74, 2.2, rust, segments=14, cap_color=shade(rust, 1.1))
        cyl(0, 0.1, 0, 0.82, 0.2, shade(rust, 0.75), segments=14)
        cyl(0, 2.23, 0, 0.79, 0.1, shade(rust, 0.8), segments=14)
        cyl(0, 2.72, 0, 0.78, 0.12, shade(rust, 0.7), segments=14)
        add(-0.4, 0.78, 0.63, 0.5, 0.02, 0.12, shade(rust, 0.7))
        add(-0.15, 0.55, 0.64, 0.035, 0.5, 0.035, (0.45, 0.26, 0.18))
        add(0.15, 0.55, 0.64, 0.035, 0.5, 0.035, (0.45, 0.26, 0.18))
        add(0, 0.55, 0.69, 0.46, 0.6, 0.035, (0.23, 0.18, 0.15))
        cyl(-0.34, 2.05, 0.2, 0.085, 1.3, (0.31, 0.25, 0.21), segments=8)
        cyl(0.32, 2.05, -0.15, 0.07, 1.3, (0.31, 0.25, 0.21), segments=8)
        cyl(0, 1.55, 0.752, 0.12, 0.035, (0.62, 0.50, 0.25), axis="z", segments=12)
        add(0, 2.55, 0.2, 0.9, 0.06, 0.06, (0.24, 0.20, 0.17))
        col(0, 0, 0.82, 0.82)

    elif kind == "tank":
        cyl(0, 0.72, 0, 0.42, 1.44, (0.27, 0.31, 0.30), segments=12)
        cyl(0, 1.46, 0, 0.44, 0.08, (0.21, 0.25, 0.25), segments=12)
        cyl(0, 1.72, 0, 0.06, 0.5, (0.32, 0.26, 0.21), segments=8)
        add(0, 0.9, 0.43, 0.28, 0.05, 0.025, (0.44, 0.26, 0.18))
        col(0, 0, 0.46, 0.46)

    elif kind == "barrel":
        cyl(0, 0.45, 0, 0.3, 0.9, (0.24, 0.30, 0.32), segments=12)
        for oy in (0.2, 0.7):
            cyl(0, oy, 0, 0.32, 0.045, (0.17, 0.20, 0.21), segments=12)
        col(0, 0, 0.32, 0.32)

    elif kind == "terminal_desk":
        w = float(p.get("w", 1.6))
        big = bool(p.get("big", False))
        build_prop("desk", x, base_y, z, rot, {"w": w, "d": 0.72, "color": (0.17, 0.18, 0.20)}, decor, glow, add_collider, uid + "_desk")
        # Monitor casing and stand. Front is local +z.
        add(0, 0.86, -0.1, 0.22, 0.07, 0.18, (0.12, 0.13, 0.14))
        add(0, 0.95, -0.1, 0.12, 0.16, 0.1, (0.15, 0.16, 0.18))
        sw, sh = (1.18, 0.62) if big else (0.92, 0.54)
        add(0, 1.27, -0.14, sw, sh, 0.09, (0.10, 0.11, 0.13))
        add(0, 1.27, -0.09, sw - 0.14, sh - 0.13, 0.02, (0.055, 0.07, 0.085))
        add(0, 0.822, 0.18, 0.52, 0.025, 0.17, (0.15, 0.16, 0.17))
        add(w / 2 + 0.05, 0.84, -0.05, 0.1, 0.12, 0.28, (0.12, 0.13, 0.14))

    elif kind == "server_rack":
        body = (0.10, 0.115, 0.14)
        add(0, 1.03, 0, 0.92, 2.06, 0.68, body)
        add(0, 0.06, 0, 0.98, 0.12, 0.74, (0.07, 0.08, 0.10))
        add(0, 2.09, 0, 0.98, 0.07, 0.74, (0.14, 0.16, 0.19))
        for row in range(7):
            oy = 0.42 + row * 0.235
            add(0, oy, 0.345, 0.82, 0.185, 0.025, (0.055, 0.065, 0.08))
            for j in range(3):
                led_color = rng.choice([(0.85, 0.24, 0.15), (0.85, 0.58, 0.22), (0.25, 0.62, 0.72), (0.25, 0.70, 0.40)])
                add(-0.32 + j * 0.075, oy + 0.045, 0.362, 0.024, 0.022, 0.012, led_color, builder=glow)
            add(0.16, oy - 0.02, 0.36, 0.36, 0.035, 0.012, (0.03, 0.04, 0.05))
        col(0, 0, 0.5, 0.38)

    elif kind == "core_pillar":
        add(0, 0.09, 0, 0.94, 0.18, 0.94, (0.08, 0.09, 0.11))
        add(0, 1.32, 0, 1.18, 2.36, 0.78, (0.10, 0.115, 0.14))
        add(0, 2.54, 0, 1.3, 0.1, 0.9, (0.16, 0.18, 0.22))
        add(-0.48, 1.38, 0.395, 0.07, 1.86, 0.02, (0.82, 0.20, 0.15), builder=glow)
        add(0.48, 1.38, 0.395, 0.07, 1.86, 0.02, (0.82, 0.20, 0.15), builder=glow)
        for i in range(4):
            add(0, 0.72 + i * 0.43, 0.398, 0.64, 0.055, 0.02, (0.20, 0.45, 0.56), builder=glow)
            add(0, 0.85 + i * 0.43, 0.40, 0.24, 0.24, 0.02, (0.05, 0.06, 0.08))
        add(-0.61, 1.6, 0.0, 0.035, 1.6, 0.5, (0.20, 0.23, 0.28))
        add(0.61, 1.6, 0.0, 0.035, 1.6, 0.5, (0.20, 0.23, 0.28))
        col(0, 0, 0.64, 0.48)

    elif kind == "pedestal":
        add(0, 0.05, 0, 0.6, 0.1, 0.6, (0.15, 0.16, 0.18))
        add(0, 0.51, 0, 0.34, 0.82, 0.34, (0.19, 0.21, 0.24))
        add(0, 0.955, 0, 0.62, 0.07, 0.62, (0.12, 0.13, 0.16))
        add(0, 0.992, 0, 0.46, 0.012, 0.46, (0.20, 0.24, 0.29))
        col(0, 0, 0.34, 0.34)

    elif kind == "debris":
        papers = int(p.get("papers", 4))
        # Old dark stain and scattered sheets.
        add(rng.uniform(-0.15, 0.15), 0.006, rng.uniform(-0.1, 0.1), rng.uniform(0.8, 1.35), 0.006, rng.uniform(0.6, 1.0),
            (0.105, 0.095, 0.085), ry=rng.uniform(0, 40))
        for i in range(papers):
            ox, oz = rng.uniform(-0.7, 0.7), rng.uniform(-0.65, 0.65)
            paper_col = rng.choice([(0.58, 0.55, 0.47), (0.50, 0.49, 0.44), (0.62, 0.58, 0.48), (0.45, 0.43, 0.38)])
            add(ox, 0.022 + i * 0.002, oz, 0.22, 0.006, 0.3, paper_col, ry=rng.uniform(0, 180))
        # A broken plank or two.
        for i in range(2):
            add(rng.uniform(-0.5, 0.5), 0.035, rng.uniform(-0.5, 0.5), rng.uniform(0.6, 1.1), 0.045, 0.09,
                (0.22, 0.17, 0.12), ry=rng.uniform(0, 180))

    elif kind == "radiator":
        col_ = (0.48, 0.46, 0.41)
        for i in range(8):
            add(-0.42 + i * 0.12, 0.46, 0, 0.075, 0.58, 0.11, col_)
        add(0, 0.2, 0, 0.98, 0.045, 0.045, shade(col_, 0.8))
        add(0, 0.72, 0, 0.98, 0.045, 0.045, shade(col_, 0.8))
        col(0, 0, 0.5, 0.1)

    elif kind == "bench":
        wood = (0.24, 0.18, 0.13)
        for i in range(3):
            add(0, 0.47, -0.14 + i * 0.14, 1.55, 0.045, 0.115, shade(wood, 0.95 + i * 0.05))
        for i in range(2):
            add(0, 0.78 + i * 0.18, -0.245, 1.55, 0.11, 0.04, shade(wood, 0.88 + i * 0.06))
        for ox in (-0.66, 0.66):
            add(ox, 0.24, 0, 0.055, 0.46, 0.43, (0.10, 0.11, 0.11))
            add(ox, 0.72, -0.23, 0.05, 0.68, 0.05, (0.10, 0.11, 0.11))
        col(0, 0, 0.8, 0.24)

    elif kind == "mailboxes":
        frame = (0.21, 0.18, 0.14)
        brass = (0.62, 0.50, 0.25)
        add(0, 1.72, 0.025, 0.86, 0.92, 0.04, frame)
        for row in range(4):
            for cidx in range(3):
                ox = -0.27 + cidx * 0.27
                oy = 2.02 - row * 0.2
                add(ox, oy, 0.06, 0.23, 0.16, 0.045, shade(frame, 1.22))
                cyl(ox + 0.07, oy, 0.092, 0.016, 0.025, brass, axis="z", segments=6)
                add(ox, oy + 0.045, 0.085, 0.12, 0.014, 0.008, (0.08, 0.07, 0.06))

    # No default fallback: every prop kind above is explicit.
    return None


def build_haunt_prop(kind: str, builder: MeshBuilder) -> None:
    """Build a hauntable prop in local space around the origin (feet at y=0, facing +z)."""
    def ignore(*_args, **_kwargs) -> None:
        return None

    glow = MeshBuilder()
    if kind == "doll":
        # Seated porcelain doll on a tiny chair.
        skin = (0.62, 0.58, 0.52)
        dress = (0.24, 0.20, 0.25)
        builder.add_box((0, 0.12, 0), (0.36, 0.24, 0.34), (0.16, 0.12, 0.10))
        builder.add_box((0, 0.34, 0), (0.24, 0.36, 0.18), dress)
        builder.add_box((0, 0.70, 0), (0.21, 0.21, 0.20), skin)
        builder.add_box((0, 0.81, -0.01), (0.25, 0.12, 0.22), (0.12, 0.10, 0.09))
        for sign in (-1, 1):
            builder.add_box((sign * 0.16, 0.38, 0.05), (0.07, 0.32, 0.07), skin, yaw=sign * 16)
            builder.add_box((sign * 0.09, 0.16, 0.17), (0.075, 0.1, 0.24), (0.52, 0.48, 0.43))
            builder.add_box((sign * 0.052, 0.70, 0.102), (0.035, 0.025, 0.012), (0.04, 0.04, 0.045))
            glow.add_box((sign * 0.052, 0.70, 0.108), (0.018, 0.012, 0.006), (0.75, 0.62, 0.36))
        builder.add_box((0, 0.62, 0.103), (0.06, 0.012, 0.012), (0.28, 0.10, 0.10))
        builder.add_box((-0.24, 0.05, 0.12), (0.35, 0.06, 0.3), (0.14, 0.12, 0.10), yaw=25)
    else:
        build_prop(kind if kind != "box" else "single_box", 0.0, 0.0, 0.0, 0.0, {}, builder, glow, ignore, f"haunt_{kind}")
    # Merge any glow geometry into the main lit mesh (unlit for eyes is handled by the entity material tint).
    offset = len(builder.vertices)
    for i, vertex in enumerate(glow.vertices):
        builder.vertices.append(vertex)
        builder.normals.append(glow.normals[i])
        builder.colors.append(glow.colors[i])
    for tri in glow.triangles:
        builder.triangles.append((tri[0] + offset, tri[1] + offset, tri[2] + offset))
