"""Pure tests: config, story rules, ECHO memory and state machine."""
from __future__ import annotations

import math

import pytest

from config import DEFAULT_KEYBINDINGS, GRAPHICS_QUALITY, RESERVED_KEYS, RESOLUTIONS, Settings
from enemy.echo_memory import EchoMemory
from enemy.state_machine import ALLOWED_TRANSITIONS, EchoState, EchoStateMachine
from player.inventory import Inventory
from story.chapters import CHAPTERS, ChapterManager, objective_for
from story.endings import (
    ENDING_DAYBREAK_FULL,
    ENDING_DAYBREAK_PARTIAL,
    ENDING_REFLECTION,
    ENDING_RELEASE,
    ENDINGS,
    TRUE_ENDING_REQUIRED,
    available_choices,
    resolve_ending,
    truth_count,
    truth_ready,
)
from story.narrative import DOCUMENTS, DOCUMENT_ORDER, ITEMS, ITEM_ORDER, TRUTH_DOC_IDS


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def test_settings_defaults_and_presets():
    s = Settings().normalize()
    assert s.graphics_quality in GRAPHICS_QUALITY
    assert set(s.keybindings) == set(DEFAULT_KEYBINDINGS)
    assert s.quality["point_lights"] >= 2
    q = [GRAPHICS_QUALITY[k] for k in ("low", "medium", "high")]
    assert q[0]["point_lights"] <= q[1]["point_lights"] <= q[2]["point_lights"]
    assert q[0]["particles"] <= q[1]["particles"] <= q[2]["particles"]
    assert q[0]["fog_end"] <= q[1]["fog_end"] <= q[2]["fog_end"]


def test_settings_normalize_rejects_bad_values():
    s = Settings.from_dict({
        "master_volume": "loud", "music_volume": 5, "sfx_volume": -2,
        "mouse_sensitivity": float("nan"), "fov": 500, "graphics_quality": "ultra",
        "resolution": ["bad", 720], "keybindings": {"forward": "  ", "jump": "LEFT SHIFT", "run": "left shift"},
        "invert_y": 0,
    })
    assert 0.0 <= s.master_volume <= 1.0 and 0.0 <= s.music_volume <= 1.0 and 0.0 <= s.sfx_volume <= 1.0
    assert 5.0 <= s.mouse_sensitivity <= 140.0
    assert s.fov == 100.0
    assert s.graphics_quality == "medium"
    assert s.resolution == [1280, 720]
    assert s.keybindings["forward"] == "w"
    # Duplicate bindings are repaired: jump and run cannot share "left shift".
    assert s.keybindings["jump"] != s.keybindings["run"]
    assert RESERVED_KEYS == {"escape", "tab", "f5"}
    assert (1024, 576) in RESOLUTIONS


def test_settings_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings()
    s.master_volume = 0.42
    s.fov = 85.0
    s.graphics_quality = "high"
    s.resolution = [1600, 900]
    s.invert_y = True
    s.keybindings["interact"] = "q"
    assert s.save(path) is True
    loaded = Settings.load(path)
    assert loaded.master_volume == pytest.approx(0.42)
    assert loaded.fov == pytest.approx(85.0)
    assert loaded.graphics_quality == "high"
    assert loaded.resolution == [1600, 900]
    assert loaded.invert_y is True
    assert loaded.keybindings["interact"] == "q"
    # Corrupt settings fall back to defaults instead of raising.
    path.write_text("{not json", encoding="utf-8")
    fallback = Settings.load(path)
    assert isinstance(fallback, Settings)
    assert fallback.fov == 72.0


# ---------------------------------------------------------------------------
# Story / chapters / endings
# ---------------------------------------------------------------------------
def test_chapters_and_transitions():
    cm = ChapterManager()
    assert cm.chapter == 1
    assert cm.check_transition("enter_room", "apt1a", 0) is None
    assert cm.check_transition("enter_room", "corridor", 0) == 2
    assert cm.chapter == 2
    assert cm.check_transition("enter_room", "laundry", 0) is None
    assert cm.check_transition("enter_room", "stairtop", 0) is None
    assert cm.check_transition("enter_room", "underpass", 1) == 3
    assert cm.chapter == 3
    assert cm.check_transition("enter_room", "archive", 1) is None
    assert cm.check_transition("enter_room", "core", 1) == 4
    assert cm.chapter == 4
    # One-way progression: no further transitions.
    assert cm.check_transition("enter_room", "corridor", 0) is None
    assert cm.info().title == "THE TRUTH"
    assert set(CHAPTERS) == {1, 2, 3, 4}


def test_objectives_follow_story_state():
    inv = Inventory()
    assert "1A" in objective_for(1, set(), inv)["title"]

    inv.add_item("office_key")
    obj = objective_for(2, set(), inv)
    assert "manager" in obj["text"].lower()
    inv.set_flag("office_unlocked")
    assert "STAIRS" in objective_for(2, set(inv.flags), inv)["title"]
    inv.remove_item("office_key")

    inv = Inventory()
    assert "FUSE" in objective_for(3, set(), inv)["text"].upper()
    inv.add_item("fuse")
    assert "Install" in objective_for(3, set(), inv)["text"]
    inv.set_flag("power_restored")
    assert "archive terminal" in objective_for(3, set(inv.flags), inv)["text"].lower()
    inv.set_flag("archive_unlocked")
    inv.add_item("core_override")
    assert "steel door" in objective_for(3, set(inv.flags), inv)["text"].lower()
    inv.set_flag("core_unlocked")
    assert "core" in objective_for(3, set(inv.flags), inv)["title"].lower()

    assert "Decide" in objective_for(4, set(), Inventory())["text"]
    assert "front entrance" in objective_for(4, {"final_choice:purge"}, Inventory())["text"]
    assert "front entrance" in objective_for(4, {"final_choice:release"}, Inventory())["text"]


def test_endings_rules():
    inv = Inventory()
    assert resolve_ending("purge", False, inv) is None
    assert resolve_ending("purge", True, inv) is ENDING_DAYBREAK_PARTIAL
    assert available_choices(inv) == ["purge", "merge"]
    assert resolve_ending("merge", False, inv) is ENDING_REFLECTION
    assert resolve_ending("rewrite", True, inv) is None
    for doc in ("doc_incident", "doc_cycle", "doc_letter"):
        inv.add_document(doc, read=True)
    assert not truth_ready(inv)
    assert available_choices(inv) == ["purge", "merge"]
    # Requirement list is the single source of truth.
    for doc in TRUE_ENDING_REQUIRED:
        inv.add_document(doc, read=True)
    assert truth_ready(inv)
    assert "rewrite" in available_choices(inv)
    assert truth_count(inv) == len(set(TRUE_ENDING_REQUIRED))
    assert resolve_ending("rewrite", False, inv) is None
    assert resolve_ending("rewrite", True, inv) is ENDING_RELEASE
    # The remaining truth document upgrades the purge ending to its full form.
    extra = [d for d in TRUTH_DOC_IDS if d not in inv.documents]
    assert extra
    inv.add_document(extra[0], read=True)
    assert truth_count(inv) == 5
    assert resolve_ending("purge", True, inv) is ENDING_DAYBREAK_FULL
    assert resolve_ending("unknown", True, inv) is None
    assert set(ENDINGS) == {"daybreak_full", "daybreak_partial", "reflection", "release"}


def test_narrative_content_is_complete():
    assert len(DOCUMENT_ORDER) == 10
    assert len(TRUTH_DOC_IDS) == 5
    assert set(DOCUMENT_ORDER) == set(DOCUMENTS)
    for doc in DOCUMENTS.values():
        assert doc.title and doc.category and len(doc.body) > 80
        assert doc.truth == (doc.id in TRUTH_DOC_IDS)
    assert set(ITEM_ORDER) == set(ITEMS)
    for item in ITEMS.values():
        assert item.name and item.description and item.glyph
    assert ITEMS["battery"].consumable


# ---------------------------------------------------------------------------
# ECHO memory
# ---------------------------------------------------------------------------
def test_memory_remembers_hides_and_rooms():
    m = EchoMemory()
    cell_a = (0, 20, 4)
    cell_b = (0, 21, 5)
    for i in range(3):
        m.record_hide("laundry", cell_a, t=float(i))
    m.record_hide("laundry", cell_b, t=3.0)
    m.record_hide("storage", (0, 10, 12), t=4.0)
    rooms = m.favorite_hide_rooms(2)
    assert rooms[0] == ("laundry", 4)
    top_cells = m.favorite_hide_cells(4)
    counts = {(room, cell): count for room, cell, count in top_cells}
    assert counts[("laundry", cell_a)] == 3
    assert counts[("laundry", cell_b)] == 1
    assert counts[("storage", (0, 10, 12))] == 1
    # The most recently used hiding place is offered first (ECHO checks it first).
    assert top_cells[0] == ("storage", (0, 10, 12), 1)
    prof = m.profile()
    assert prof["hide_events"] == 5
    assert prof["hide_rooms"][0] == {"room": "laundry", "count": 4}
    for i in range(5):
        m.record_room_enter("apt1a", t=10.0 + i)
        m.record_room_enter("corridor", t=10.5 + i)
    assert m.favorite_rooms(2)[0][0] in ("apt1a", "corridor")
    assert "corridor" in m.predicted_next_rooms("apt1a", 3)


def test_memory_look_behind_and_runner_profile():
    m = EchoMemory()
    for i in range(8):
        m.observe_look_behind("corridor", t=100.0 + i * 6.0)
    m.clock = 150.0
    assert m.profile()["looks_behind"] == 8
    assert m.look_behind_rate() > 0.1
    assert m.is_looker()
    for _ in range(20):
        m.observe_movement("run", 0.5)
    for _ in range(8):
        m.observe_movement("walk", 0.5)
    m.observe_movement("crouch", 4.0)
    assert m.profile()["run_ratio"] > 0.3
    assert m.is_runner()
    # Round trip.
    clone = EchoMemory.from_dict(m.to_dict())
    assert clone.looks_behind == m.looks_behind
    assert clone.hide_rooms == m.hide_rooms
    assert clone.room_visits == m.room_visits
    assert clone.run_time == pytest.approx(m.run_time)
    assert clone.profile()["run_ratio"] == pytest.approx(m.profile()["run_ratio"])
    # Garbage input never crashes.
    empty = EchoMemory.from_dict({"room_visits": "bad", "hide_rooms": None, "looks_behind": "x"})
    assert empty.looks_behind == 0


def test_memory_prefers_escape_routes_and_avoids():
    m = EchoMemory()
    m.record_room_enter("corridor", t=0.0)
    m.record_door_use("d_apt101", "corridor", "apt101", t=1.0)
    m.record_room_enter("apt101", t=1.2)
    m.record_door_use("d_apt101", "apt101", "corridor", t=2.0, fleeing=True)
    m.record_room_enter("corridor", t=2.1)
    m.record_door_use("d_laundry", "corridor", "laundry", t=3.0, fleeing=True)
    m.record_room_enter("laundry", t=3.1)
    m.clock = 10.0
    assert m.favorite_door("corridor") in ("d_apt101", "d_laundry")
    route = m.favorite_route()
    assert route is None or (isinstance(route, tuple) and len(route) == 3)
    # A room that was only ever passed through once can show up as less visited.
    assert isinstance(m.avoided_rooms(limit=3), list)


# ---------------------------------------------------------------------------
# ECHO state machine
# ---------------------------------------------------------------------------
def test_state_machine_transitions():
    sm = EchoStateMachine()
    assert sm.state == EchoState.DORMANT
    assert sm.change(EchoState.OBSERVING, "test") is True
    assert sm.state == EchoState.OBSERVING
    assert sm.change(EchoState.ATTACKING, "illegal") is False
    assert sm.change(EchoState.HUNTING, "illegal") is False
    assert sm.state == EchoState.OBSERVING
    assert sm.change(EchoState.DORMANT, "calm") is True
    assert sm.change(EchoState.SEARCHING, "illegal from dormant") is False
    assert sm.state == EchoState.DORMANT
    sm.force(EchoState.OBSERVING, "test")
    # Forced changes always work, for e.g. loading a save.
    sm.force(EchoState.HUNTING, "debug")
    assert sm.state == EchoState.HUNTING
    assert EchoState.ATTACKING in ALLOWED_TRANSITIONS[EchoState.HUNTING]
    assert EchoState.HUNTING in ALLOWED_TRANSITIONS[EchoState.ATTACKING]
    for state in EchoState:
        assert state in ALLOWED_TRANSITIONS
        assert len(ALLOWED_TRANSITIONS[state]) >= 1
    assert sm.history
    assert len(sm.state.value) > 0 and math.isfinite(sm.time_in_state)
