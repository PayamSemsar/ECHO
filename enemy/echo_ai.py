"""ECHO's behavioural AI: a perception-driven FSM that uses EchoMemory to predict, search and ambush.

Pure Python. It never receives the player's true position except through the
PlayerSnapshot it is given for sight checks, the noise events it hears, and the
observations stored in EchoMemory.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from typing import Any, Callable

from enemy.echo_memory import EchoMemory
from enemy.perception import NoiseStimulus, Perception
from enemy.state_machine import EchoState, EchoStateMachine
from player.player import PlayerSnapshot
from world import building_layout as L
from world.room_generator import Node, WorldGrid, WorldRuntime, edge_key


def _dist2(ax: float, az: float, bx: float, bz: float) -> float:
    return math.hypot(ax - bx, az - bz)


def _as_float(value, default: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if result != result or result in (float("inf"), float("-inf")):
        return default
    return result


def _as_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class EchoConfig:
    enabled: bool = False
    walk_speed: float = 1.3
    stalk_speed: float = 1.45
    hunt_speed: float = 2.35
    retreat_speed: float = 2.7
    sight_range: float = 8.0
    fov_deg: float = 90.0
    close_range: float = 1.3
    hearing_range: float = 7.0
    observe_interval: float = 7.0
    stalk_distance: float = 5.0
    hunt_trigger: float = 2.4
    attack_range: float = 1.3
    can_attack: bool = False
    can_hunt: bool = False
    attack_damage: float = 0.0
    stability_damage: float = 0.0
    attack_cooldown: float = 0.0
    light_repel: bool = True
    repel_gaze_time: float = 0.8
    repel_range: float = 6.5
    search_patience: float = 9.0
    lose_timeout: float = 6.0
    aggression: float = 0.3

    def for_chapter(self, chapter: int) -> "EchoConfig":
        base = CHAPTER_CONFIG.get(chapter, CHAPTER_CONFIG[4])
        return replace(base)


CHAPTER_CONFIG: dict[int, EchoConfig] = {
    1: EchoConfig(enabled=False),
    2: EchoConfig(
        enabled=True, walk_speed=1.25, stalk_speed=1.45, hunt_speed=2.35, retreat_speed=2.75,
        sight_range=8.0, fov_deg=90.0, close_range=1.3, hearing_range=7.0, observe_interval=7.0,
        stalk_distance=4.8, hunt_trigger=2.2, attack_range=1.25, can_attack=False, can_hunt=False,
        attack_damage=0.0, stability_damage=0.0, attack_cooldown=0.0, light_repel=True,
        repel_gaze_time=0.75, repel_range=6.5, search_patience=8.0, lose_timeout=6.0, aggression=0.25,
    ),
    3: EchoConfig(
        enabled=True, walk_speed=1.45, stalk_speed=1.65, hunt_speed=2.85, retreat_speed=3.0,
        sight_range=10.0, fov_deg=100.0, close_range=1.4, hearing_range=8.5, observe_interval=5.5,
        stalk_distance=4.6, hunt_trigger=2.5, attack_range=1.3, can_attack=True, can_hunt=True,
        attack_damage=22.0, stability_damage=18.0, attack_cooldown=9.0, light_repel=True,
        repel_gaze_time=1.5, repel_range=6.0, search_patience=10.0, lose_timeout=6.0, aggression=0.55,
    ),
    4: EchoConfig(
        enabled=True, walk_speed=1.65, stalk_speed=1.9, hunt_speed=3.45, retreat_speed=3.2,
        sight_range=12.0, fov_deg=110.0, close_range=1.6, hearing_range=10.0, observe_interval=4.0,
        stalk_distance=4.0, hunt_trigger=3.4, attack_range=1.35, can_attack=True, can_hunt=True,
        attack_damage=34.0, stability_damage=24.0, attack_cooldown=6.5, light_repel=False,
        repel_gaze_time=999.0, repel_range=0.0, search_patience=12.0, lose_timeout=5.0, aggression=0.95,
    ),
}


class EchoAI:
    def __init__(self, memory: EchoMemory, grid: WorldGrid, runtime: WorldRuntime,
                 hooks: dict[str, Callable[..., Any]] | None = None, seed: int = 1979) -> None:
        self.memory = memory
        self.grid = grid
        self.runtime = runtime
        self.hooks: dict[str, Callable[..., Any]] = dict(hooks or {})
        self.rng = random.Random(seed)
        self.sm = EchoStateMachine(EchoState.DORMANT)
        self.perception = Perception()
        self.chapter = 1
        self.cfg = CHAPTER_CONFIG[1]
        self.active = False

        # Kinematic state
        self.pos: list[float] = [0.0, 0.0, 0.0]
        self.layer = 0
        self.node: Node | None = None
        self.yaw = 0.0
        self.path: list[Node] = []
        self.path_index = 0
        self.goal_node: Node | None = None
        self.goal_kind = ""
        self.moving = False

        # Belief state (never live player truth)
        self.last_known: dict[str, Any] | None = None
        self.last_heard: dict[str, Any] | None = None
        self.last_seen_time = -999.0
        self.last_heard_time = -999.0
        self.time_unseen = 999.0
        self.gaze_time = 0.0
        self._observe_seen_time = 0.0

        # Timers and internal plans
        self.observe_timer = 0.0
        self.search_queue: list[Node] = []
        self.search_wait = 0.0
        self.attack_timer = 0.0
        self.attack_hit_done = False
        self.attack_cooldown_until = -999.0
        self.ambush_mode = False
        self.ambush_room = ""
        self.last_exploit_time = -999.0
        self.last_guess_room = ""
        self._last_guess_time = -999.0
        self._last_hide_used_time = -999.0
        self._last_route_used_time = -999.0
        self._last_runner_used_time = -999.0
        self._repath_timer = 0.0
        self._step_timer = 0.0
        self._retreat_targets_done = 0
        self._stuck_timer = 0.0
        self._last_pos_for_stuck: tuple[float, float] = (0.0, 0.0)
        self._pending_noises: list[NoiseStimulus] = []
        self._handled_noise_seqs: set[int] = set()
        self.repath_count = 0
        self.distance_travelled = 0.0

    # ------------------------------------------------------------------
    # Hooks
    # ------------------------------------------------------------------
    def _hook(self, name: str, *args: Any) -> Any:
        callback = self.hooks.get(name)
        if callback is None:
            return None
        try:
            return callback(*args)
        except Exception as exc:
            print(f"[echo hook:{name}] {exc}")
            return None

    def _set_state(self, new_state: EchoState, now: float, reason: str, snapshots: dict[str, Any] | None = None) -> None:
        old = self.sm.state
        if new_state == old:
            return
        if not self.sm.change(new_state, reason):
            self.sm.force(new_state, reason)
        self._on_enter_state(new_state, now, snapshots or {})
        self._hook("on_state_changed", new_state.value, old.value, reason)

    def _on_enter_state(self, state: EchoState, now: float, ctx: dict[str, Any]) -> None:
        self.path = []
        self.path_index = 0
        self.goal_node = None
        self.goal_kind = ""
        self.moving = False
        self.search_wait = 0.0
        self.ambush_mode = False
        self.ambush_room = ""
        self._stuck_timer = 0.0
        if state == EchoState.OBSERVING:
            self._observe_seen_time = 0.0
            self.gaze_time = 0.0
            self.observe_timer = 0.6
            self._plan_observation()
        elif state == EchoState.INVESTIGATING:
            self._plan_investigation()
        elif state == EchoState.SEARCHING:
            self._build_search_queue(now)
            self.search_wait = 0.0
        elif state == EchoState.STALKING:
            self._observe_seen_time = 0.0
            self._repath_timer = 0.0
            self.gaze_time = 0.0
        elif state == EchoState.HUNTING:
            self._repath_timer = 0.0
            self.gaze_time = 0.0
        elif state == EchoState.ATTACKING:
            self.attack_timer = 0.0
            self.attack_hit_done = False
        elif state == EchoState.RETREATING:
            self.gaze_time = 0.0
            self.ambush_mode = False
            self._plan_retreat(ctx.get("threat"))
        elif state == EchoState.DORMANT:
            self.active = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def configure(self, chapter: int) -> None:
        self.chapter = max(1, min(4, int(chapter)))
        self.cfg = self.cfg.for_chapter(self.chapter)
        self.perception.configure(self.cfg.sight_range, self.cfg.fov_deg, self.cfg.close_range, self.cfg.hearing_range)
        if not self.cfg.enabled:
            self.deactivate()
        elif self.active:
            # Keep the current state but soften/tighten the new reflexes.
            if not self.cfg.can_hunt and self.sm.state in (EchoState.HUNTING, EchoState.ATTACKING):
                self._set_state(EchoState.STALKING, self.memory.clock, "chapter_downgrade")

    def activate(self, now: float, player: PlayerSnapshot) -> bool:
        """Place ECHO at a legal far spawn and begin OBSERVING."""
        self.active = True
        self.last_known = None
        self.last_heard = None
        self.last_seen_time = -999.0
        self.last_heard_time = -999.0
        self.time_unseen = 999.0
        self.gaze_time = 0.0
        self._observe_seen_time = 0.0
        self.attack_cooldown_until = -999.0
        self._pending_noises.clear()
        blocked = self.runtime.nav_blocked(for_echo=True)
        best_node: Node | None = None
        best_score = -1e9
        for layer, cx, cz, room in L.ECHO_SPAWNS:
            node = (layer, cx, cz)
            if node not in self.grid.cells:
                continue
            if not self.grid.find_path(node, self._player_node_guess(player, blocked), blocked):
                # A spawn is legal even if the player is currently behind a locked door;
                # at least require it to be in a walkable region of the same main component.
                if not self.grid.reachable_rooms(node, blocked):
                    continue
            wx, wy, wz = self.grid.world_center(node)
            dist = math.sqrt((wx - player.x) ** 2 + (wz - player.z) ** 2 + (wy - player.y) ** 2)
            score = dist
            score += 9.0 if layer == player.layer else -2.0
            score += 7.0 if room != player.room_id else -30.0
            score += self.rng.uniform(0.0, 1.5)
            if score > best_score:
                best_score, best_node = score, node
        if best_node is None:
            best_node = L.ECHO_SPAWNS[0][:3]
        wx, _, wz = self.grid.world_center(best_node)
        self.node = best_node
        self.layer = best_node[0]
        self.pos = [wx, self.grid.node_height(best_node) + 0.02, wz]
        self.yaw = 0.0
        self.sm = EchoStateMachine(EchoState.DORMANT)
        self.sm.force(EchoState.DORMANT, "activate")
        self._set_state(EchoState.OBSERVING, now, "activated")
        return True

    def deactivate(self) -> None:
        self.active = False
        self.path = []
        self.path_index = 0
        self.goal_node = None
        self.moving = False
        old = self.sm.state
        if old != EchoState.DORMANT:
            self.sm.force(EchoState.DORMANT, "deactivated")
            self._hook("on_state_changed", EchoState.DORMANT.value, old.value, "deactivated")

    def _player_node_guess(self, player: PlayerSnapshot, blocked: set) -> Node:
        cell = self.grid.cell_at(player.x, player.z, player.y)
        return cell.node if cell else (player.layer, int(player.x // 1), int(player.z // 1))

    # ------------------------------------------------------------------
    # Noise input
    # ------------------------------------------------------------------
    def receive_noise(self, stimulus: NoiseStimulus) -> None:
        if stimulus.seq <= 0:
            stimulus.seq = len(self._pending_noises) + len(self._handled_noise_seqs) + 1
        if stimulus.seq in self._handled_noise_seqs:
            return
        self._pending_noises.append(stimulus)
        if len(self._pending_noises) > 24:
            self._pending_noises = self._pending_noises[-24:]

    def _prune_noises(self, now: float) -> None:
        self._pending_noises = [n for n in self._pending_noises if now - n.time <= 2.6]
        if len(self._handled_noise_seqs) > 256:
            self._handled_noise_seqs = set(sorted(self._handled_noise_seqs)[-96:])

    # ------------------------------------------------------------------
    # Planning helpers
    # ------------------------------------------------------------------
    def _nav(self) -> set:
        return self.runtime.nav_blocked(for_echo=True)

    def _center(self, node: Node) -> tuple[float, float, float]:
        return self.grid.world_center(node)

    def _room_center_node(self, room_id: str) -> Node | None:
        cells = self.grid.cells_in_room(room_id)
        if not cells:
            return None
        cx, cz = L.room_center(room_id)
        best = min(cells, key=lambda c: (abs(c.x + 0.5 - cx) + abs(c.z + 0.5 - cz), c.x, c.z))
        return best.node

    def _set_path(self, goal: Node | None, kind: str, blocked: set, force: bool = False) -> bool:
        if goal is None or self.node is None or goal not in self.grid.cells:
            self.path = []
            self.path_index = 0
            self.goal_node = None
            self.goal_kind = ""
            return False
        if not force and self.goal_node == goal and self.path and self.path_index < len(self.path):
            return True
        path = self.grid.find_path(self.node, goal, blocked)
        self.repath_count += 1
        if not path:
            self.path = []
            self.path_index = 0
            self.goal_node = None
            self.goal_kind = ""
            return False
        self.path = path
        self.path_index = 1 if len(path) > 1 and path[0] == self.node else 0
        self.goal_node = goal
        self.goal_kind = kind
        return True

    def _path_done(self) -> bool:
        return not self.path or self.path_index >= len(self.path)

    def _open_door_ahead(self) -> None:
        if self.node is None or self._path_done():
            return
        target = self.path[self.path_index]
        door_id = self.grid.door_for_edge(self.node, target)
        if not door_id:
            return
        door = self.runtime.door(door_id)
        if door is None:
            return
        if not door.open and self.runtime.door_passable_by_echo(door_id):
            self._hook("open_door", door_id, True)  # (door_id, opened_by_echo)

    def _follow_path(self, dt: float, speed: float, now: float) -> bool:
        """Move along the current path. Returns True when the goal node is reached."""
        if self._path_done() or self.node is None:
            self.moving = False
            return True
        target = self.path[self.path_index]
        tx, ty, tz = self._center(target)
        dx, dz = tx - self.pos[0], tz - self.pos[2]
        dist = math.hypot(dx, dz)
        step = max(0.02, speed * dt)
        self._open_door_ahead()
        if dist <= max(step, 0.05):
            nx, nz = tx, tz
            arrived = True
        else:
            nx = self.pos[0] + dx / dist * step
            nz = self.pos[2] + dz / dist * step
            arrived = False
            self._face_movement(dx, dz, dt)
        old_x, old_z = self.pos[0], self.pos[2]
        self.pos[0], self.pos[2] = nx, nz
        # Follow the walkable floor (smooth ramp) using the local height.
        ref_y = self.pos[1] + 0.58
        ny = self.grid.floor_at(nx, nz, ref_y)
        cell = self.grid.cell_at(nx, nz, ref_y)
        if ny is None or cell is None:
            # Defensive: never walk off the map.
            self.pos[0], self.pos[2] = old_x, old_z
            self.moving = False
            return False
        self.pos[1] = ny + 0.02
        self.layer = cell.layer
        moved = math.hypot(nx - old_x, nz - old_z)
        self.distance_travelled += moved
        self.moving = moved > 1e-5
        if moved < 0.001 and not arrived:
            self._stuck_timer += dt
        else:
            self._stuck_timer = max(0.0, self._stuck_timer - dt * 0.5)
        # Echo footstep hook for nearby spatial audio.
        self._step_timer += moved
        step_gap = 1.35 if speed >= 2.6 else 1.65
        if self._step_timer >= step_gap:
            self._step_timer = 0.0
            self._hook("on_echo_step", (self.pos[0], self.pos[1], self.pos[2]), "run" if speed >= 2.6 else "walk")
        if arrived:
            self.node = target
            self.layer = target[0]
            self.pos[0], self.pos[1], self.pos[2] = tx, ty, tz
            self.path_index += 1
            return self._path_done()
        if self._stuck_timer > 1.6:
            # Replan once; the caller handles persistent failure by choosing a new goal.
            self._stuck_timer = 0.0
            self.path = []
            self.goal_node = None
            return True
        return False

    def _face_movement(self, dx: float, dz: float, dt: float, rate: float = 7.5) -> None:
        if abs(dx) + abs(dz) < 1e-6:
            return
        target = math.atan2(dx, dz)
        diff = (target - self.yaw + math.pi) % (2 * math.pi) - math.pi
        self.yaw = (self.yaw + diff * min(1.0, dt * rate) + math.pi) % (2 * math.pi) - math.pi

    def _face_point(self, x: float, z: float, dt: float, rate: float = 6.0) -> None:
        self._face_movement(x - self.pos[0], z - self.pos[2], dt, rate)

    def _memory_used(self, kind: str, detail: str, now: float, cooldown: float, last_attr: str) -> None:
        last = getattr(self, last_attr)
        if now - last < cooldown:
            return
        setattr(self, last_attr, now)
        self._hook("on_memory_used", kind, detail)

    # ------------------------------------------------------------------
    # Observation, investigation, search, retreat planning
    # ------------------------------------------------------------------
    def _plan_observation(self) -> None:
        """Pick a watching position from memory, not from the player's live location."""
        blocked = self._nav()
        rooms: list[str] = []
        base_room = self.last_known.get("room") if self.last_known else None
        if base_room:
            rooms.extend(self.memory.predicted_next_rooms(base_room, 2))
            rooms.append(base_room)
        for room, _ in self.memory.favorite_rooms(3):
            if room not in rooms:
                rooms.append(room)
        for room, _ in self.memory.favorite_hide_rooms(2):
            if room not in rooms:
                rooms.append(room)
        # Mix in public rooms so ECHO does not become a statue.
        public = ["corridor", "lobby", "common", "laundry", "stairtop", "apt101", "manager", "apt102", "underpass", "archive"]
        candidates: list[Node] = []
        for room in rooms:
            node = self._room_center_node(room)
            if node is not None:
                candidates.append(node)
        if len(candidates) > 1:
            self.rng.shuffle(candidates)
            candidates = candidates[:4]
        for room in self.rng.sample(public, k=min(4, len(public))):
            node = self._room_center_node(room)
            if node is not None:
                candidates.append(node)
        for goal in candidates:
            if goal == self.node:
                continue
            if self._set_path(goal, "observe", blocked):
                self.observe_timer = self.cfg.observe_interval
                return
        # Fallback: stay where we are.
        self.path = []
        self.goal_node = None
        self.observe_timer = 2.0

    def _plan_investigation(self) -> None:
        blocked = self._nav()
        goal: Node | None = None
        if self.last_heard:
            goal = self.last_heard.get("node")
        if goal is None and self.last_known:
            goal = self.last_known.get("node")
        if goal is None:
            return
        # If no route exists, the next update falls through to SEARCHING.
        self._set_path(goal, "investigate", blocked)

    def _build_search_queue(self, now: float) -> None:
        blocked = self._nav()
        queue: list[Node] = []
        seen: set[Node] = set()

        def add(node: Node | None, kind: str = "") -> None:
            if node is None or node in seen or node not in self.grid.cells:
                return
            if self.node is None:
                return
            if not self.grid.find_path(self.node, node, blocked):
                return
            seen.add(node)
            queue.append(node)

        # 1. Remembered hiding places. This is how ECHO learns to check "your" room.
        hide_cells = self.memory.favorite_hide_cells(4)
        for room, cell, _count in hide_cells:
            cell_obj = self.grid.cells.get(cell)
            if cell_obj is not None and cell_obj.room_id == room:
                add(cell)
        if hide_cells and self.node is not None:
            self._memory_used("hide", hide_cells[0][0], now, 16.0, "_last_hide_used_time")

        # 2. Last known position and nearby cells in the same room.
        if self.last_known:
            base: Node | None = self.last_known.get("node")
            add(base)
            if base is not None:
                cell = self.grid.cells.get(base)
                if cell is not None:
                    for nxt in self.grid.neighbours(base, blocked):
                        if self.grid.cells[nxt].room_id == cell.room_id and len(queue) < 6:
                            add(nxt)
            # 3. Rooms the player usually goes to after the last known room.
            for room in self.memory.predicted_next_rooms(str(self.last_known.get("room", "")), 2):
                add(self._room_center_node(room))

        # 4. Favourite rooms, then rooms the player avoids.
        for room, _ in self.memory.favorite_rooms(2):
            add(self._room_center_node(room))
        if len(queue) < 5:
            for room in self.memory.avoided_rooms(limit=3):
                add(self._room_center_node(room))
        if len(queue) < 3:
            for room in ("corridor", "lobby", "common", "laundry", "underpass", "archive", "apt101", "apt102"):
                add(self._room_center_node(room))
        self.search_queue = queue[:7]
        if self.search_queue:
            self._set_path(self.search_queue.pop(0), "search", blocked)

    def _plan_retreat(self, threat: tuple[float, float, float] | None) -> None:
        blocked = self._nav()
        tx, ty, tz = threat if threat else (self.pos[0], self.pos[1], self.pos[2])
        best_node: Node | None = None
        best_score = -1e9
        threat_room = ""
        if self.last_known:
            threat_room = str(self.last_known.get("room", ""))
        for layer, cx, cz, room in L.ECHO_SPAWNS:
            node = (layer, cx, cz)
            if node == self.node or node not in self.grid.cells:
                continue
            if self.node is None or not self.grid.find_path(self.node, node, blocked):
                continue
            wx, _, wz = self.grid.world_center(node)
            score = _dist2(wx, wz, tx, tz)
            score += 7.0 if layer == self.layer else -3.0
            if room == threat_room:
                score -= 12.0
            score += self.rng.uniform(0.0, 2.0)
            if score > best_score:
                best_score, best_node = score, node
        if best_node is not None:
            self._set_path(best_node, "retreat", blocked, force=True)

    # ------------------------------------------------------------------
    # Main update
    # ------------------------------------------------------------------
    def update(self, dt: float, now: float, player: PlayerSnapshot,
               camera_forward: tuple[float, float, float] | None = None,
               flashlight_on_echo: bool = False) -> str:
        dt = max(0.0, min(0.1, float(dt)))
        self._last_dt = dt
        self.sm.update(dt)
        if not self.active or self.sm.state == EchoState.DORMANT:
            self.moving = False
            return self.sm.state.value
        self._prune_noises(now)
        blocked_sight = self.runtime.sight_blocked()
        sight = self.perception.can_see(tuple(self.pos), self.layer, self.yaw, player, self.grid, blocked_sight)
        heard = self.perception.best_noise(tuple(self.pos), self.layer, self._pending_noises, self.grid, blocked_sight)
        new_noise: NoiseStimulus | None = None
        if heard.heard and heard.stimulus is not None and heard.stimulus.seq not in self._handled_noise_seqs:
            new_noise = heard.stimulus
            self._handled_noise_seqs.add(new_noise.seq)
            self._register_heard(new_noise, now)
        saw = sight.seen
        if saw:
            self._observe_player(player, now, flashlight_on_echo)
        else:
            self.time_unseen += dt
            self.gaze_time = max(0.0, self.gaze_time - dt * 0.55)
            self._observe_seen_time = max(0.0, self._observe_seen_time - dt * 0.5)

        state = self.sm.state
        if state == EchoState.OBSERVING:
            self._tick_observing(dt, now, player, sight, new_noise, saw)
        elif state == EchoState.INVESTIGATING:
            self._tick_investigating(dt, now, player, sight, new_noise, saw)
        elif state == EchoState.SEARCHING:
            self._tick_searching(dt, now, player, sight, new_noise, saw)
        elif state == EchoState.STALKING:
            self._tick_stalking(dt, now, player, sight, new_noise, saw, flashlight_on_echo)
        elif state == EchoState.HUNTING:
            self._tick_hunting(dt, now, player, sight, new_noise, saw)
        elif state == EchoState.ATTACKING:
            self._tick_attacking(dt, now, player, saw)
        elif state == EchoState.RETREATING:
            self._tick_retreating(dt, now, player, sight, new_noise, saw)
        return self.sm.state.value

    # ------------------------------------------------------------------
    # Perception bookkeeping
    # ------------------------------------------------------------------
    def _register_heard(self, noise: NoiseStimulus, now: float) -> None:
        node = self.grid.nearest_node(noise.x, noise.z, noise.y, prefer_layer=noise.layer)
        if node is None:
            return
        cell = self.grid.cells.get(node)
        room = cell.room_id if cell else noise.room_id
        self.last_heard = {
            "x": noise.x, "y": noise.y, "z": noise.z, "layer": noise.layer, "node": node,
            "room": room, "time": now, "kind": noise.kind, "loudness": noise.loudness,
        }
        self.last_heard_time = now

    def _observe_player(self, player: PlayerSnapshot, now: float, flashlight_on_echo: bool) -> None:
        cell = self.grid.cell_at(player.x, player.z, player.y)
        node = cell.node if cell else (player.layer, int(player.x // 1), int(player.z // 1))
        self.last_known = {
            "x": player.x, "y": player.y, "z": player.z, "layer": player.layer, "node": node,
            "room": cell.room_id if cell else player.room_id, "time": now,
        }
        self.last_seen_time = now
        self.time_unseen = 0.0
        self._observe_seen_time += 0.0  # advanced by callers with dt
        if flashlight_on_echo and self.cfg.light_repel:
            self.gaze_time += self._last_dt
        else:
            self.gaze_time = max(0.0, self.gaze_time - self._last_dt * 0.4)

    def _player_dist(self, player: PlayerSnapshot) -> float:
        return math.hypot(player.x - self.pos[0], player.z - self.pos[2])

    def _react_to_sight(self, now: float, dist: float, reason: str = "sight") -> None:
        cfg = self.cfg
        if not cfg.can_hunt:
            self._set_state(EchoState.STALKING, now, reason)
        elif self.chapter == 3 and dist > 4.2:
            self._set_state(EchoState.STALKING, now, reason)
        else:
            self._set_state(EchoState.HUNTING, now, reason)

    def _maybe_attack(self, now: float, dist: float) -> bool:
        if self.cfg.can_attack and dist <= self.cfg.attack_range and now >= self.attack_cooldown_until:
            self._set_state(EchoState.ATTACKING, now, "in_reach")
            return True
        return False

    def _maybe_repelled(self, now: float, dist: float) -> bool:
        if self.cfg.light_repel and self.gaze_time >= self.cfg.repel_gaze_time and dist <= self.cfg.repel_range:
            threat = (self.last_known["x"], self.last_known["y"], self.last_known["z"]) if self.last_known else None
            self._set_state(EchoState.RETREATING, now, "repelled_by_light", {"threat": threat})
            return True
        return False

    # ------------------------------------------------------------------
    # State ticks
    # ------------------------------------------------------------------
    def _tick_observing(self, dt: float, now: float, player: PlayerSnapshot, sight, new_noise, saw: bool) -> None:
        cfg = self.cfg
        dist = sight.distance if saw else 999.0
        if saw:
            self._observe_seen_time += dt
            if self._maybe_repelled(now, dist):
                return
            trigger = 2.6 if self.chapter == 2 else 4.0
            if dist <= trigger or self._observe_seen_time >= (1.0 if self.chapter == 2 else 0.5):
                self._react_to_sight(now, dist, "observed_player")
                return
        if new_noise is not None and not saw:
            self._set_state(EchoState.INVESTIGATING, now, f"heard_{new_noise.kind}")
            return
        self.observe_timer -= dt
        if self.observe_timer <= 0.0 or self._path_done():
            if self._path_done() and self.observe_timer > 0.25:
                # Hold the post for a moment, scanning.
                self.moving = False
                if saw:
                    self._face_point(player.x, player.z, dt, rate=3.0)
                self.observe_timer -= dt
                return
            self._plan_observation()
        reached = self._follow_path(dt, cfg.walk_speed, now)
        if reached:
            self.moving = False
            self.goal_kind = "watching"
            if self.observe_timer < 1.5:
                self.observe_timer = self.rng.uniform(2.0, 4.0)
            if saw:
                self._face_point(player.x, player.z, dt, rate=3.0)
        if self.sm.time_in_state > cfg.observe_interval * 3.5:
            self._plan_observation()

    def _tick_investigating(self, dt: float, now: float, player: PlayerSnapshot, sight, new_noise, saw: bool) -> None:
        cfg = self.cfg
        if saw:
            self._react_to_sight(now, sight.distance, "saw_while_investigating")
            return
        if new_noise is not None:
            self._plan_investigation()
            if self.sm.state != EchoState.INVESTIGATING:
                return
        if self._path_done() and self.goal_kind != "investigate_hold":
            if not self._set_path(self.last_heard.get("node") if self.last_heard else None, "investigate", self._nav(), force=True):
                if self.last_known:
                    self._set_path(self.last_known.get("node"), "investigate", self._nav(), force=True)
        if self._path_done():
            # Reached the source of the sound and found nothing.
            self._set_state(EchoState.SEARCHING, now, "nothing_at_noise")
            return
        reached = self._follow_path(dt, cfg.walk_speed, now)
        if reached:
            self._set_state(EchoState.SEARCHING, now, "reached_noise_source")
        elif self.sm.time_in_state > cfg.search_patience + 4.0:
            self._set_state(EchoState.SEARCHING, now, "investigation_timeout")

    def _tick_searching(self, dt: float, now: float, player: PlayerSnapshot, sight, new_noise, saw: bool) -> None:
        cfg = self.cfg
        if saw:
            self._react_to_sight(now, sight.distance, "found_player_while_searching")
            return
        if new_noise is not None and (new_noise.loudness >= 0.4 or self.sm.time_in_state > 1.0):
            self._set_state(EchoState.INVESTIGATING, now, f"heard_{new_noise.kind}_while_searching")
            return
        if self.search_wait > 0.0:
            self.search_wait -= dt
            self.moving = False
            # Scan the room while waiting.
            self.yaw = (self.yaw + dt * 1.15) % (2 * math.pi)
            if self.search_wait <= 0.0 and self.search_queue:
                if not self._set_path(self.search_queue.pop(0), "search", self._nav(), force=True):
                    pass
            return
        if self._path_done():
            if self.search_queue:
                if not self._set_path(self.search_queue.pop(0), "search", self._nav(), force=True):
                    # Unreachable entry: skip it.
                    self.search_wait = 0.05
                return
            self._set_state(EchoState.OBSERVING, now, "search_exhausted")
            return
        reached = self._follow_path(dt, cfg.walk_speed * 1.05, now)
        if reached:
            self.search_wait = 1.15
            self.moving = False
        elif self.sm.time_in_state > cfg.search_patience + 7.0:
            self._set_state(EchoState.OBSERVING, now, "search_timeout")

    def _tick_stalking(self, dt: float, now: float, player: PlayerSnapshot, sight, new_noise, saw: bool, flashlight_on_echo: bool) -> None:
        cfg = self.cfg
        blocked = self._nav()
        if saw:
            dist = sight.distance
            if self._maybe_repelled(now, dist):
                return
            self._observe_seen_time += dt
            # Escalate once close enough, unless the light is holding ECHO back.
            if cfg.can_hunt and dist <= cfg.hunt_trigger and self.gaze_time < cfg.repel_gaze_time * 0.55:
                if not self._maybe_attack(now, dist):
                    self._set_state(EchoState.HUNTING, now, "closed_distance")
                return
            if cfg.can_attack and dist <= cfg.attack_range and now >= self.attack_cooldown_until and not (cfg.light_repel and flashlight_on_echo):
                self._set_state(EchoState.ATTACKING, now, "in_reach")
                return

            # Exploit a player who keeps checking behind them: slip toward the predicted route.
            if (self.memory.is_looker() and not self.ambush_mode and self.sm.time_in_state > 1.6
                    and now - self.last_exploit_time > 15.0 and self.last_known):
                predicted = self.memory.predicted_next_rooms(self.last_known.get("room", ""), 2)
                if predicted:
                    room = predicted[0]
                    node = self._room_center_node(room)
                    if node is not None and self._set_path(node, "ambush", blocked, force=True):
                        self.ambush_mode = True
                        self.ambush_room = room
                        self._memory_used("attention", room, now, 0.0, "last_exploit_time")
            if self.ambush_mode:
                # Walk to the predicted route. If the player is right in front of us, keep watching.
                if self._path_done():
                    self.ambush_mode = False
                    self._face_point(player.x, player.z, dt, rate=5.0)
                else:
                    reached = self._follow_path(dt, cfg.walk_speed * 1.15, now)
                    if reached:
                        self.ambush_mode = False
                        self.goal_kind = "ambush_wait"
                return

            # Shadow the player at a distance, using only what is currently seen.
            self._repath_timer -= dt
            target = self.last_known.get("node")
            if dist > cfg.stalk_distance + 0.7:
                if self._repath_timer <= 0.0 or self.goal_node != target:
                    self._set_path(target, "stalk", blocked, force=True)
                    self._repath_timer = 0.3
                self._follow_path(dt, cfg.stalk_speed, now)
            else:
                # Close enough. Hold position and stare.
                self.path = []
                self.path_index = 0
                self.goal_node = None
                self.goal_kind = "stare"
                self.moving = False
                self._face_point(player.x, player.z, dt, rate=5.0)
            return

        # --- Player is not currently visible: use memory and sound only. ---
        self._observe_seen_time = 0.0
        if new_noise is not None and new_noise.loudness >= 0.3:
            goal = self.last_heard.get("node") if self.last_heard else None
            if goal is not None and self._set_path(goal, "stalk_noise", blocked, force=True):
                self.ambush_mode = False
                self._follow_path(dt, cfg.stalk_speed, now)
                return
        if self.time_unseen > cfg.lose_timeout or self.last_known is None:
            self._set_state(EchoState.SEARCHING, now, "lost_player")
            return
        base_room = self.last_known.get("room", "")
        # If we already walked to the last known place, guess the next room from memory.
        if self.ambush_mode or self.goal_kind == "guess_route":
            if not self._path_done():
                self._follow_path(dt, cfg.walk_speed * 1.1, now)
                return
            if self.goal_kind == "guess_route":
                self._set_state(EchoState.SEARCHING, now, "guess_failed")
            else:
                self.ambush_mode = False
            return
        if self.goal_kind != "stalk_memory":
            if self._set_path(self.last_known.get("node"), "stalk_memory", blocked, force=True):
                self.ambush_mode = False
                self._follow_path(dt, cfg.stalk_speed, now)
                return
        if self._path_done():
            predicted = self.memory.predicted_next_rooms(base_room, 2)
            if predicted:
                room = predicted[0]
                node = self._room_center_node(room)
                if node is not None and self._set_path(node, "guess_route", blocked, force=True):
                    self._memory_used("route", room, now, 8.0, "_last_route_used_time")
                    self.ambush_mode = False
                    self.goal_kind = "guess_route"
                    return
            self._set_state(EchoState.SEARCHING, now, "lost_player")
            return
        self._follow_path(dt, cfg.stalk_speed, now)

    def _tick_hunting(self, dt: float, now: float, player: PlayerSnapshot, sight, new_noise, saw: bool) -> None:
        cfg = self.cfg
        blocked = self._nav()
        if saw:
            dist = sight.distance
            self.gaze_time = 0.0
            if self._maybe_attack(now, dist):
                return
            target = self.last_known.get("node") if self.last_known else None
            self.ambush_mode = False
            self._repath_timer -= dt
            if target is not None and (self.goal_node != target or self._repath_timer <= 0.0):
                self._set_path(target, "hunt", blocked, force=True)
                self._repath_timer = 0.22
            if self._path_done():
                # We are on the player's cell. Face them and wait for attack cooldown.
                self.moving = False
                self._face_point(player.x, player.z, dt, rate=10.0)
            else:
                self._follow_path(dt, cfg.hunt_speed, now)
            # Running players are easier to track: ECHO reacts to the noise pattern.
            if new_noise is not None and self.memory.is_runner() and new_noise.loudness >= 0.8:
                self._memory_used("runner", new_noise.kind, now, 24.0, "_last_runner_used_time")
            return

        # No sight: go to the freshest legitimate lead (heard sound > last seen position > predicted route).
        lead_node: Node | None = None
        lead_kind = ""
        if self.last_heard and now - self.last_heard_time <= 1.4:
            lead_node = self.last_heard.get("node")
            lead_kind = "hunt_noise"
        elif self.last_known:
            lead_node = self.last_known.get("node")
            lead_kind = "hunt_last_seen"
        if lead_node is None:
            self._set_state(EchoState.SEARCHING, now, "hunt_lost_all_leads")
            return
        # While still inside the "recently seen" window, move toward the last lead.
        fresh_from_sound = bool(self.last_heard and now - self.last_heard_time <= 1.4)
        evidence_age = min(self.time_unseen, (now - self.last_heard_time) if fresh_from_sound else 999.0)
        if evidence_age > cfg.lose_timeout:
            if self.last_known and self.goal_kind not in ("hunt_guess", "guess_route"):
                predicted = self.memory.predicted_next_rooms(self.last_known.get("room", ""), 2)
                if predicted:
                    node = self._room_center_node(predicted[0])
                    if node is not None and self._set_path(node, "hunt_guess", blocked, force=True):
                        self._memory_used("route", predicted[0], now, 6.0, "_last_route_used_time")
                        self._repath_timer = 0.3
                        self._follow_path(dt, cfg.hunt_speed, now)
                        return
            self._set_state(EchoState.SEARCHING, now, "hunt_lost_player")
            return
        target = lead_node
        if not fresh_from_sound and self.goal_kind in ("hunt_guess", "guess_route"):
            # Reaching a remembered guess with no new evidence ends the chase into a search.
            if not self._path_done():
                self._follow_path(dt, cfg.hunt_speed, now)
            else:
                self._set_state(EchoState.SEARCHING, now, "hunt_guess_failed")
            return
        self._repath_timer -= dt
        if self.goal_node != target or self._repath_timer <= 0.0:
            if not self._set_path(target, lead_kind if lead_kind else "hunt", blocked, force=True):
                if self.last_known:
                    predicted = self.memory.predicted_next_rooms(self.last_known.get("room", ""), 2)
                    if predicted:
                        node = self._room_center_node(predicted[0])
                        if node is not None and self._set_path(node, "hunt_guess", blocked, force=True):
                            self._memory_used("route", predicted[0], now, 6.0, "_last_route_used_time")
                            self._repath_timer = 0.3
                            self._follow_path(dt, cfg.hunt_speed, now)
                            return
                self._set_state(EchoState.SEARCHING, now, "hunt_no_route")
                return
            self._repath_timer = 0.28
        reached = self._follow_path(dt, cfg.hunt_speed, now)
        if reached and not saw:
            if self.goal_kind == "hunt_guess":
                self._set_state(EchoState.SEARCHING, now, "hunt_guess_failed")
                return
            predicted = self.memory.predicted_next_rooms(self.last_known.get("room", "") if self.last_known else "", 2)
            if predicted:
                node = self._room_center_node(predicted[0])
                if node is not None and self._set_path(node, "hunt_guess", blocked, force=True):
                    self._memory_used("route", predicted[0], now, 6.0, "_last_route_used_time")
                    self.goal_kind = "hunt_guess"
                    return
            self._set_state(EchoState.SEARCHING, now, "hunt_found_nothing")

    def _tick_attacking(self, dt: float, now: float, player: PlayerSnapshot, saw: bool) -> None:
        cfg = self.cfg
        self.attack_timer += dt
        self.moving = False
        if saw and self.last_known:
            self._face_point(player.x, player.z, dt, rate=14.0)
        if self.attack_timer >= 0.22 and not self.attack_hit_done:
            self.attack_hit_done = True
            self.attack_cooldown_until = now + cfg.attack_cooldown
            flat = self._player_dist(player)
            dy = abs((player.y + 0.9) - (self.pos[1] + 1.2))
            if flat <= cfg.attack_range + 0.65 and dy <= 1.6:
                self._hook("on_attack", cfg.attack_damage, cfg.stability_damage)
                self._hook("on_sound", "echo_hit", tuple(self.pos), 1.0)
            else:
                self._hook("on_attack_miss")
                self._hook("on_sound", "echo_swipe", tuple(self.pos), 0.8)
        if self.attack_timer >= 0.66:
            if self.chapter >= 4 and saw:
                self._set_state(EchoState.HUNTING, now, "attack_recover")
            else:
                threat = (self.last_known["x"], self.last_known["y"], self.last_known["z"]) if self.last_known else None
                self._set_state(EchoState.RETREATING, now, "attack_withdraw", {"threat": threat})

    def _tick_retreating(self, dt: float, now: float, player: PlayerSnapshot, sight, new_noise, saw: bool) -> None:
        cfg = self.cfg
        if not self.path or self.goal_kind != "retreat":
            threat = (self.last_known["x"], self.last_known["y"], self.last_known["z"]) if self.last_known else None
            self._plan_retreat(threat)
        if self._path_done():
            # Melt back into the building and resume watching from a new position.
            self._set_state(EchoState.OBSERVING, now, "retreat_complete")
            return
        reached = self._follow_path(dt, cfg.retreat_speed, now)
        if reached:
            self._set_state(EchoState.OBSERVING, now, "retreat_complete")
        elif self.sm.time_in_state > 14.0:
            self._set_state(EchoState.OBSERVING, now, "retreat_timeout")

    # ------------------------------------------------------------------
    # Persistence and inspection
    # ------------------------------------------------------------------
    def belief_position(self) -> tuple[float, float, float] | None:
        """The position ECHO currently believes the player is at, from its own knowledge only."""
        if self.last_known and self.sm.clock - self.last_known.get("time", -999.0) < 999.0:
            return (self.last_known["x"], self.last_known["y"], self.last_known["z"])
        return None

    def debug_state(self) -> dict[str, Any]:
        return {
            "state": self.sm.state.value,
            "active": self.active,
            "chapter": self.chapter,
            "pos": [round(v, 2) for v in self.pos],
            "node": self.node,
            "goal": self.goal_kind,
            "goal_node": self.goal_node,
            "last_known_room": self.last_known.get("room") if self.last_known else "",
            "time_unseen": round(self.time_unseen, 2),
            "gaze": round(self.gaze_time, 2),
            "ambush": self.ambush_mode,
            "queue": len(self.search_queue),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter": self.chapter,
            "active": self.active,
            "state": self.sm.state.value,
            "pos": list(self.pos),
            "layer": self.layer,
            "node": list(self.node) if self.node else None,
            "yaw": self.yaw,
            "last_known": self.last_known,
            "last_heard": self.last_heard,
            "last_seen_time": self.last_seen_time,
            "last_heard_time": self.last_heard_time,
            "time_unseen": self.time_unseen,
            "attack_cooldown_until": self.attack_cooldown_until,
            "last_exploit_time": self.last_exploit_time,
            "last_guess_time": self._last_guess_time,
            "observe_timer": self.observe_timer,
        }

    def load_dict(self, data: dict[str, Any] | None, now: float | None = None) -> None:
        if not isinstance(data, dict):
            return
        self.chapter = max(1, min(4, _as_int(data.get("chapter", 1), 1)))
        self.cfg = self.cfg.for_chapter(self.chapter)
        self.perception.configure(self.cfg.sight_range, self.cfg.fov_deg, self.cfg.close_range, self.cfg.hearing_range)
        self.active = bool(data.get("active", False)) and self.cfg.enabled
        self.sm = EchoStateMachine(EchoState.DORMANT)
        pos = data.get("pos", [0.0, 0.0, 0.0])
        try:
            self.pos = [float(pos[0]), float(pos[1]), float(pos[2])]
        except Exception:
            self.pos = [0.0, 0.0, 0.0]
        self.layer = _as_int(data.get("layer", 0), 0)
        node = data.get("node")
        if isinstance(node, (list, tuple)) and len(node) == 3:
            try:
                self.node = (int(node[0]), int(node[1]), int(node[2]))
            except Exception:
                self.node = None
        else:
            self.node = None
        self.yaw = _as_float(data.get("yaw", 0.0), 0.0)
        self.last_known = data.get("last_known") if isinstance(data.get("last_known"), dict) else None
        if self.last_known and isinstance(self.last_known.get("node"), (list, tuple)):
            try:
                self.last_known["node"] = tuple(int(v) for v in self.last_known["node"])
            except Exception:
                self.last_known["node"] = None
        self.last_heard = data.get("last_heard") if isinstance(data.get("last_heard"), dict) else None
        if self.last_heard and isinstance(self.last_heard.get("node"), (list, tuple)):
            try:
                self.last_heard["node"] = tuple(int(v) for v in self.last_heard["node"])
            except Exception:
                self.last_heard["node"] = None
        self.last_seen_time = _as_float(data.get("last_seen_time", -999.0), -999.0)
        self.last_heard_time = _as_float(data.get("last_heard_time", -999.0), -999.0)
        self.time_unseen = _as_float(data.get("time_unseen", 999.0), 999.0)
        self.attack_cooldown_until = _as_float(data.get("attack_cooldown_until", -999.0), -999.0)
        self.last_exploit_time = _as_float(data.get("last_exploit_time", -999.0), -999.0)
        self._last_guess_time = _as_float(data.get("last_guess_time", -999.0), -999.0)
        self.observe_timer = _as_float(data.get("observe_timer", 0.6), 0.6)
        self.path = []
        self.path_index = 0
        self.goal_node = None
        self.goal_kind = ""
        self.search_queue = []
        self.search_wait = 0.0
        self.ambush_mode = False
        self.gaze_time = 0.0
        self.moving = False
        self._pending_noises.clear()
        if self.active:
            state_name = str(data.get("state", EchoState.OBSERVING.value))
            try:
                state = EchoState(state_name)
            except Exception:
                state = EchoState.OBSERVING
            if state == EchoState.DORMANT:
                state = EchoState.OBSERVING
            self.sm.force(state, "loaded")
            self.observe_timer = max(self.observe_timer, 0.5)
        else:
            self.sm.force(EchoState.DORMANT, "loaded")

    # We need the current dt inside _observe_player for gaze accumulation.
    _last_dt: float = 0.0

    def set_frame_dt(self, dt: float) -> None:
        self._last_dt = max(0.0, min(0.1, float(dt)))
