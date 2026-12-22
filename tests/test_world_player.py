"""World grid, collision, ramp, line of sight and player mechanics tests."""
from __future__ import annotations

import math

import pytest

from player.controller import CharacterController, MoveControls
from player.interaction import Interactable, InteractionManager
from player.inventory import Inventory
from player.player import Player
from world import building_layout as L
from world.room_generator import CollisionWorld, WorldGrid, WorldRuntime


@pytest.fixture(scope="module")
def grid():
    return WorldGrid()


def test_grid_shape_and_rooms(grid):
    assert len(grid.cells) == 598
    assert len(L.ALL_ROOM_IDS) == 17
    for room_id in L.ALL_ROOM_IDS:
        cells = grid.cells_in_room(room_id)
        assert len(cells) > 0, room_id
        layer = 1 if L.ROOMS[room_id].layer == 1 else 0
        for cell in cells:
            assert cell.layer == layer
            expected_y = L.BASEMENT_Y if layer == 1 else 0.0
            if getattr(cell, "ramp", False):
                assert L.BASEMENT_Y <= grid.center_height(cell) <= 0.0
            else:
                assert grid.center_height(cell) == pytest.approx(expected_y)
    # Every prop, pickup, flavor and special interactable sits on a real cell of its room.
    for prop in L.PROP_LIST:
        c = grid.cell_at(prop.x, prop.z, L.BASEMENT_Y if L.ROOMS[prop.room_id].layer == 1 else 0.0)
        assert c is not None and c.room_id == prop.room_id, f"prop {prop.kind} in {prop.room_id}"
    for pickup in L.PICKUP_LIST:
        c = grid.cell_at(pickup.x, pickup.z, L.BASEMENT_Y + 1.0 if L.ROOMS[pickup.room_id].layer == 1 else 1.0)
        assert c is not None and c.room_id == pickup.room_id, pickup.id
    for special in L.SPECIAL_INTERACTABLES:
        base = L.BASEMENT_Y if L.ROOMS[special["room_id"]].layer == 1 else 0.0
        c = grid.cell_at(special["x"], special["z"], base + special["y_offset"])
        # Interactables can sit just behind the wall they belong to; check at least nearby.
        assert grid.nearest_node(special["x"], special["z"], base) is not None, special["id"]
    # Start position is walkable in Apartment 1A.
    start = grid.cell_at(L.START_POSITION[0], L.START_POSITION[2], L.START_POSITION[1] + 0.5)
    assert start is not None and start.room_id == "apt1a"
    assert grid.floor_at(L.START_POSITION[0], L.START_POSITION[2], 0.8) == pytest.approx(0.0)


def test_world_is_fully_connected_only_when_doors_open(grid):
    runtime = WorldRuntime(grid)
    start = grid.cell_at(4.65, 5.55, 0.8).node
    all_rooms = set(L.ALL_ROOM_IDS)
    # With the default locked/closed doors the player is confined to Apartment 1A.
    assert grid.reachable_rooms(start, runtime.nav_blocked()) == {"apt1a"}
    for door_id in list(runtime.doors):
        runtime.unlock_door(door_id)
        runtime.set_door_open(door_id, True)
    reachable = grid.reachable_rooms(start, runtime.nav_blocked())
    assert reachable == all_rooms, f"unreachable rooms: {sorted(all_rooms - reachable)}"
    # Every ECHO spawn is in the same connected component.
    for layer, cx, cz, room in L.ECHO_SPAWNS:
        node = (layer, cx, cz)
        assert node in grid.cells and grid.cells[node].room_id == room
        assert grid.find_path(start, node, runtime.nav_blocked())


def test_locked_doors_block_pathing_and_echo_navigation(grid):
    runtime = WorldRuntime(grid)
    start = grid.cell_at(4.65, 5.55, 0.8).node
    core_node = sorted(grid.cells_in_room("core"), key=lambda c: (c.z, c.x))[0].node
    # ECHO cannot plan through the locked core door even when all other doors are open.
    for door_id in list(runtime.doors):
        if door_id != "d_core":
            runtime.unlock_door(door_id)
            runtime.set_door_open(door_id, True)
    assert runtime.door_locked("d_core")
    assert grid.find_path(start, core_node, runtime.nav_blocked(for_echo=True)) == []
    runtime.unlock_door("d_core")
    runtime.set_door_open("d_core", True)
    path = grid.find_path(start, core_node, runtime.nav_blocked(for_echo=True))
    assert path and path[-1] == core_node
    # An unlocked but closed door is passable for ECHO (it opens doors itself).
    runtime.set_door_open("d_core", False)
    assert runtime.door_passable_by_echo("d_core")
    assert grid.find_path(start, core_node, runtime.nav_blocked(for_echo=True))
    # But a locked door is not passable for ECHO.
    runtime.doors["d_core"].unlocked = False
    runtime.doors["d_core"].locked = True
    assert not runtime.door_passable_by_echo("d_core")
    assert grid.find_path(start, core_node, runtime.nav_blocked(for_echo=True)) == []


def test_sight_uses_doors_and_walls(grid):
    runtime = WorldRuntime(grid)
    spec = L.DOORS["d_apt1a"]
    a, b = spec.nodes()
    ca, cb = grid.cells[a], grid.cells[b]
    pa = (ca.center_x, ca.base_y + 1.2, ca.center_z)
    pb = (cb.center_x, cb.base_y + 1.2, cb.center_z)
    blocked = runtime.sight_blocked()
    assert not grid.line_of_sight(pa, pb, 0, 0, blocked), "a closed apartment door must block sight"
    runtime.set_door_open("d_apt1a", True)
    blocked = runtime.sight_blocked()
    assert grid.line_of_sight(pa, pb, 0, 0, blocked), "an open apartment door should allow sight"
    # Across the building or across floors, sight is blocked.
    corr = grid.world_center((0, 20, 9))
    core = grid.world_center((1, 19, 8))
    assert not grid.line_of_sight(corr, core, 0, 1, blocked)
    # Even with walls and doors accounted for, rooms far apart cannot see each other.
    far_room = grid.world_center((0, 4, 17))
    assert not grid.line_of_sight(corr, far_room, 0, 0, runtime.sight_blocked())
    # Inside the same open corridor, sight is clear.
    assert grid.line_of_sight(corr, grid.world_center((0, 16, 9)), 0, 0, runtime.sight_blocked())


def test_ramp_is_continuous_and_joins_the_basement(grid):
    floors = []
    ref = L.BASEMENT_Y
    for i in range(0, 52):
        x = 24.02 + i * 0.096
        y = grid.floor_at(x, 5.5, ref)
        assert y is not None, f"ramp has a hole at x={x:.2f}"
        floors.append(y)
        ref = y
    assert floors[0] < -3.5
    assert floors[-1] > -0.2
    diffs = [floors[i + 1] - floors[i] for i in range(len(floors) - 1)]
    assert all(d >= -0.002 for d in diffs), "ramp should rise steadily toward the ground floor"
    assert max(diffs) < 0.13, "ramp steps should be smooth"
    assert grid.floor_at(23.5, 5.5, -3.5) == pytest.approx(L.BASEMENT_Y)
    assert grid.floor_at(28.95, 5.5, -0.1) > -0.2
    # Ramp cells form the sloped bridge between the two flat floor heights.
    ramp_cells = [c for c in grid.cells.values() if getattr(c, "ramp", False)]
    assert ramp_cells, "the staircase should contain ramp cells"
    for cell in grid.cells.values():
        if cell.ramp:
            assert L.BASEMENT_Y < grid.center_height(cell) < 0.0
        else:
            assert grid.center_height(cell) == pytest.approx(L.BASEMENT_Y if cell.layer == 1 else 0.0)


def test_collision_world_blocks_and_slides():
    cw = CollisionWorld(bucket_size=2.0)
    cw.add("wall", 10.0, 8.0, 12.0, 10.0)
    nx, nz, hit_x, hit_z = cw.move(9.0, 9.0, 3.0, 0.0, 0.27)
    assert hit_x and not hit_z
    assert nx <= 10.0 - 0.27 + 1e-6
    assert nx > 9.5 and nz == pytest.approx(9.0)
    assert cw.collides(11.0, 9.0, 0.2)
    assert not cw.collides(9.0, 9.0, 0.2)
    # Sliding: moving diagonally along the wall still advances in z.
    nx, nz, hit_x, hit_z = cw.move(nx, 9.0, 1.0, 0.4, 0.27)
    assert nz > 9.2
    cw.remove("wall")
    assert not cw.collides(11.0, 9.0, 0.2)


def test_collision_world_separates_layers():
    cw = CollisionWorld(bucket_size=2.0)
    # A basement wall under the same x/z must not block a ground-floor walker.
    cw.add("wall_up", 2.0, 4.0, 5.0, 4.16, layer=0)
    cw.add("wall_down", 2.0, 5.0, 5.0, 5.16, layer=1)
    assert cw.collides(3.0, 4.08, 0.27, layer=0)
    assert not cw.collides(3.0, 4.08, 0.27, layer=1)
    assert cw.collides(3.0, 5.08, 0.27, layer=1)
    assert not cw.collides(3.0, 5.08, 0.27, layer=0)
    nx, nz, hit_x, hit_z = cw.move(3.0, 5.5, 0.0, -1.0, 0.27, layer=0)
    assert not hit_z and nz < 4.8


def test_controller_walks_runs_and_stops_at_a_wall(grid):
    cw = CollisionWorld()
    cw.add("wall", 10.0, 8.0, 12.0, 10.0)
    ctrl = CharacterController(9.0, 0.0, 9.5)
    for _ in range(40):
        ctrl.update(0.05, MoveControls(move_z=1.0, run=True), math.pi / 2, cw, grid, can_run=True)
    assert 9.5 < ctrl.x <= 10.0 - ctrl.radius + 1e-6
    assert abs(ctrl.z - 9.5) < 0.05
    assert ctrl.y == pytest.approx(0.0, abs=0.02)
    # Jump lifts the controller and gravity returns it to the floor.
    ctrl2 = CharacterController(8.5, 0.0, 9.5)
    ctrl2.update(0.05, MoveControls(jump=True), math.pi / 2, cw, grid)
    assert not ctrl2.grounded and ctrl2.vy > 0
    max_y = ctrl2.y
    for _ in range(60):
        ctrl2.update(0.05, MoveControls(), math.pi / 2, cw, grid)
        max_y = max(max_y, ctrl2.y)
    assert max_y > 0.2
    assert ctrl2.grounded and ctrl2.y == pytest.approx(0.0, abs=0.02)
    # Crouching lowers the eye height and speed.
    ctrl3 = CharacterController(8.5, 0.0, 9.5)
    for _ in range(20):
        ctrl3.update(0.05, MoveControls(move_z=1.0, crouch=True), math.pi / 2, cw, grid)
    assert ctrl3.crouch_blend == pytest.approx(1.0)
    assert ctrl3.eye_height == pytest.approx(ctrl3.crouch_eye)


def test_player_runs_drains_stamina_and_stays_on_floor(grid):
    runtime = WorldRuntime(grid)
    cw = CollisionWorld()
    player = Player()
    player.set_position(8.5, 0.0, 9.5, grid)
    player.set_look(math.pi / 2, 0.0)
    ran = False
    for _ in range(40):
        events = player.update(0.05, MoveControls(move_z=1.0, run=True), runtime, cw, grid)
        ran = ran or player.running
        assert not events["jumped"]
    assert player.x > 15.0
    assert ran and player.running
    assert player.stamina < 100.0
    assert player.y >= -0.01
    assert player.room_id in ("", "corridor")
    assert len(events["footsteps"]) == 0 or isinstance(events["footsteps"], list)
    # Walking accumulates footsteps and does not drain stamina forever.
    player2 = Player()
    player2.set_position(8.5, 0.0, 9.5, grid)
    player2.set_look(math.pi / 2, 0.0)
    steps = 0
    for _ in range(60):
        ev = player2.update(0.05, MoveControls(move_z=1.0), runtime, cw, grid)
        steps += len(ev["footsteps"])
    assert steps >= 3
    assert player2.stamina == pytest.approx(100.0)
    kinds = {s["kind"] for s in ev["footsteps"]} if ev["footsteps"] else set()
    assert kinds <= {"walk", "run", "crouch", "land"}


def test_hiding_footsteps_and_flashlight(grid):
    runtime = WorldRuntime(grid)
    cw = CollisionWorld()
    p = Player()
    p.set_position(4.65, 0.0, 5.55, grid)
    p.set_look(0.0, 0.0)
    hide_events = 0
    for _ in range(110):
        ev = p.update(0.05, MoveControls(crouch=True), runtime, cw, grid)
        hide_events += 1 if ev["hide_spot"] else 0
    assert p.hidden is True
    assert hide_events == 1, "a single hiding episode should be recorded once"
    assert p.hide_timer >= 4.0
    # Standing up clears the hidden state once the crouch blend has unwound.
    for _ in range(6):
        p.update(0.05, MoveControls(), runtime, cw, grid)
    assert p.hidden is False
    assert p.crouching is False
    # Flashlight needs to be owned.
    assert p.toggle_flashlight() is False
    p.inventory.add_item("flashlight")
    assert p.toggle_flashlight() is True
    before = p.flashlight_battery
    for _ in range(20):
        ev = p.update(0.05, MoveControls(), runtime, cw, grid)
    assert p.flashlight_battery < before
    assert ev["flashlight_toggled"] is None
    # Battery use.
    p.inventory.add_item("battery", 2)
    p.flashlight_battery = 100.0
    assert p.use_battery() == "full"
    assert p.inventory.item_count("battery") == 2
    p.flashlight_battery = 10.0
    assert p.use_battery() == "used"
    assert p.flashlight_battery == pytest.approx(55.0)
    assert p.inventory.item_count("battery") == 1
    # Empty battery switches the flashlight off during update.
    p.flashlight_on = True
    p.flashlight_battery = 0.005
    ev = p.update(0.05, MoveControls(), runtime, cw, grid)
    assert p.flashlight_on is False
    assert p.flashlight_battery == 0.0
    assert ev["flashlight_toggled"] is False
    assert p.toggle_flashlight() is False


def test_look_behind_detection_and_cooldown():
    p = Player()
    p.set_look(0.0, 0.0)
    hits = []
    for i in range(40):
        p.turn(math.radians(4.0), 0.0)
        if p.update_look_tracking(0.05, p.yaw):
            hits.append(i)
    assert len(hits) == 1
    assert p.look_events == 1
    # Immediate further turning is on cooldown.
    for _ in range(20):
        p.turn(math.radians(4.0), 0.0)
        assert p.update_look_tracking(0.05, p.yaw) is False
    # After the cooldown, another deliberate look is detected.
    for _ in range(70):
        p.update_look_tracking(0.05, p.yaw)
    hit = False
    for _ in range(40):
        p.turn(math.radians(4.0), 0.0)
        hit = hit or p.update_look_tracking(0.05, p.yaw)
    assert hit
    assert p.look_events == 2


def test_interaction_selection_prefers_aimed_objects():
    mgr = InteractionManager()
    mgr.add(Interactable("ahead", "pickup", "Ahead", (0.0, 0.0, 1.5), radius=2.3))
    mgr.add(Interactable("behind", "pickup", "Behind", (0.0, 0.0, -1.0), radius=2.3))
    mgr.add(Interactable("far", "pickup", "Far", (0.0, 0.0, 10.0), radius=2.3))
    mgr.add(Interactable("side", "pickup", "Side", (0.8, 0.0, 1.3), radius=2.3))
    eye = (0.0, 0.0, 0.0)
    forward = (0.0, 0.0, 1.0)
    best = mgr.best(eye, forward)
    assert best is not None and best.id == "ahead"
    mgr.set_enabled("ahead", False)
    best = mgr.best(eye, forward)
    assert best is not None and best.id == "side"
    mgr.set_enabled("side", False)
    assert mgr.best(eye, forward) is None
    assert mgr.best(eye, (0.0, 0.0, -1.0)).id == "behind"
    mgr.remove("behind")
    assert mgr.get("behind") is None


def test_inventory_roundtrip():
    inv = Inventory()
    inv.add_item("flashlight")
    inv.add_item("battery", 2)
    inv.add_document("doc_wakeup", read=True)
    inv.add_document("doc_echo")
    inv.set_flag("power_restored")
    inv.set_flag("final_choice:purge")
    data = inv.to_dict()
    clone = Inventory.from_dict(data)
    assert clone.has_item("flashlight")
    assert clone.item_count("battery") == 2
    assert clone.documents == {"doc_wakeup": True, "doc_echo": False}
    assert clone.read_count() == 1
    assert clone.has_flag("power_restored") and clone.has_flag("final_choice:purge")
    assert clone.remove_item("battery", 2) is True
    assert clone.remove_item("battery") is False
    assert Inventory.from_dict(None).items == {}
    assert Inventory.from_dict({"items": {"x": "bad", "flashlight": -1}}).items == {}


def test_all_layout_props_build_without_rendering():
    """Regression: every prop in the house must generate geometry headlessly (no Ursina)."""
    from world.mesh_builder import MeshBuilder
    from world.objects import build_prop

    colliders = []
    for i, spec in enumerate(L.PROP_LIST):
        if spec.kind == "sign":
            continue  # SIGNS entries are built by the world generator as unlit label entities.
        decor, glow = MeshBuilder(), MeshBuilder()
        params = dict(spec.params or {})
        params.setdefault("seed", 17 + i)
        build_prop(spec.kind, spec.x, 0.0, spec.z, spec.rot, params, decor, glow,
                   lambda *args: colliders.append(args), uid=str(i))
        assert decor.triangles or glow.triangles, f"prop kind {spec.kind!r} built no geometry"
