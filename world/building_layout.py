"""Halden House layout: rooms, doors, windows, lights, props and story pickups.

Pure data. Coordinates are in metres. Cell coordinates use (x, z); a room
rectangle (x0, z0, x1, z1) is inclusive and covers world x..x+1, z..z+1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CELL = 1.0
FLOOR_HEIGHT = 2.9
BASEMENT_Y = -3.6
RAMP_TOP_X = 29.0
RAMP_BOTTOM_X = 24.0
RAMP_DEPTH = 3.6
LIGHT_HEIGHT = 2.44
STAIR_REGION = (23.5, 30.2, 3.8, 6.2)  # min x, max x, min z, max z


@dataclass(frozen=True)
class RoomSpec:
    id: str
    name: str
    layer: int
    rects: tuple[tuple[int, int, int, int], ...]
    floor_color: tuple[float, float, float]
    wall_color: tuple[float, float, float]
    ceiling_color: tuple[float, float, float]
    short_name: str = ""

    def cells(self):
        seen = set()
        for x0, z0, x1, z1 in self.rects:
            for x in range(x0, x1 + 1):
                for z in range(z0, z1 + 1):
                    if (x, z) not in seen:
                        seen.add((x, z))
                        yield x, z

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        xs0 = min(r[0] for r in self.rects)
        zs0 = min(r[1] for r in self.rects)
        xs1 = max(r[2] for r in self.rects)
        zs1 = max(r[3] for r in self.rects)
        return xs0, zs0, xs1, zs1


@dataclass(frozen=True)
class DoorSpec:
    id: str
    name: str
    edge: tuple[tuple[int, int], tuple[int, int]]  # ((x1,z1),(x2,z2))
    layer: int
    kind: str = "door"  # door | arch | secret
    locked: bool = False
    key_id: str = ""
    lock_text: str = ""
    width: float = 0.92
    open_angle: float = 92.0

    def nodes(self) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        (x1, z1), (x2, z2) = self.edge
        return (self.layer, x1, z1), (self.layer, x2, z2)


@dataclass(frozen=True)
class LightSpec:
    id: str
    room_id: str
    x: float
    z: float
    layer: int
    color: tuple[float, float, float]
    power: float = 2.0
    radius: float = 7.5
    requires_power: bool = False
    flicker: float = 0.0
    base_on: bool = True
    fixture: bool = True
    emergency: bool = False


@dataclass(frozen=True)
class PropSpec:
    kind: str
    room_id: str
    x: float
    z: float
    rot: float = 0.0
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PickupSpec:
    id: str
    kind: str  # 'item' | 'document'
    target_id: str
    room_id: str
    x: float
    z: float
    y_offset: float
    name: str
    color: tuple[float, float, float]
    visual: str = "paper"


@dataclass(frozen=True)
class HauntSpec:
    id: str
    kind: str
    room_id: str
    start: tuple[float, float, float]  # x, z, rot
    alternate: tuple[float, float, float]


@dataclass(frozen=True)
class FlavorSpec:
    id: str
    kind: str  # mirror | sign | note
    room_id: str
    x: float
    z: float
    y_offset: float
    name: str
    text: str = ""


# ---------------------------------------------------------------------------
# Rooms
# ---------------------------------------------------------------------------
ROOM_LIST: tuple[RoomSpec, ...] = (
    # Ground floor
    RoomSpec("apt1a", "Apartment 1A", 0, ((2, 2, 8, 8),), (0.27, 0.22, 0.17), (0.43, 0.42, 0.37), (0.22, 0.22, 0.21), "APT 1A"),
    RoomSpec("corridor", "Ground Corridor", 0, ((2, 9, 28, 10),), (0.20, 0.19, 0.17), (0.34, 0.35, 0.34), (0.17, 0.17, 0.17), "CORRIDOR"),
    RoomSpec("common", "Residents' Common Room", 0, ((9, 2, 12, 8),), (0.24, 0.18, 0.13), (0.35, 0.31, 0.26), (0.20, 0.19, 0.17), "COMMON ROOM"),
    RoomSpec("lobby", "Entrance Lobby", 0, ((13, 2, 18, 8),), (0.25, 0.24, 0.22), (0.37, 0.33, 0.29), (0.22, 0.21, 0.20), "LOBBY"),
    RoomSpec("laundry", "Laundry", 0, ((19, 2, 23, 8),), (0.26, 0.27, 0.26), (0.38, 0.40, 0.38), (0.22, 0.23, 0.23), "LAUNDRY"),
    RoomSpec("stairtop", "Stairwell Landing", 0, ((26, 6, 29, 8), (29, 4, 29, 5)), (0.21, 0.20, 0.19), (0.35, 0.35, 0.33), (0.19, 0.19, 0.18), "STAIRS"),
    RoomSpec("ramp", "Basement Staircase", 0, ((24, 4, 28, 5),), (0.25, 0.25, 0.24), (0.30, 0.30, 0.29), (0.19, 0.19, 0.18), "STAIRS"),
    RoomSpec("apt101", "Apartment 101", 0, ((2, 11, 8, 18),), (0.25, 0.20, 0.16), (0.39, 0.35, 0.31), (0.21, 0.20, 0.19), "APT 101"),
    RoomSpec("storage", "Storage Room", 0, ((9, 11, 12, 15),), (0.22, 0.21, 0.19), (0.30, 0.31, 0.30), (0.18, 0.18, 0.18), "STORAGE"),
    RoomSpec("manager", "Manager's Office", 0, ((13, 11, 18, 18),), (0.22, 0.17, 0.12), (0.34, 0.28, 0.23), (0.19, 0.17, 0.15), "MANAGER"),
    RoomSpec("apt102", "Apartment 102", 0, ((19, 11, 24, 18),), (0.28, 0.27, 0.25), (0.42, 0.41, 0.39), (0.22, 0.22, 0.21), "APT 102"),
    RoomSpec("electrical", "Electrical Room", 0, ((26, 11, 28, 14),), (0.20, 0.21, 0.22), (0.31, 0.33, 0.35), (0.17, 0.18, 0.19), "ELECTRICAL"),
    # Basement
    RoomSpec("underpass", "Basement Underpass", 1, ((3, 4, 23, 5), (6, 3, 6, 3)), (0.16, 0.17, 0.18), (0.23, 0.25, 0.26), (0.12, 0.13, 0.14), "UNDERPASS"),
    RoomSpec("vault", "Memory Vault", 1, ((2, 1, 10, 2),), (0.16, 0.18, 0.20), (0.25, 0.28, 0.31), (0.11, 0.13, 0.15), "VAULT"),
    RoomSpec("archive", "Archive", 1, ((3, 6, 10, 11),), (0.19, 0.17, 0.15), (0.28, 0.27, 0.25), (0.12, 0.12, 0.12), "ARCHIVE"),
    RoomSpec("boiler", "Boiler Room", 1, ((11, 6, 14, 11),), (0.18, 0.17, 0.16), (0.25, 0.23, 0.21), (0.12, 0.11, 0.10), "BOILER"),
    RoomSpec("core", "ECHO Core", 1, ((16, 6, 22, 12),), (0.10, 0.11, 0.13), (0.15, 0.17, 0.20), (0.08, 0.09, 0.11), "ECHO CORE"),
)

ROOMS: dict[str, RoomSpec] = {room.id: room for room in ROOM_LIST}
GROUND_ROOM_IDS = tuple(room.id for room in ROOM_LIST if room.layer == 0)
BASEMENT_ROOM_IDS = tuple(room.id for room in ROOM_LIST if room.layer == 1)
ALL_ROOM_IDS = tuple(ROOMS.keys())


def room_center(room_id: str) -> tuple[float, float]:
    room = ROOMS[room_id]
    x0, z0, x1, z1 = room.bounds
    # Cell-space bounding box uses inclusive max cell; world edge is +1.
    return (x0 + x1 + 1) / 2.0, (z0 + z1 + 1) / 2.0


# ---------------------------------------------------------------------------
# Doors and permanent openings
# ---------------------------------------------------------------------------
DOOR_LIST: tuple[DoorSpec, ...] = (
    # Ground floor apartment stack
    DoorSpec("d_apt1a", "Apartment 1A", ((5, 8), (5, 9)), 0),
    DoorSpec("d_common", "Common Room", ((10, 8), (10, 9)), 0),
    DoorSpec("a_lobby_w", "Lobby Arch", ((15, 8), (15, 9)), 0, kind="arch"),
    DoorSpec("a_lobby_e", "Lobby Arch", ((16, 8), (16, 9)), 0, kind="arch"),
    DoorSpec("d_laundry", "Laundry", ((21, 8), (21, 9)), 0),
    DoorSpec("d_stairwell", "Stairwell", ((27, 8), (27, 9)), 0),
    DoorSpec("d_apt101", "Apartment 101", ((5, 10), (5, 11)), 0),
    DoorSpec("d_storage", "Storage Room", ((10, 10), (10, 11)), 0),
    DoorSpec("d_manager", "Manager's Office", ((15, 10), (15, 11)), 0, locked=True, key_id="office_key",
             lock_text="The handle is locked. A brass key would fit."),
    DoorSpec("d_apt102", "Apartment 102", ((21, 10), (21, 11)), 0),
    DoorSpec("d_electrical", "Electrical Room", ((27, 10), (27, 11)), 0),
    DoorSpec("d_secret", "Bookcase Passage", ((18, 16), (19, 16)), 0, kind="secret", locked=True,
             lock_text="The bookcase is fixed to the wall by a hidden catch."),
    # Staircase landing openings (no panels)
    DoorSpec("a_ramp_landing_a", "Staircase", ((28, 4), (29, 4)), 0, kind="arch"),
    DoorSpec("a_ramp_landing_b", "Staircase", ((28, 5), (29, 5)), 0, kind="arch"),
    # Basement
    DoorSpec("d_archive", "Archive", ((6, 5), (6, 6)), 1),
    DoorSpec("d_boiler", "Boiler Room", ((12, 5), (12, 6)), 1),
    DoorSpec("d_core", "ECHO Core", ((19, 5), (19, 6)), 1, locked=True, key_id="core_override",
             lock_text="CORE LOCK // OVERRIDE CIPHER REQUIRED"),
    DoorSpec("d_vault", "Memory Vault", ((6, 3), (6, 2)), 1, locked=True, key_id="vault_key",
             lock_text="A cold steel door. An archive key would fit."),
)

DOORS: dict[str, DoorSpec] = {door.id: door for door in DOOR_LIST}
ARCH_IDS = tuple(door.id for door in DOOR_LIST if door.kind == "arch")
REAL_DOORS = tuple(door for door in DOOR_LIST if door.kind != "arch")
SECRET_DOOR_ID = "d_secret"
FRONT_DOOR_CELLS = ((0, 15, 2), (0, 16, 2))
FRONT_DOOR_CENTER = (16.0, 0.0, 2.12)  # y is floor height
FRONT_DOOR_WIDTH = 1.72
FRONT_DOOR_HEIGHT = 2.32

# Stair links join the layer-0 ramp cells to the layer-1 underpass cells.
STAIR_LINKS: tuple[tuple[tuple[int, int, int], tuple[int, int, int]], ...] = (
    ((0, 24, 4), (1, 23, 4)),
    ((0, 24, 5), (1, 23, 5)),
)

# Boundary sides that are open (no wall) because another layer connects here:
# (layer, cell_x, cell_z, side)
OPEN_BOUNDARIES: frozenset[tuple[int, int, int, str]] = frozenset({
    (0, 24, 4, "W"), (0, 24, 5, "W"),
    (1, 23, 4, "E"), (1, 23, 5, "E"),
})

# ---------------------------------------------------------------------------
# Windows: (layer, cell_x, cell_z, side)
# ---------------------------------------------------------------------------
WINDOWS: tuple[tuple[int, int, int, str], ...] = (
    (0, 2, 5, "W"), (0, 2, 6, "W"),
    (0, 10, 2, "S"), (0, 11, 2, "S"),
    (0, 13, 2, "S"), (0, 14, 2, "S"), (0, 17, 2, "S"), (0, 18, 2, "S"),
    (0, 21, 2, "S"), (0, 22, 2, "S"), (0, 23, 6, "E"),
    (0, 28, 10, "E"), (0, 2, 10, "W"),
    (0, 29, 7, "E"), (0, 29, 8, "E"),
    (0, 4, 18, "N"), (0, 5, 18, "N"), (0, 7, 18, "N"), (0, 2, 15, "W"),
    (0, 10, 15, "N"), (0, 11, 15, "N"),
    (0, 15, 18, "N"), (0, 16, 18, "N"), (0, 17, 18, "N"), (0, 13, 17, "W"),
    (0, 20, 18, "N"), (0, 21, 18, "N"), (0, 23, 18, "N"), (0, 24, 13, "E"), (0, 24, 14, "E"),
    (0, 28, 14, "E"),
    # Basement slit windows
    (1, 3, 4, "S"), (1, 10, 4, "S"), (1, 15, 4, "S"),
    (1, 22, 8, "E"), (1, 22, 9, "E"),
)

# ---------------------------------------------------------------------------
# Lights
# ---------------------------------------------------------------------------
LIGHT_LIST: tuple[LightSpec, ...] = (
    LightSpec("l_corr_w", "corridor", 5.5, 10.0, 0, (1.0, 0.80, 0.58), 2.2, 8.5, flicker=0.45),
    LightSpec("l_corr_m", "corridor", 15.5, 10.0, 0, (1.0, 0.84, 0.64), 2.5, 9.0, flicker=0.12),
    LightSpec("l_corr_e", "corridor", 24.5, 10.0, 0, (1.0, 0.80, 0.58), 2.1, 8.5, flicker=0.32),
    LightSpec("l_apt1a", "apt1a", 5.4, 5.2, 0, (1.0, 0.71, 0.46), 1.2, 5.4, flicker=0.18),
    LightSpec("l_common", "common", 11.0, 5.4, 0, (1.0, 0.78, 0.52), 2.0, 6.8, flicker=0.16),
    LightSpec("l_lobby", "lobby", 16.0, 5.4, 0, (0.94, 0.88, 0.76), 2.5, 8.2, flicker=0.20),
    LightSpec("l_laundry", "laundry", 21.5, 5.2, 0, (0.74, 0.90, 0.82), 1.7, 5.8, flicker=0.50),
    LightSpec("l_stair", "stairtop", 27.6, 7.4, 0, (1.0, 0.36, 0.24), 2.0, 6.6, flicker=0.30, emergency=True),
    LightSpec("l_apt101", "apt101", 5.4, 15.0, 0, (0.95, 0.70, 0.46), 1.4, 6.0, flicker=0.28),
    LightSpec("l_storage", "storage", 11.0, 13.5, 0, (0.86, 0.82, 0.70), 1.2, 5.2, flicker=0.55),
    LightSpec("l_manager", "manager", 16.0, 14.6, 0, (1.0, 0.76, 0.48), 2.0, 6.8, flicker=0.08),
    LightSpec("l_apt102", "apt102", 22.0, 15.0, 0, (0.74, 0.84, 0.94), 1.6, 6.4, flicker=0.32),
    LightSpec("l_electrical", "electrical", 27.5, 13.0, 0, (0.90, 0.80, 0.62), 1.2, 4.8, flicker=0.55),
    # Basement
    LightSpec("l_under_w", "underpass", 8.0, 5.0, 1, (1.0, 0.36, 0.24), 1.7, 7.0, flicker=0.28, emergency=True),
    LightSpec("l_under_e", "underpass", 17.0, 5.0, 1, (1.0, 0.36, 0.24), 1.7, 7.2, flicker=0.36, emergency=True),
    LightSpec("l_archive", "archive", 7.0, 9.0, 1, (0.70, 0.84, 1.0), 2.1, 7.0, requires_power=True, flicker=0.12),
    LightSpec("l_archive_term", "archive", 10.0, 8.5, 1, (0.62, 0.82, 1.0), 1.3, 3.6, requires_power=True,
              flicker=0.04, fixture=False),
    LightSpec("l_core", "core", 19.5, 9.2, 1, (1.0, 0.27, 0.22), 2.6, 8.8, flicker=0.42, emergency=True),
    LightSpec("l_core_screen", "core", 19.5, 11.8, 1, (0.68, 0.84, 1.0), 1.5, 4.4, flicker=0.06, fixture=False),
    LightSpec("l_vault", "vault", 6.5, 2.2, 1, (0.48, 0.64, 0.96), 1.6, 5.2, flicker=0.10),
    LightSpec("l_boiler", "boiler", 12.8, 8.5, 1, (1.0, 0.48, 0.22), 1.3, 5.2, flicker=0.48),
)

LIGHTS: dict[str, LightSpec] = {light.id: light for light in LIGHT_LIST}

# ---------------------------------------------------------------------------
# Props (static procedural geometry + colliders)
# ---------------------------------------------------------------------------
PROP_LIST: tuple[PropSpec, ...] = (
    # Apartment 1A
    PropSpec("rug", "apt1a", 5.5, 4.8, 0, {"w": 2.8, "d": 2.1, "color": (0.26, 0.16, 0.14)}),
    PropSpec("bed", "apt1a", 2.95, 6.8, 0, {"blanket": (0.33, 0.29, 0.24)}),
    PropSpec("nightstand", "apt1a", 4.35, 7.65, 0),
    PropSpec("sofa", "apt1a", 5.9, 2.85, 0, {"w": 2.2, "color": (0.25, 0.31, 0.27)}),
    PropSpec("coffee_table", "apt1a", 5.9, 4.35, 0, {"w": 1.2, "d": 0.6}),
    PropSpec("kitchen_set", "apt1a", 8.62, 3.5, -90, {"w": 2.2}),
    PropSpec("fridge", "apt1a", 8.47, 5.15, -90),
    PropSpec("wardrobe", "apt1a", 2.7, 2.8, 90, {"w": 1.1}),
    PropSpec("mirror", "apt1a", 2.08, 4.5, 90),
    PropSpec("debris", "apt1a", 7.0, 6.2, 15, {"seed": 11}),
    # Corridor
    PropSpec("bench", "corridor", 8.0, 10.72, 180),
    PropSpec("radiator", "corridor", 13.4, 10.84, 180),
    PropSpec("boxes", "corridor", 18.5, 10.68, 180, {"seed": 3, "count": 2}),
    PropSpec("plant_dead", "corridor", 2.7, 10.6, 0),
    PropSpec("boxes", "corridor", 25.0, 10.68, 5, {"seed": 4, "count": 2}),
    PropSpec("debris", "corridor", 15.0, 10.1, 80, {"seed": 21, "papers": 5}),
    PropSpec("debris", "corridor", 20.0, 9.5, 190, {"seed": 22, "papers": 3}),
    # Common room
    PropSpec("rug", "common", 11.0, 5.0, 0, {"w": 2.5, "d": 3.2, "color": (0.20, 0.23, 0.26)}),
    PropSpec("bookshelf", "common", 9.2, 3.3, 90, {"w": 1.45}),
    PropSpec("bookshelf", "common", 9.2, 6.5, 90, {"w": 1.45, "seed": 5}),
    PropSpec("table", "common", 11.4, 5.3, 0, {"w": 1.5, "d": 0.75}),
    PropSpec("armchair", "common", 12.35, 4.25, -90, {"color": (0.32, 0.24, 0.20)}),
    PropSpec("armchair", "common", 12.3, 6.3, -90, {"color": (0.32, 0.24, 0.20)}),
    PropSpec("floor_lamp", "common", 12.55, 7.9, 0, {"shade": (0.75, 0.62, 0.40)}),
    PropSpec("debris", "common", 10.0, 7.4, 25, {"seed": 31}),
    # Lobby
    PropSpec("rug", "lobby", 16.0, 5.6, 0, {"w": 2.7, "d": 4.0, "color": (0.25, 0.16, 0.15)}),
    PropSpec("desk", "lobby", 14.0, 3.35, 0, {"w": 1.8, "d": 0.65}),
    PropSpec("mailboxes", "lobby", 13.06, 5.4, 90),
    PropSpec("bench", "lobby", 13.38, 7.2, 90),
    PropSpec("plant_dead", "lobby", 18.45, 2.85, 0),
    PropSpec("plant_dead", "lobby", 18.4, 7.9, 80),
    PropSpec("painting", "lobby", 18.94, 6.9, -90, {"seed": 8}),
    # Laundry
    PropSpec("washing_machine", "laundry", 19.7, 2.55, 0, {"seed": 1}),
    PropSpec("washing_machine", "laundry", 20.45, 2.55, 0, {"seed": 2}),
    PropSpec("washing_machine", "laundry", 21.2, 2.55, 0, {"seed": 3}),
    PropSpec("cabinet", "laundry", 23.52, 5.2, -90, {"w": 1.25}),
    PropSpec("shelf_metal", "laundry", 19.36, 6.4, 90, {"seed": 2}),
    PropSpec("laundry_cart", "laundry", 21.2, 6.7, -15),
    PropSpec("debris", "laundry", 22.0, 7.7, 40, {"seed": 33, "papers": 3}),
    # Stair landing
    PropSpec("boxes", "stairtop", 26.45, 6.45, 0, {"seed": 6, "count": 2}),
    PropSpec("sign", "stairtop", 27.5, 8.93, 180, {"text": "BASEMENT  ↓  ARCHIVE", "y": 2.05}),
    # Apartment 101
    PropSpec("rug", "apt101", 5.5, 14.4, 0, {"w": 2.2, "d": 2.7, "color": (0.25, 0.21, 0.18)}),
    PropSpec("bed", "apt101", 2.95, 16.85, 0, {"blanket": (0.30, 0.24, 0.22)}),
    PropSpec("nightstand", "apt101", 4.35, 17.62, 0),
    PropSpec("wardrobe", "apt101", 2.7, 12.25, 90, {"w": 1.2}),
    PropSpec("table", "apt101", 7.2, 15.8, 0, {"w": 1.4, "d": 0.8}),
    PropSpec("chair", "apt101", 7.2, 15.0, 0),
    PropSpec("dresser", "apt101", 8.43, 17.3, -90, {"w": 1.6}),
    PropSpec("armchair", "apt101", 6.6, 12.35, 20, {"color": (0.30, 0.26, 0.23)}),
    PropSpec("boxes", "apt101", 4.0, 12.6, 15, {"seed": 9, "count": 2}),
    PropSpec("mirror", "apt101", 2.08, 14.2, 90),
    PropSpec("debris", "apt101", 6.0, 17.3, 120, {"seed": 41}),
    # Storage
    PropSpec("shelf_metal", "storage", 9.36, 12.6, 90, {"seed": 1}),
    PropSpec("shelf_metal", "storage", 12.64, 14.4, -90, {"seed": 4}),
    PropSpec("boxes", "storage", 11.4, 13.4, 10, {"seed": 12, "count": 3}),
    PropSpec("boxes", "storage", 10.2, 14.9, 30, {"seed": 13, "count": 2}),
    PropSpec("cabinet", "storage", 12.52, 12.0, -90, {"w": 1.2}),
    # Manager's office
    PropSpec("rug", "manager", 15.8, 14.7, 0, {"w": 3.0, "d": 2.5, "color": (0.19, 0.14, 0.13)}),
    PropSpec("desk", "manager", 15.6, 15.2, 0, {"w": 1.85, "d": 0.8}),
    PropSpec("chair", "manager", 15.6, 16.3, 180),
    PropSpec("bookshelf", "manager", 13.26, 13.0, 90, {"w": 1.45}),
    PropSpec("bookshelf", "manager", 13.26, 17.2, 90, {"w": 1.45, "seed": 7}),
    PropSpec("cabinet", "manager", 18.68, 12.1, -90, {"w": 1.4}),
    PropSpec("armchair", "manager", 18.2, 18.25, -135, {"color": (0.27, 0.20, 0.16)}),
    PropSpec("floor_lamp", "manager", 13.4, 15.8, 0, {"shade": (0.72, 0.58, 0.36)}),
    PropSpec("painting", "manager", 18.93, 14.0, -90, {"seed": 14}),
    PropSpec("debris", "manager", 17.3, 13.4, 70, {"seed": 51, "papers": 3}),
    # Apartment 102
    PropSpec("rug", "apt102", 21.6, 14.2, 0, {"w": 2.0, "d": 2.4, "color": (0.22, 0.21, 0.25)}),
    PropSpec("bed", "apt102", 23.8, 16.8, 0, {"blanket": (0.31, 0.32, 0.35)}),
    PropSpec("wardrobe", "apt102", 24.38, 13.0, -90, {"w": 1.2}),
    PropSpec("table", "apt102", 21.4, 15.45, 0, {"w": 1.3, "d": 0.75}),
    PropSpec("chair", "apt102", 21.4, 14.65, 0),
    PropSpec("dresser", "apt102", 19.46, 12.3, 90, {"w": 1.4}),
    PropSpec("mirror", "apt102", 24.92, 14.9, -90),
    PropSpec("boxes", "apt102", 20.4, 18.4, -10, {"seed": 16, "count": 2}),
    PropSpec("debris", "apt102", 23.1, 14.1, 30, {"seed": 61}),
    # Electrical room
    PropSpec("cabinet", "electrical", 26.38, 13.6, 90, {"w": 1.6}),
    PropSpec("boxes", "electrical", 26.55, 11.75, 5, {"seed": 17, "count": 2}),
    PropSpec("debris", "electrical", 27.4, 13.4, 110, {"seed": 71, "papers": 2}),
    # Underpass
    PropSpec("boxes", "underpass", 9.3, 5.62, 0, {"seed": 23, "count": 2}),
    PropSpec("boxes", "underpass", 15.2, 5.62, 0, {"seed": 24, "count": 2}),
    PropSpec("debris", "underpass", 11.0, 4.7, 80, {"seed": 81, "papers": 4}),
    PropSpec("debris", "underpass", 21.0, 5.2, 200, {"seed": 82, "papers": 3}),
    # Archive
    PropSpec("bookshelf", "archive", 4.0, 8.0, 0, {"w": 1.6, "tall": True}),
    PropSpec("bookshelf", "archive", 4.0, 10.0, 0, {"w": 1.6, "tall": True, "seed": 9}),
    PropSpec("bookshelf", "archive", 6.2, 9.2, 0, {"w": 1.6, "tall": True, "seed": 10}),
    PropSpec("bookshelf", "archive", 6.2, 10.9, 0, {"w": 1.6, "tall": True, "seed": 11}),
    PropSpec("terminal_desk", "archive", 10.42, 8.5, -90, {"w": 1.6}),
    PropSpec("chair", "archive", 9.35, 8.5, 90),
    PropSpec("table", "archive", 8.2, 10.9, 0, {"w": 1.1, "d": 0.55}),
    PropSpec("boxes", "archive", 3.8, 11.0, 10, {"seed": 25, "count": 2}),
    PropSpec("boxes", "archive", 9.8, 11.2, -15, {"seed": 26, "count": 2}),
    # Boiler room
    PropSpec("boiler", "boiler", 13.9, 9.8, 0),
    PropSpec("tank", "boiler", 11.65, 11.0, 0),
    PropSpec("boxes", "boiler", 11.6, 7.0, 15, {"seed": 27, "count": 2}),
    PropSpec("barrel", "boiler", 14.35, 7.1, 0),
    # ECHO core
    PropSpec("server_rack", "core", 16.42, 8.2, 90, {"seed": 1}),
    PropSpec("server_rack", "core", 16.42, 10.2, 90, {"seed": 2}),
    PropSpec("server_rack", "core", 22.56, 8.2, -90, {"seed": 3}),
    PropSpec("server_rack", "core", 22.56, 10.2, -90, {"seed": 4}),
    PropSpec("server_rack", "core", 17.7, 12.46, 180, {"seed": 5}),
    PropSpec("server_rack", "core", 21.3, 12.46, 180, {"seed": 6}),
    PropSpec("core_pillar", "core", 19.5, 9.15, 0),
    PropSpec("terminal_desk", "core", 19.5, 12.34, 180, {"w": 2.0, "big": True}),
    PropSpec("debris", "core", 18.4, 7.2, 30, {"seed": 91, "papers": 3}),
    # Vault
    PropSpec("cabinet", "vault", 3.2, 1.28, 0, {"w": 0.7}),
    PropSpec("cabinet", "vault", 4.0, 1.28, 0, {"w": 0.7}),
    PropSpec("cabinet", "vault", 4.8, 1.28, 0, {"w": 0.7}),
    PropSpec("shelf_metal", "vault", 10.45, 1.35, 180, {"seed": 6}),
    PropSpec("pedestal", "vault", 9.0, 1.65, 0),
    PropSpec("debris", "vault", 5.6, 2.5, 5, {"seed": 92, "papers": 2}),
)

# ---------------------------------------------------------------------------
# Story pickups
# ---------------------------------------------------------------------------
PICKUP_LIST: tuple[PickupSpec, ...] = (
    PickupSpec("p_flashlight", "item", "flashlight", "apt1a", 4.2, 7.58, 0.72, "Flashlight", (0.78, 0.60, 0.22), "flashlight"),
    PickupSpec("p_doc_wakeup", "document", "doc_wakeup", "apt1a", 4.63, 7.5, 0.70, "Torn Note", (0.80, 0.77, 0.66), "paper"),
    PickupSpec("p_office_key", "item", "office_key", "common", 11.0, 5.24, 0.86, "Brass Key", (0.82, 0.66, 0.28), "key"),
    PickupSpec("p_doc_directory", "document", "doc_directory", "common", 11.7, 5.35, 0.86, "Resident Directory", (0.78, 0.75, 0.64), "paper"),
    PickupSpec("p_fuse", "item", "fuse", "laundry", 23.22, 5.2, 1.46, "30A Fuse", (0.76, 0.70, 0.56), "fuse"),
    PickupSpec("p_battery", "item", "battery", "storage", 12.2, 12.0, 1.46, "Spare Battery", (0.50, 0.54, 0.32), "battery"),
    PickupSpec("p_doc_patient", "document", "doc_patient", "apt101", 4.35, 17.58, 0.70, "Observation Log — Subject Zero", (0.80, 0.77, 0.66), "paper"),
    PickupSpec("p_doc_manager", "document", "doc_manager", "manager", 15.05, 15.15, 0.89, "Manager's Log", (0.47, 0.32, 0.22), "journal"),
    PickupSpec("p_doc_incident", "document", "doc_incident", "manager", 15.82, 15.34, 0.89, "Incident Report 41", (0.78, 0.75, 0.64), "paper"),
    PickupSpec("p_vault_key", "item", "vault_key", "manager", 16.34, 15.06, 0.89, "Archive Key", (0.50, 0.68, 0.86), "key"),
    PickupSpec("p_doc_cycle", "document", "doc_cycle", "apt102", 21.3, 15.35, 0.86, "Calibration Cycle 09", (0.78, 0.75, 0.64), "paper"),
    PickupSpec("p_doc_echo", "document", "doc_echo", "archive", 8.2, 10.86, 0.88, "Project ECHO — Architecture", (0.70, 0.72, 0.74), "folder"),
    PickupSpec("p_doc_letter", "document", "doc_letter", "vault", 8.78, 1.68, 0.99, "Elias's Last Letter", (0.83, 0.80, 0.68), "letter"),
    PickupSpec("p_doc_mercy", "document", "doc_mercy", "vault", 9.23, 1.68, 0.99, "Mercy Protocol", (0.80, 0.77, 0.64), "paper"),
)

PICKUPS: dict[str, PickupSpec] = {pickup.id: pickup for pickup in PICKUP_LIST}

# ---------------------------------------------------------------------------
# Dynamic "moved while unseen" props
# ---------------------------------------------------------------------------
HAUNT_LIST: tuple[HauntSpec, ...] = (
    HauntSpec("haunt_chair", "chair", "corridor", (11.8, 9.45, 25.0), (17.2, 10.25, -20.0)),
    HauntSpec("haunt_chair_common", "chair", "common", (10.2, 3.2, 15.0), (11.8, 7.2, 160.0)),
    HauntSpec("haunt_box_storage", "box", "storage", (11.6, 13.4, 10.0), (10.2, 14.8, 35.0)),
    HauntSpec("haunt_doll", "doll", "apt102", (22.9, 13.8, 0.0), (20.8, 17.8, 180.0)),
    HauntSpec("haunt_chair_apt101", "chair", "apt101", (5.3, 13.3, 45.0), (4.1, 15.6, 200.0)),
)

# Flavor interactables (mirrors and a few story objects)
FLAVOR_LIST: tuple[FlavorSpec, ...] = (
    FlavorSpec("flavor_mirror_lobby", "mirror", "lobby", 18.82, 4.0, 1.42, "Mirror"),
    FlavorSpec("flavor_mirror_apt1a", "mirror", "apt1a", 2.18, 4.5, 1.42, "Mirror"),
    FlavorSpec("flavor_mirror_apt101", "mirror", "apt101", 2.18, 14.2, 1.42, "Mirror"),
    FlavorSpec("flavor_mirror_apt102", "mirror", "apt102", 24.8, 14.9, 1.42, "Mirror"),
)

# Special interactables that are not pickups or door panels.
# kind: panel | archive_terminal | core_terminal | lever | front_door
SPECIAL_INTERACTABLES: tuple[dict[str, Any], ...] = (
    {"id": "panel_install", "kind": "panel", "room_id": "electrical", "x": 28.55, "z": 12.8, "y_offset": 1.3,
     "name": "Electrical Panel"},
    {"id": "archive_terminal", "kind": "archive_terminal", "room_id": "archive", "x": 9.98, "z": 8.5, "y_offset": 1.2,
     "name": "Archive Terminal"},
    {"id": "core_terminal", "kind": "core_terminal", "room_id": "core", "x": 19.5, "z": 11.88, "y_offset": 1.25,
     "name": "ECHO Core Terminal"},
    {"id": "lever_secret", "kind": "lever", "room_id": "manager", "x": 18.72, "z": 14.0, "y_offset": 1.32,
     "name": "Brass Lever"},
    {"id": "front_door", "kind": "front_door", "room_id": "lobby", "x": 16.0, "z": 2.18, "y_offset": 1.2,
     "name": "Front Entrance"},
)

# ECHO's legal travel goals when it chooses to appear or withdraw.
# (layer, cell_x, cell_z, room_id)
ECHO_SPAWNS: tuple[tuple[int, int, int, str], ...] = (
    (0, 3, 17, "apt101"),
    (0, 17, 17, "manager"),
    (0, 25, 10, "corridor"),
    (0, 22, 6, "laundry"),
    (0, 14, 6, "lobby"),
    (0, 11, 7, "common"),
    (0, 27, 7, "stairtop"),
    (1, 4, 5, "underpass"),
    (1, 21, 5, "underpass"),
    (1, 8, 10, "archive"),
)

# Starting position and orientation: wake in Apartment 1A facing the nightstand.
START_POSITION = (4.65, 0.0, 5.55)
START_YAW = 0.25
START_PITCH = -4.0

# Useful story coordinate lists for UI / tests
BASEMENT_ROOM_IDS_SET = frozenset(BASEMENT_ROOM_IDS)
ARCHIVE_CODE = "2009"
