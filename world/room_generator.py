"""Building grid, runtime door state, pathfinding, line of sight and 2D collision.

Pure Python (no Ursina imports) so every gameplay rule can be unit tested.
"""
from __future__ import annotations

import heapq
from collections import defaultdict, deque
from dataclasses import dataclass

from world import building_layout as L

Node = tuple[int, int, int]  # (layer, cell_x, cell_z)


def edge_key(a: Node, b: Node) -> tuple[Node, Node]:
    return (a, b) if a <= b else (b, a)


def in_stair_region(x: float, z: float) -> bool:
    x0, x1, z0, z1 = L.STAIR_REGION
    return x0 <= x <= x1 and z0 <= z <= z1


@dataclass(frozen=True)
class Cell:
    layer: int
    x: int
    z: int
    room_id: str
    ramp: bool = False

    @property
    def node(self) -> Node:
        return (self.layer, self.x, self.z)

    @property
    def center_x(self) -> float:
        return self.x + 0.5

    @property
    def center_z(self) -> float:
        return self.z + 0.5

    @property
    def base_y(self) -> float:
        return L.BASEMENT_Y if self.layer == 1 else 0.0


@dataclass
class DoorRuntime:
    id: str
    open: bool = False
    locked: bool = False
    unlocked: bool = False
    progress: float = 0.0  # visual slide progress 0..1 (owned by renderer)

    def to_dict(self) -> dict:
        return {"open": self.open, "locked": self.locked, "unlocked": self.unlocked}


class CollisionWorld:
    """Axis-separated 2D collision against AABB footprints, with a spatial hash."""

    def __init__(self, bucket_size: float = 2.0) -> None:
        self.bucket_size = bucket_size
        self.boxes: dict[str, tuple[float, float, float, float]] = {}
        self.layers: dict[str, int] = {}
        self._buckets: dict[tuple[int, int], set[str]] = defaultdict(set)

    def _bucket_range(self, x0: float, z0: float, x1: float, z1: float):
        b = self.bucket_size
        for ix in range(int(x0 // b), int(x1 // b) + 1):
            for iz in range(int(z0 // b), int(z1 // b) + 1):
                yield ix, iz

    def add(self, box_id: str, x0: float, z0: float, x1: float, z1: float, layer: int = 0) -> None:
        self.remove(box_id)
        if x0 > x1:
            x0, x1 = x1, x0
        if z0 > z1:
            z0, z1 = z1, z0
        self.boxes[box_id] = (x0, z0, x1, z1)
        self.layers[box_id] = int(layer)
        for key in self._bucket_range(x0, z0, x1, z1):
            self._buckets[key].add(box_id)

    def remove(self, box_id: str) -> None:
        old = self.boxes.pop(box_id, None)
        self.layers.pop(box_id, None)
        if old is None:
            return
        for key in self._bucket_range(*old):
            bucket = self._buckets.get(key)
            if bucket is not None:
                bucket.discard(box_id)

    def query(self, x0: float, z0: float, x1: float, z1: float, layer: int | None = None) -> list[tuple[float, float, float, float]]:
        seen: set[str] = set()
        result = []
        for key in self._bucket_range(x0, z0, x1, z1):
            for box_id in self._buckets.get(key, ()):
                if box_id in seen:
                    continue
                seen.add(box_id)
                if layer is not None and self.layers.get(box_id, 0) != layer:
                    continue
                box = self.boxes.get(box_id)
                if box is not None and box[2] >= x0 and box[0] <= x1 and box[3] >= z0 and box[1] <= z1:
                    result.append(box)
        return result

    def collides(self, x: float, z: float, radius: float, layer: int | None = None) -> bool:
        for x0, z0, x1, z1 in self.query(x - radius, z - radius, x + radius, z + radius, layer):
            if x0 - radius < x < x1 + radius and z0 - radius < z < z1 + radius:
                return True
        return False

    def move(self, x: float, z: float, dx: float, dz: float, radius: float, layer: int | None = None) -> tuple[float, float, bool, bool]:
        """Move with independent axis resolution. Returns (x, z, hit_x, hit_z)."""
        hit_x = hit_z = False
        # X axis
        nx = x + dx
        if dx != 0.0:
            for x0, z0, x1, z1 in self.query(min(x, nx) - radius, z - radius, max(x, nx) + radius, z + radius, layer):
                if z0 - radius < z < z1 + radius:
                    if dx > 0 and x <= x0 - radius + 1e-6 and nx > x0 - radius:
                        nx = x0 - radius
                        hit_x = True
                    elif dx < 0 and x >= x1 + radius - 1e-6 and nx < x1 + radius:
                        nx = x1 + radius
                        hit_x = True
                    elif x0 - radius < nx < x1 + radius:
                        # Already inside the expanded box: push out along X.
                        if abs(nx - (x0 - radius)) < abs(nx - (x1 + radius)):
                            nx = x0 - radius
                        else:
                            nx = x1 + radius
                        hit_x = True
        # Z axis
        nz = z + dz
        if dz != 0.0:
            for x0, z0, x1, z1 in self.query(nx - radius, min(z, nz) - radius, nx + radius, max(z, nz) + radius, layer):
                if x0 - radius < nx < x1 + radius:
                    if dz > 0 and z <= z0 - radius + 1e-6 and nz > z0 - radius:
                        nz = z0 - radius
                        hit_z = True
                    elif dz < 0 and z >= z1 + radius - 1e-6 and nz < z1 + radius:
                        nz = z1 + radius
                        hit_z = True
                    elif z0 - radius < nz < z1 + radius:
                        if abs(nz - (z0 - radius)) < abs(nz - (z1 + radius)):
                            nz = z0 - radius
                        else:
                            nz = z1 + radius
                        hit_z = True
        return nx, nz, hit_x, hit_z


class WorldGrid:
    def __init__(self) -> None:
        self.cells: dict[Node, Cell] = {}
        self.cells_on_layer: dict[tuple[int, int, int], Cell] = {}
        self.cells_by_floor: dict[tuple[int, int], list[Cell]] = defaultdict(list)
        self.room_cells: dict[str, list[Cell]] = defaultdict(list)
        self._build_cells()
        self.door_by_edge: dict[tuple[Node, Node], str] = {}
        self.arch_edges: set[tuple[Node, Node]] = set()
        for door in L.DOOR_LIST:
            a, b = door.nodes()
            key = edge_key(a, b)
            self.door_by_edge[key] = door.id
            if door.kind == "arch":
                self.arch_edges.add(key)
        self.open_edges: set[tuple[Node, Node]] = set(self.door_by_edge.keys())
        self.stair_link_edges: set[tuple[Node, Node]] = {edge_key(a, b) for a, b in L.STAIR_LINKS}
        self.passable_edges: set[tuple[Node, Node]] = set(self.open_edges) | set(self.stair_link_edges)
        self.static_blocking_edges: set[tuple[Node, Node]] = set()
        self._build_edges()
        self._stair_neighbors: dict[Node, list[Node]] = defaultdict(list)
        for a, b in L.STAIR_LINKS:
            self._stair_neighbors[a].append(b)
            self._stair_neighbors[b].append(a)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_cells(self) -> None:
        for room in L.ROOM_LIST:
            ramp = room.id == "ramp"
            for x, z in room.cells():
                cell = Cell(room.layer, x, z, room.id, ramp=ramp)
                if cell.node in self.cells:
                    raise RuntimeError(f"Duplicate building cell {cell.node} ({room.id})")
                self.cells[cell.node] = cell
                self.cells_on_layer[(room.layer, x, z)] = cell
                self.cells_by_floor[(x, z)].append(cell)
                self.room_cells[room.id].append(cell)

    def _build_edges(self) -> None:
        for cell in self.cells.values():
            for side, (dx, dz) in (("E", (1, 0)), ("W", (-1, 0)), ("N", (0, 1)), ("S", (0, -1))):
                other = self.cells_on_layer.get((cell.layer, cell.x + dx, cell.z + dz))
                if other is None:
                    continue
                key = edge_key(cell.node, other.node)
                if cell.room_id == other.room_id:
                    self.passable_edges.add(key)
                    continue
                if key in self.passable_edges or key in self.static_blocking_edges:
                    continue
                self.static_blocking_edges.add(key)

    # ------------------------------------------------------------------
    # Heights and lookup
    # ------------------------------------------------------------------
    def cell_height_world(self, cell: Cell, wx: float, wz: float) -> float:
        if cell.ramp:
            run = L.RAMP_TOP_X - L.RAMP_BOTTOM_X
            t = (L.RAMP_TOP_X - wx) / run
            return -L.RAMP_DEPTH * max(0.0, min(1.0, t))
        return L.BASEMENT_Y if cell.layer == 1 else 0.0

    def center_height(self, cell: Cell) -> float:
        return self.cell_height_world(cell, cell.x + 0.5, cell.z + 0.5)

    def node_height(self, node: Node) -> float:
        cell = self.cells.get(node)
        return self.center_height(cell) if cell else 0.0

    def floor_at(self, wx: float, wz: float, ref_y: float, tolerance: float = 0.62) -> float | None:
        """Highest walkable floor at (wx, wz) that is not above ref_y + tolerance."""
        candidates = self.cells_by_floor.get((int(wx // 1), int(wz // 1)))
        if not candidates:
            return None
        best: float | None = None
        for cell in candidates:
            h = self.cell_height_world(cell, wx, wz)
            if h <= ref_y + tolerance and (best is None or h > best):
                best = h
        return best

    def cell_at(self, wx: float, wz: float, ref_y: float, tolerance: float = 0.62) -> Cell | None:
        candidates = self.cells_by_floor.get((int(wx // 1), int(wz // 1)))
        if not candidates:
            return None
        best: Cell | None = None
        best_h: float | None = None
        for cell in candidates:
            h = self.cell_height_world(cell, wx, wz)
            if h <= ref_y + tolerance and (best_h is None or h > best_h):
                best, best_h = cell, h
        return best

    def node_at(self, wx: float, wz: float, ref_y: float) -> Node | None:
        cell = self.cell_at(wx, wz, ref_y)
        return cell.node if cell else None

    def room_at(self, wx: float, wz: float, ref_y: float) -> str:
        cell = self.cell_at(wx, wz, ref_y)
        return cell.room_id if cell else ""

    def world_center(self, node: Node) -> tuple[float, float, float]:
        cell = self.cells.get(node)
        if cell is None:
            return (node[1] + 0.5, 0.0, node[2] + 0.5)
        return (cell.x + 0.5, self.center_height(cell) + 0.02, cell.z + 0.5)

    def nearest_node(self, wx: float, wz: float, ref_y: float, prefer_layer: int | None = None) -> Node | None:
        best: Node | None = None
        best_score = 1e9
        for cx in range(int(wx // 1) - 3, int(wx // 1) + 4):
            for cz in range(int(wz // 1) - 3, int(wz // 1) + 4):
                for cell in self.cells_by_floor.get((cx, cz), []):
                    tx, tz = cell.x + 0.5, cell.z + 0.5
                    h = self.center_height(cell)
                    score = (tx - wx) ** 2 + (tz - wz) ** 2 + ((h - ref_y) ** 2) * 0.6
                    if prefer_layer is not None and cell.layer != prefer_layer:
                        score += 25.0
                    if score < best_score:
                        best, best_score = cell.node, score
        return best

    def cells_in_room(self, room_id: str) -> list[Cell]:
        return list(self.room_cells.get(room_id, ()))

    def room_layer(self, room_id: str) -> int:
        return L.ROOMS[room_id].layer

    def room_center_node(self, room_id: str) -> Node | None:
        cells = self.room_cells.get(room_id)
        if not cells:
            return None
        return cells[len(cells) // 2].node

    # ------------------------------------------------------------------
    # Door-state dependent edge sets
    # ------------------------------------------------------------------
    def sight_blocked(self, runtime: "WorldRuntime") -> set[tuple[Node, Node]]:
        blocked = set(self.static_blocking_edges)
        for key, door_id in self.door_by_edge.items():
            if key in self.arch_edges:
                continue
            if not runtime.door_open(door_id):
                blocked.add(key)
        return blocked

    def nav_blocked(self, runtime: "WorldRuntime", for_echo: bool = False) -> set[tuple[Node, Node]]:
        blocked = set(self.static_blocking_edges)
        for key, door_id in self.door_by_edge.items():
            if key in self.arch_edges:
                continue
            if for_echo:
                if not runtime.door_passable_by_echo(door_id):
                    blocked.add(key)
            else:
                if not runtime.door_open(door_id):
                    blocked.add(key)
        return blocked

    # ------------------------------------------------------------------
    # Neighbours and pathfinding
    # ------------------------------------------------------------------
    def neighbours(self, node: Node, blocked: set[tuple[Node, Node]] | frozenset = frozenset()) -> list[Node]:
        cell = self.cells.get(node)
        if cell is None:
            return []
        result: list[Node] = []
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            other = self.cells_on_layer.get((cell.layer, cell.x + dx, cell.z + dz))
            if other is None:
                continue
            key = edge_key(node, other.node)
            if key not in self.passable_edges or key in blocked:
                continue
            result.append(other.node)
        for other_node in self._stair_neighbors.get(node, ()):
            key = edge_key(node, other_node)
            if key not in blocked:
                result.append(other_node)
        return result

    def find_path(self, start: Node, goal: Node, blocked: set[tuple[Node, Node]] | frozenset = frozenset(), max_expansions: int = 9000) -> list[Node]:
        if start not in self.cells or goal not in self.cells:
            return []
        if start == goal:
            return [start]
        blocked = blocked or frozenset()
        frontier: list[tuple[float, int, Node]] = [(0.0, 0, start)]
        came_from: dict[Node, Node] = {}
        cost: dict[Node, float] = {start: 0.0}
        counter = 0
        expansions = 0
        while frontier and expansions < max_expansions:
            _, _, current = heapq.heappop(frontier)
            expansions += 1
            if current == goal:
                path = [current]
                while current in came_from:
                    current = came_from[current]
                    path.append(current)
                path.reverse()
                return path
            for nxt in self.neighbours(current, blocked):
                step_cost = 1.0
                key = edge_key(current, nxt)
                if key in self.door_by_edge:
                    step_cost += 0.25
                new_cost = cost[current] + step_cost
                if nxt not in cost or new_cost < cost[nxt] - 1e-9:
                    cost[nxt] = new_cost
                    came_from[nxt] = current
                    counter += 1
                    # Manhattan heuristic (stair links do not break admissibility).
                    h = abs(nxt[1] - goal[1]) + abs(nxt[2] - goal[2]) + (abs(nxt[0] - goal[0]) * 2)
                    heapq.heappush(frontier, (new_cost + h, counter, nxt))
        return []

    def path_length(self, path: list[Node]) -> int:
        return max(0, len(path) - 1)

    def reachable_rooms(self, start: Node, blocked: set[tuple[Node, Node]] | frozenset = frozenset()) -> set[str]:
        if start not in self.cells:
            return set()
        seen = {start}
        queue = deque([start])
        rooms: set[str] = set()
        while queue:
            current = queue.popleft()
            rooms.add(self.cells[current].room_id)
            for nxt in self.neighbours(current, blocked):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return rooms

    # ------------------------------------------------------------------
    # Line of sight
    # ------------------------------------------------------------------
    def line_of_sight(self, a: tuple[float, float, float], b: tuple[float, float, float], layer_a: int, layer_b: int,
                      blocked: set[tuple[Node, Node]] | frozenset) -> bool:
        ax, ay, az = a
        bx, by, bz = b
        dx, dz = bx - ax, bz - az
        dist = (dx * dx + dz * dz) ** 0.5
        if dist > 70.0:
            return False
        if layer_a != layer_b:
            # Multi-level sight is only possible inside the open stairwell.
            return (in_stair_region(ax, az) and in_stair_region(bx, bz)
                    and 4.15 <= az <= 5.85 and 4.15 <= bz <= 5.85)
        if abs(ay - by) > 2.2:
            return False
        if dist < 1e-4:
            return self.cells_on_layer.get((layer_a, int(ax // 1), int(az // 1))) is not None
        steps = max(1, int(dist / 0.14) + 1)
        prev: Cell | None = None
        for i in range(steps + 1):
            t = i / steps
            sx, sz = ax + dx * t, az + dz * t
            cell = self.cells_on_layer.get((layer_a, int(sx // 1), int(sz // 1)))
            if cell is None:
                return False
            if prev is not None and cell.node != prev.node:
                if self._crossing_blocked(prev, cell, blocked):
                    return False
            prev = cell
        return True

    def _crossing_blocked(self, a: Cell, b: Cell, blocked) -> bool:
        if a.layer != b.layer:
            return False
        dx, dz = b.x - a.x, b.z - a.z
        if abs(dx) + abs(dz) == 1:
            return edge_key(a.node, b.node) in blocked
        # Diagonal cell change: require both orthogonal crossings to be clear.
        mid_x = self.cells_on_layer.get((a.layer, b.x, a.z))
        mid_z = self.cells_on_layer.get((a.layer, a.x, b.z))
        if mid_x is None or mid_z is None:
            return True
        return edge_key(a.node, mid_x.node) in blocked or edge_key(a.node, mid_z.node) in blocked

    # ------------------------------------------------------------------
    # Geometry helpers used by renderer and AI
    # ------------------------------------------------------------------
    def door_for_edge(self, a: Node, b: Node) -> str | None:
        return self.door_by_edge.get(edge_key(a, b))


class WorldRuntime:
    """Mutable world state: doors, breaker, pickups, story flags that live in the world."""

    def __init__(self, grid: WorldGrid) -> None:
        self.grid = grid
        self.doors: dict[str, DoorRuntime] = {}
        for door in L.DOOR_LIST:
            if door.kind == "arch":
                continue
            self.doors[door.id] = DoorRuntime(id=door.id, open=False, locked=door.locked, unlocked=not door.locked)
        self.secret_revealed = False
        self.power_restored = False
        self.picked: set[str] = set()
        self.lever_used = False
        self.front_unlocked = False
        self.haunt_moved: dict[str, bool] = {h.id: False for h in L.HAUNT_LIST}
        self.room_lights_off: dict[str, float] = {}
        self.extra: dict[str, str] = {}

    # ---- doors ---------------------------------------------------------
    def door(self, door_id: str) -> DoorRuntime | None:
        return self.doors.get(door_id)

    def door_open(self, door_id: str) -> bool:
        d = self.doors.get(door_id)
        if d is None:
            return True  # arches are always open
        return bool(d.open)

    def door_locked(self, door_id: str) -> bool:
        d = self.doors.get(door_id)
        return bool(d.locked and not d.unlocked) if d is not None else False

    def door_passable_by_echo(self, door_id: str) -> bool:
        d = self.doors.get(door_id)
        if d is None:
            return True
        if d.open:
            return True
        return not d.locked or d.unlocked

    def unlock_door(self, door_id: str) -> bool:
        d = self.doors.get(door_id)
        if d is None:
            return False
        d.locked = False
        d.unlocked = True
        return True

    def set_door_open(self, door_id: str, open_state: bool) -> bool:
        d = self.doors.get(door_id)
        if d is None:
            return False
        if open_state and d.locked and not d.unlocked:
            return False
        d.open = bool(open_state)
        return True

    def toggle_door(self, door_id: str) -> bool | None:
        """Toggle an unlocked door. Returns new state, or None if locked."""
        d = self.doors.get(door_id)
        if d is None:
            return None
        if d.locked and not d.unlocked:
            return None
        d.open = not d.open
        return d.open

    def unlock_secret(self) -> bool:
        d = self.doors.get(L.SECRET_DOOR_ID)
        if d is None:
            return False
        d.locked = False
        d.unlocked = True
        d.open = True
        self.secret_revealed = True
        self.lever_used = True
        return True

    def mark_picked(self, pickup_id: str) -> None:
        self.picked.add(pickup_id)

    # ---- navigation sets ----------------------------------------------
    def sight_blocked(self) -> set:
        return self.grid.sight_blocked(self)

    def nav_blocked(self, for_echo: bool = False) -> set:
        return self.grid.nav_blocked(self, for_echo=for_echo)

    # ---- persistence ---------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "doors": {door_id: d.to_dict() for door_id, d in self.doors.items()},
            "secret_revealed": self.secret_revealed,
            "power_restored": self.power_restored,
            "picked": sorted(self.picked),
            "lever_used": self.lever_used,
            "front_unlocked": self.front_unlocked,
            "haunt_moved": dict(self.haunt_moved),
        }

    def load_dict(self, data: dict | None) -> None:
        if not isinstance(data, dict):
            return
        doors = data.get("doors", {})
        if isinstance(doors, dict):
            for door_id, state in doors.items():
                d = self.doors.get(door_id)
                if d is None or not isinstance(state, dict):
                    continue
                d.open = bool(state.get("open", False))
                d.locked = bool(state.get("locked", d.locked))
                d.unlocked = bool(state.get("unlocked", d.unlocked))
        self.secret_revealed = bool(data.get("secret_revealed", self.secret_revealed))
        self.power_restored = bool(data.get("power_restored", self.power_restored))
        picked = data.get("picked", [])
        if isinstance(picked, list):
            self.picked = {str(p) for p in picked}
        self.lever_used = bool(data.get("lever_used", self.lever_used))
        self.front_unlocked = bool(data.get("front_unlocked", self.front_unlocked))
        haunt = data.get("haunt_moved", {})
        if isinstance(haunt, dict):
            for key, value in haunt.items():
                if key in self.haunt_moved:
                    self.haunt_moved[key] = bool(value)
