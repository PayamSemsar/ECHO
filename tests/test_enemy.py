"""ECHO AI tests: perception, memory-driven search, combat, retreat and persistence."""
from __future__ import annotations

import math

import pytest

from enemy.echo_ai import EchoAI
from enemy.echo_memory import EchoMemory
from enemy.perception import NoiseStimulus
from enemy.state_machine import EchoState
from player.player import PlayerSnapshot
from world.room_generator import WorldGrid, WorldRuntime


@pytest.fixture(scope="module")
def grid():
    return WorldGrid()


def _snap(x, z, layer=0, y=0.0, room="corridor", hidden=False, crouching=False, flashlight_on=False):
    return PlayerSnapshot(
        x=x, y=y, z=z, yaw=0.0, pitch=0.0, layer=layer, room_id=room, crouching=crouching, running=False,
        moving=False, flashlight_on=flashlight_on, hidden=hidden, speed=0.0, health=100.0, stability=100.0,
    )


def _make_ai(grid, chapter=2, hooks=None):
    runtime = WorldRuntime(grid)
    memory = EchoMemory()
    ai = EchoAI(memory, grid, runtime, hooks=hooks or {}, seed=7)
    ai.configure(chapter)
    far = _snap(4.65, 5.55, room="apt1a")
    if ai.cfg.enabled:
        ai.activate(0.0, far)
    return ai, runtime, memory


def _place_in_corridor(ai, x=20.5, z=9.5, node=(0, 20, 9), yaw=None):
    ai.node = node
    ai.layer = 0
    ai.pos = [x, 0.02, z]
    if yaw is not None:
        ai.yaw = yaw
    ai.path = []
    ai.path_index = 0
    ai.goal_node = None
    ai.goal_kind = ""
    ai.moving = False
    ai.observe_timer = 999.0
    ai.sm.force(EchoState.OBSERVING, "test_place")


def test_chapter_two_activation_and_observation(grid):
    ai, runtime, memory = _make_ai(grid, 2)
    assert ai.active is True
    assert ai.sm.state == EchoState.OBSERVING
    snap = _snap(4.65, 5.55, room="apt1a", hidden=True, crouching=True)
    starts = []
    for i in range(300):
        now = 0.05 + i * 0.05
        state = ai.update(0.05, now, snap, camera_forward=(0.0, 0.0, 1.0), flashlight_on_echo=False)
        starts.append(state)
    assert ai.last_known is None, "a hidden, silent player behind a wall must never be tracked"
    assert "HUNTING" not in starts and "ATTACKING" not in starts
    assert ai.active
    if ai.node is not None:
        assert ai.node in grid.cells
    # Chapter 1 has no ECHO.
    ai1, _rt, _mem = _make_ai(grid, 1)
    assert ai1.active is False
    assert ai1.sm.state == EchoState.DORMANT
    assert ai1.update(0.05, 0.05, snap) == "DORMANT"


def test_sight_leads_to_stalking_then_light_repels(grid):
    ai, runtime, memory = _make_ai(grid, 2)
    _place_in_corridor(ai, x=20.5, z=9.5, yaw=-math.pi / 2)
    player = _snap(16.0, 9.5, room="corridor", flashlight_on=True)
    states = []
    # First it notices the player without the light: sight escalates to STALKING.
    for i in range(60):
        state = ai.update(0.05, 0.05 + i * 0.05, player, camera_forward=(-1.0, 0.0, 0.0), flashlight_on_echo=False)
        states.append(state)
        if state == "STALKING":
            break
    assert states[-1] == "STALKING", f"expected stalking after being seen, got {set(states)}"
    assert "HUNTING" not in states and "ATTACKING" not in states, "chapter 2 ECHO cannot hunt or attack"
    # Now hold the flashlight beam on it: gaze builds and ECHO retreats.
    for i in range(50):
        state = ai.update(0.05, 3.05 + i * 0.05, player, camera_forward=(-1.0, 0.0, 0.0), flashlight_on_echo=True)
        states.append(state)
        if state == "RETREATING":
            break
    assert states[-1] == "RETREATING", f"held flashlight should repel ECHO, got {set(states)}"
    assert ai.last_known is not None
    assert ai.sm.last_change.new == EchoState.RETREATING
    assert ai.sm.last_change.reason == "repelled_by_light"
    assert ai.sm.last_change.old == EchoState.STALKING


def test_noise_investigation_and_no_wallhack(grid):
    ai, runtime, memory = _make_ai(grid, 2)
    _place_in_corridor(ai, x=20.5, z=9.5, yaw=math.pi / 2)
    hidden = _snap(4.65, 5.55, room="apt1a", hidden=True, crouching=True)
    ai.receive_noise(NoiseStimulus(17.5, 0.0, 9.5, 0, "corridor", 0.95, "step", time=0.05, seq=1))
    state = ai.update(0.05, 0.05, hidden, camera_forward=(0.0, 0.0, 1.0), flashlight_on_echo=False)
    assert state == "INVESTIGATING"
    assert ai.last_heard is not None
    assert ai.last_heard["x"] == pytest.approx(17.5)
    assert ai.last_known is None, "sound must not reveal the player's body or live position"
    # A very quiet noise from far away is ignored.
    ai2, _rt, _mem = _make_ai(grid, 2)
    _place_in_corridor(ai2, x=26.5, z=9.5, yaw=math.pi / 2)
    ai2.receive_noise(NoiseStimulus(4.5, 0.0, 9.5, 0, "corridor", 0.1, "crouch", time=0.05, seq=1))
    state2 = ai2.update(0.05, 0.05, hidden, camera_forward=(0.0, 0.0, 1.0), flashlight_on_echo=False)
    assert state2 == "OBSERVING"
    assert ai2.last_heard is None


def test_memory_drives_search_queue(grid):
    used = []
    hooks = {"on_memory_used": lambda kind, detail: used.append((kind, detail))}
    ai, runtime, memory = _make_ai(grid, 2, hooks)
    _place_in_corridor(ai, x=14.5, z=9.5, node=(0, 14, 9), yaw=math.pi / 2)
    laundry_cells = grid.cells_in_room("laundry")
    hide_cell = sorted(laundry_cells, key=lambda c: (c.x, c.z))[0]
    hide_node = hide_cell.node
    for i in range(3):
        memory.record_hide("laundry", hide_node, t=float(i))
    memory.record_door_use("d_laundry", "corridor", "laundry", t=4.0)
    ai.last_known = {"x": 15.5, "y": 0.0, "z": 9.5, "layer": 0, "node": (0, 15, 9), "room": "corridor", "time": 0.2}
    ai._set_state(EchoState.SEARCHING, 0.5, "test")
    assert ai.sm.state == EchoState.SEARCHING
    assert ai.goal_node == hide_node, "search should start at the remembered hiding place"
    assert ai.goal_kind == "search"
    assert ("hide", "laundry") in used
    assert len(ai.search_queue) <= 7
    # The queue never points outside the walkable grid.
    for node in ai.search_queue:
        assert node in grid.cells


def test_chapter_four_hunts_and_attacks(grid):
    attacks = []
    misses = []
    sounds = []
    hooks = {
        "on_attack": lambda health, stability: attacks.append((health, stability)),
        "on_attack_miss": lambda: misses.append(True),
        "on_sound": lambda name, pos, vol: sounds.append(name),
        "on_state_changed": lambda new, old, reason: None,
    }
    ai, runtime, memory = _make_ai(grid, 4, hooks)
    _place_in_corridor(ai, x=20.5, z=9.5, yaw=-math.pi / 2)
    player = _snap(19.75, 9.5, room="corridor")
    states = []
    for i in range(30):
        now = 0.05 + i * 0.05
        states.append(ai.update(0.05, now, player, camera_forward=(-1.0, 0.0, 0.0), flashlight_on_echo=False))
    assert "HUNTING" in states and "ATTACKING" in states
    assert len(attacks) == 1, f"expected one attack in 1.5 seconds, got {attacks}"
    assert attacks[0] == (34.0, 24.0)
    assert "echo_hit" in sounds
    assert not misses
    assert ai.attack_cooldown_until > 6.0
    # After the attack animation ECHO recovers to HUNTING.
    assert states[-1] == "HUNTING"


def test_ai_persistence_roundtrip(grid):
    ai, runtime, memory = _make_ai(grid, 3)
    _place_in_corridor(ai, x=15.5, z=9.5, node=(0, 15, 9), yaw=0.8)
    ai.last_known = {"x": 12.5, "y": 0.0, "z": 9.5, "layer": 0, "node": (0, 12, 9), "room": "corridor", "time": 2.0}
    ai.sm.force(EchoState.STALKING, "test")
    ai.time_unseen = 1.5
    data = ai.to_dict()
    runtime2 = WorldRuntime(grid)
    memory2 = EchoMemory.from_dict(memory.to_dict())
    clone = EchoAI(memory2, grid, runtime2)
    clone.configure(3)
    clone.load_dict(data, now=3.0)
    assert clone.chapter == 3
    assert clone.active is True
    assert clone.sm.state == EchoState.STALKING
    assert clone.pos == pytest.approx(ai.pos)
    assert clone.last_known["node"] == (0, 12, 9)
    assert clone.time_unseen == pytest.approx(1.5)
    player = _snap(4.65, 5.55, room="apt1a", hidden=True, crouching=True)
    state = clone.update(0.05, 3.05, player)
    assert state in {s.value for s in EchoState}
    # A save from chapter 1 loads dormant and does not spawn ECHO.
    data1 = dict(data)
    data1["chapter"] = 1
    data1["active"] = True
    clone2 = EchoAI(memory2, grid, runtime2)
    clone2.load_dict(data1, now=1.0)
    assert clone2.chapter == 1
    assert clone2.active is False
    assert clone2.sm.state == EchoState.DORMANT


def test_memory_hook_timers_exist_for_every_memory_event(grid):
    ai, _runtime, _memory = _make_ai(grid, 3)
    for attr in ("last_exploit_time", "_last_guess_time", "_last_hide_used_time",
                 "_last_route_used_time", "_last_runner_used_time"):
        assert hasattr(ai, attr), attr
        ai._memory_used("attention", "corridor", 10.0, 0.0, attr)
        assert getattr(ai, attr) == 10.0
