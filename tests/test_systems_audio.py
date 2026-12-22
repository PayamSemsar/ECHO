"""Systems tests: save integrity, dialogue, puzzles, director, audio synthesis and UI text helpers."""
from __future__ import annotations

import copy
import json
import math
import random
from pathlib import Path

import pytest

from config import Settings
from engine.audio_manager import (
    ALL_PHYSICAL,
    SOUND_VARIANTS,
    AudioManager,
    compute_spatial,
    ensure_audio_library,
    synthesize,
    wav_is_complete,
)
from engine.game_manager import ITEM_PICKUP_LINES, GameManager
from engine.input_manager import InputManager, normalize_key
from enemy.echo_ai import EchoAI
from enemy.echo_memory import EchoMemory
from enemy.state_machine import EchoState
from player.interaction import Interactable
from player.inventory import Inventory
from player.player import Player
from story.chapters import ChapterManager
from story.endings import TRUE_ENDING_REQUIRED, truth_count
from story.narrative import ARCHIVE_TERMINAL_TEXT, DOCUMENT_ORDER, ITEMS
from systems.dialogue_system import DialogueLine, DialogueSystem
from systems.event_system import DirectorConfig, EventBus, HorrorDirector
from systems.puzzle_system import ARCHIVE_CODE, ArchiveTerminal, CoreTerminal, TerminalStatus, install_fuse
from systems.save_manager import SaveError, SaveManager
from ui.hud import MEMORY_LINES, ROMAN, STATE_COLORS
from ui.screens import fmt_time
from ui.settings_menu import SettingsMenu
from ui.theme import PALETTE, wrap
from world import building_layout as L
from world.room_generator import WorldGrid, WorldRuntime


# ---------------------------------------------------------------------------
# Save manager
# ---------------------------------------------------------------------------
def _minimal_save(chapter: int = 2, playtime: float = 42.0) -> dict:
    return {
        "player": {"position": [4.65, 0.0, 5.55], "yaw": 0.0, "pitch": 0.0, "inventory": {}},
        "inventory": {"items": {"flashlight": 1}, "documents": {}, "flags": []},
        "flags": ["chapter:2"],
        "chapter": chapter,
        "playtime": playtime,
        "room_name": "Corridor",
        "truth_count": 0,
    }


def test_save_manager_roundtrip_and_checksum(tmp_path):
    sm = SaveManager(tmp_path)
    assert sm.has_slot("auto") is False
    assert sm.latest_slot() is None
    payload = sm.save("auto", _minimal_save(2, 55.0), label="Chapter 2 - Corridor")
    assert payload["meta"]["game"] == "echo_it_remembers_you"
    assert payload["meta"]["checksum"]
    meta, data = sm.load("auto")
    assert meta["label"] == "Chapter 2 - Corridor"
    assert data["chapter"] == 2
    assert data["inventory"]["items"]["flashlight"] == 1
    info = sm.slot_info("auto")
    assert info["chapter"] == 2 and info["playtime"] == pytest.approx(55.0)
    assert info["room"] == "Corridor" and info["truth"] == 0
    assert sm.latest_slot() == "auto"
    # Newer manual slot wins.
    sm.save("manual", _minimal_save(3, 70.0), label="Manual")
    assert sm.latest_slot() == "manual"
    # Files are written atomically (no temp file left behind).
    assert not (tmp_path / "auto.json.tmp").exists()
    assert sm.delete_slot("manual") is True
    assert sm.has_slot("manual") is False
    assert sm.delete_slot("manual") is True


def test_save_manager_detects_tampering_and_corruption(tmp_path):
    sm = SaveManager(tmp_path)
    sm.save("auto", _minimal_save(2, 10.0))
    path = sm.path_for("auto")
    # Tamper with the payload but keep the old checksum.
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["data"]["chapter"] = 4
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(SaveError):
        sm.load("auto")
    assert sm.slot_info("auto") is None
    assert sm.corrupt_slots() == ["auto"]
    assert sm.latest_slot() is None
    # A newer valid slot still wins even while the other slot is corrupt.
    sm.save("manual", _minimal_save(3, 20.0))
    assert sm.latest_slot() == "manual"
    assert sm.corrupt_slots() == ["auto"]
    # Truncated JSON is handled safely.
    sm.path_for("manual").write_text("{broken", encoding="utf-8")
    assert sm.latest_slot() is None
    assert sorted(sm.corrupt_slots()) == ["auto", "manual"]
    with pytest.raises(SaveError):
        sm.load("manual")
    # Missing slot and invalid data.
    with pytest.raises(SaveError):
        sm.load("nope")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"meta": {"version": 1}, "data": {}}), encoding="utf-8")
    with pytest.raises(SaveError):
        sm.load("bad")
    # Path sanitising keeps every slot inside the save directory.
    assert sm.path_for("../../etc/passwd").parent == tmp_path
    assert sm.path_for("") == tmp_path / "auto.json"


def test_save_manager_rejects_invalid_values(tmp_path):
    sm = SaveManager(tmp_path)
    data = _minimal_save(2)
    data["chapter"] = 9
    sm.save("x", data)
    with pytest.raises(SaveError):
        sm.load("x")
    data = _minimal_save(2)
    data["player"]["position"] = ["a", 0, 0]
    sm.save("y", data)
    with pytest.raises(SaveError):
        sm.load("y")


# ---------------------------------------------------------------------------
# Dialogue
# ---------------------------------------------------------------------------
def test_dialogue_queue_typewriter_and_priority():
    d = DialogueSystem(max_queue=3)
    assert d.active is None and d.visible_text() == ("", "")
    d.say("Hello there, wanderer.", speaker="ECHO", duration=2.0)
    d.say("Second line.")
    d.update(0.0)
    assert d.active is not None
    speaker, text = d.visible_text()
    assert speaker == "ECHO" and text.startswith("H")
    d.update(0.2)
    assert len(d.visible_text()[1]) > 1
    d.update(0.4)
    assert d.visible_text()[1] == "Hello there, wanderer."
    d.update(2.0)
    assert d.active is not None and d.active.text == "Second line."
    # Urgent lines replace the current low-priority line.
    d.say("low priority", priority=0)
    d.say("URGENT", style="echo", priority=2)
    d.update(0.0)
    assert d.active is not None and d.active.text == "URGENT"
    d.skip_or_finish()
    d.update(0.0)
    assert d.active is None or d.active.text != "URGENT"
    # Queue length is bounded.
    d.clear()
    for i in range(10):
        d.say(f"line {i}")
    assert len(d.queue) <= 3
    d.clear()
    d.say_many([("A", "alpha"), "beta", DialogueLine("gamma", duration=1.0)])
    assert len(d.queue) == 3
    d.clear()
    assert len(d.queue) == 0 and d.current is None


# ---------------------------------------------------------------------------
# Puzzles
# ---------------------------------------------------------------------------
def test_archive_terminal_states_and_install_fuse():
    inv = Inventory()
    terminal = ArchiveTerminal()
    assert terminal.status() == TerminalStatus.OFFLINE
    assert terminal.press_digit("2") is None
    terminal.press_digit("2")
    assert terminal.entry == ""
    assert terminal.submit() == "ignored"
    assert install_fuse(inv, terminal) == "no_fuse"
    assert terminal.status() == TerminalStatus.OFFLINE
    inv.add_item("fuse")
    assert install_fuse(inv, terminal) == "installed"
    assert terminal.powered is True and terminal.status() == TerminalStatus.LOCKED
    assert not inv.has_item("fuse")
    assert install_fuse(inv, terminal) == "already"
    # Digits are capped at four; backspace and clear work.
    for ch in "123456":
        terminal.press_digit(ch)
    assert terminal.entry == "1234"
    terminal.backspace()
    assert terminal.entry == "123"
    terminal.clear_entry()
    assert terminal.entry == ""
    for ch in "1234":
        terminal.press_digit(ch)
    assert terminal.submit() == "wrong"
    assert terminal.entry == "" and terminal.last_feedback == "wrong"
    for ch in ARCHIVE_CODE:
        terminal.press_digit(ch)
    assert terminal.entry == ARCHIVE_CODE
    assert terminal.submit() == "ok"
    assert terminal.status() == TerminalStatus.UNLOCKED and terminal.solved
    assert terminal.submit() == "ignored"
    clone = ArchiveTerminal.from_dict(terminal.to_dict())
    assert clone.status() == TerminalStatus.UNLOCKED
    assert ArchiveTerminal.from_dict(None).status() == TerminalStatus.OFFLINE


def test_core_terminal_choices_gate_truth():
    inv = Inventory()
    core = CoreTerminal()
    assert core.choices(inv) == ["purge", "merge"]
    assert core.choose("rewrite", inv) is None
    assert core.chosen is None
    assert core.choose("merge", inv) == "ending:merge"
    assert core.resolved_ending == "reflection"
    assert core.choices(inv) == []
    assert core.choose("purge", inv) is None
    core2 = CoreTerminal()
    assert core2.choose("purge", inv) == "opened:purge"
    assert core2.chosen == "purge" and core2.resolved_ending is None
    assert CoreTerminal.from_dict(core2.to_dict()).chosen == "purge"
    inv2 = Inventory()
    for doc in TRUE_ENDING_REQUIRED:
        inv2.add_document(doc, read=True)
    core3 = CoreTerminal()
    assert core3.choices(inv2) == ["purge", "merge", "rewrite"]
    assert core3.choose("rewrite", inv2) == "opened:rewrite"
    assert CoreTerminal.from_dict(None).chosen is None


# ---------------------------------------------------------------------------
# Events and director
# ---------------------------------------------------------------------------
def test_event_bus_and_once_listener():
    bus = EventBus()
    seen = []
    bus.subscribe("ping", lambda value: seen.append(value), once=True)
    bus.subscribe("ping", lambda value: seen.append(value * 10))
    bus.emit("ping", value=2)
    bus.emit("ping", value=3)
    assert seen == [2, 20, 30]
    assert len(bus.log) == 2
    bus.clear_log()
    assert bus.log == []


def test_director_emits_valid_anomaly_with_memory():
    bus = EventBus()
    received = []
    bus.subscribe("anomaly", lambda **payload: received.append(payload))
    director = HorrorDirector(bus, rng=random.Random(5), config=DirectorConfig(first_delay=0.0))
    memory = EchoMemory()
    for i in range(4):
        memory.record_room_enter("corridor", t=float(i))
        memory.record_room_enter("apt1a", t=float(i) + 0.4)
        memory.observe_look_behind("corridor", t=50.0 + i)
    memory.clock = 60.0
    snapshot = {"position": (10.0, 0.0, 9.0), "yaw": 0.3, "room_id": "corridor"}
    kinds = set()
    for _ in range(40):
        director.timer = 0.0
        payload = director.update(0.05, 3, snapshot, memory, echo_state="OBSERVING")
        if payload is not None:
            kinds.add(payload["kind"])
            assert payload["chapter"] == 3
    assert received and len(kinds) >= 2
    allowed = set(director.EVENT_WEIGHTS[3])
    assert kinds <= allowed
    # Hunting suppresses anomalies.
    director.timer = 0.0
    assert director.update(0.05, 3, snapshot, memory, echo_state="HUNTING") is None
    director.timer = 0.0
    assert director.update(0.05, 3, snapshot, memory, echo_state="ATTACKING") is None
    # Disabled director never fires; reset re-arms the timer.
    director.enabled = False
    director.timer = 0.0
    assert director.update(0.05, 3, snapshot, memory) is None
    director.enabled = True
    director.reset(3)
    assert director.timer > 0
    # Lure payload selects a real room id from memory's avoided list.
    lure = director._build_payload("lure", 3, snapshot, memory)
    assert "target_room" in lure
    if lure["target_room"]:
        assert lure["target_room"] in L.ALL_ROOM_IDS
        assert lure["used_memory"] is True
    # Payload builders stay on valid data for every anomaly kind.
    for chapter in (1, 2, 3, 4):
        for kind in director.EVENT_WEIGHTS[chapter]:
            if chapter < 2 and kind not in ("flicker", "creak", "distant_steps"):
                continue
            p = director._build_payload(kind, chapter, snapshot, memory)
            assert isinstance(p, dict)


# ---------------------------------------------------------------------------
# Audio synthesis and spatial mix
# ---------------------------------------------------------------------------
def test_all_procedural_sounds_generate_and_validate(tmp_path):
    cache = tmp_path / "audio_cache"
    written = ensure_audio_library(cache, quiet=True)
    assert set(written) == set(ALL_PHYSICAL)
    assert wav_is_complete(cache) is True
    for name in ALL_PHYSICAL:
        path = cache / f"{name}.wav"
        assert path.exists() and path.stat().st_size > 1000, name
        head = path.read_bytes()[:12]
        assert head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    # Generating again is a no-op (cache reused).
    assert ensure_audio_library(cache, quiet=True) == []
    # Logical groups contain at least one physical variant.
    for logical, variants in SOUND_VARIANTS.items():
        assert variants and all((cache / f"{v}.wav").exists() for v in variants), logical


def test_synth_samples_are_finite_and_normalised():
    for name in ("ui_select", "footstep_walk_1", "door_open_1", "echo_hit", "ambient_house_loop", "whisper_2"):
        samples = synthesize(name)
        assert samples.ndim == 1 and len(samples) > 100
        assert all(math.isfinite(float(x)) for x in samples[:2000])
        peak = float(max(abs(samples.min()), abs(samples.max())))
        assert 0.0 < peak <= 1.0001, (name, peak)


def test_compute_spatial_panning_and_falloff():
    assert compute_spatial((0, 0, 0), 0.0, None) == (1.0, 0.0)
    gain, balance = compute_spatial((0, 0, 0), 0.0, (0, 0, 0))
    assert gain == pytest.approx(1.0) and balance == pytest.approx(0.0)
    near = compute_spatial((0, 0, 0), 0.0, (0, 0, 2.0), 18.0)
    mid = compute_spatial((0, 0, 0), 0.0, (0, 0, 9.0), 18.0)
    far = compute_spatial((0, 0, 0), 0.0, (0, 0, 30.0), 18.0)
    assert 1.0 > near[0] > mid[0] > 0.0
    assert far == (0.0, 0.0)
    # Facing +z, a source to the right (+x) pans right; to the left pans left.
    _g, right = compute_spatial((0, 0, 0), 0.0, (3.0, 0, 3.0), 18.0)
    _g, left = compute_spatial((0, 0, 0), 0.0, (-3.0, 0, 3.0), 18.0)
    assert right > 0.2 and left < -0.2
    # Turning 180 degrees swaps sides.
    _g, swapped = compute_spatial((0, 0, 0), math.pi, (3.0, 0, 3.0), 18.0)
    assert swapped < -0.2


def test_audio_manager_handles_missing_audio_device(tmp_path):
    settings = Settings().normalize()
    am = AudioManager(settings, tmp_path, base=None, enabled=True, generate=False)
    assert am.available is False
    # Every playback entry point must be a harmless no-op without a device.
    am.start_ambient()
    am.set_listener((1, 2, 3), 0.5)
    am.play("ui_select")
    am.play_ui("ui_select")
    am.play("missing_sound")
    am.footsteps((1, 1, 1), "walk")
    am.footsteps((1, 1, 1), "run")
    am.footsteps((1, 1, 1), "crouch")
    am.footsteps((1, 1, 1), "land")
    am.set_loop_volume("heartbeat", 0.9)
    am.set_loop_pitch("heartbeat", 1.2)
    am.refresh_settings(settings)
    assert am.loop_targets["heartbeat"] == pytest.approx(0.9)
    am.stop_loop("heartbeat")
    am.stop_loop("missing")
    am.stop_all()
    am.shutdown()
    assert am.available is False


# ---------------------------------------------------------------------------
# Input manager
# ---------------------------------------------------------------------------
def test_input_manager_rebinding_and_validation():
    settings = Settings().normalize()
    keys = {"w": 1, "tab": 0}
    im = InputManager(keys)
    im.apply_settings(settings)
    assert im.down("forward") and not im.down("inventory")
    assert normalize_key("  W ") == "w"
    assert im.move_axes() == (0.0, 1.0)
    ok, msg = im.try_rebind(settings, "interact", "q")
    assert ok and settings.keybindings["interact"] == "q" and "Q" in msg
    assert im.key_for("interact") == "q"
    # Reserved keys, duplicates, modifiers and unknown actions are rejected.
    assert not im.try_rebind(settings, "interact", "escape")[0]
    assert not im.try_rebind(settings, "interact", "tab")[0]
    assert not im.try_rebind(settings, "interact", "f5")[0]
    assert not im.try_rebind(settings, "interact", "w")[0]
    assert not im.try_rebind(settings, "interact", "not_a_key up")[0]
    assert not im.try_rebind(settings, "fly", "g")[0]
    assert settings.keybindings["interact"] == "q"
    settings.keybindings = {}
    settings.normalize()
    assert settings.keybindings["interact"] == "e"


# ---------------------------------------------------------------------------
# UI text helpers and GameManager pure helpers
# ---------------------------------------------------------------------------
def test_ui_helpers_and_constants():
    assert wrap("one two three four", 7) == "one two\nthree\nfour"
    assert wrap("a\n\nb", 10) == "a\n\nb"
    assert fmt_time(0) == "00:00"
    assert fmt_time(125.9) == "02:05"
    assert fmt_time(-4) == "00:00"
    assert ROMAN == {1: "I", 2: "II", 3: "III", 4: "IV"}
    assert set(STATE_COLORS) == {s.value for s in EchoState}
    assert set(MEMORY_LINES) == {"attention", "hide", "route", "runner"}
    assert SettingsMenu.TABS == (("audio", "AUDIO"), ("controls", "CONTROLS"), ("graphics", "GRAPHICS"))
    for name in ("ink", "bone", "dim", "rust", "amber", "teal", "paper", "ink_dark"):
        assert name in PALETTE and len(PALETTE[name]) == 3
    assert set(ITEM_PICKUP_LINES) <= set(ITEMS)
    assert all(len(v) > 20 for v in ITEM_PICKUP_LINES.values())
    assert "2009" in ARCHIVE_TERMINAL_TEXT["prompt"] or "fire" in ARCHIVE_TERMINAL_TEXT["prompt"].lower()


def _bare_game_manager(grid):
    gm = GameManager.__new__(GameManager)
    gm.settings = Settings().normalize()
    gm.input_manager = InputManager({})
    gm.input_manager.apply_settings(gm.settings)
    gm.runtime = WorldRuntime(grid)
    gm.player = Player()
    gm.chapters = ChapterManager()
    gm.last_room_id = "apt1a"
    gm.playtime = 12.5
    gm.archive_terminal = ArchiveTerminal(powered=True, solved=True)
    gm.core_terminal = CoreTerminal()
    gm.memory = EchoMemory()
    gm.ai = EchoAI(gm.memory, grid, gm.runtime)
    gm.ai.configure(1)
    return gm


def test_prompt_texts_for_interaction_kinds():
    grid = WorldGrid()
    gm = _bare_game_manager(grid)

    def prompt(kind, ident, name, target=""):
        focus = Interactable(id=ident, kind=kind, name=name, position=(0, 0, 0), target_id=target or ident)
        return gm._prompt_for(focus)

    assert prompt("pickup", "p_flashlight", "Flashlight") == "[E]  Take Flashlight"
    assert prompt("pickup", "p_doc_wakeup", "Torn Note") == "[E]  Read Torn Note"
    assert prompt("door", "door:d_manager", "Manager's Office", "d_manager") == "[E]  Try Manager's Office"
    gm.runtime.unlock_door("d_manager")
    assert prompt("door", "door:d_manager", "Manager's Office", "d_manager") == "[E]  Open Manager's Office"
    gm.runtime.set_door_open("d_manager", True)
    assert prompt("door", "door:d_manager", "Manager's Office", "d_manager") == "[E]  Close Manager's Office"
    assert prompt("secret_panel", "door:d_secret", "Bookcase Passage", "d_secret") == "[E]  Push the Bookcase"
    gm.runtime.unlock_secret()
    assert prompt("secret_panel", "door:d_secret", "Bookcase Passage", "d_secret") == "[E]  Secret Passage"
    assert prompt("panel", "panel_install", "Electrical Panel") == "[E]  Use the Electrical Panel"
    assert prompt("archive_terminal", "archive_terminal", "Archive Terminal") == "[E]  Use the Archive Terminal"
    assert prompt("core_terminal", "core_terminal", "ECHO Core Terminal") == "[E]  Use the ECHO Core Terminal"
    assert prompt("lever", "lever_secret", "Brass Lever") == "[E]  Pull the Brass Lever"
    assert prompt("front_door", "front_door", "Front Entrance") == "[E]  Try the Front Door"
    gm.runtime.front_unlocked = True
    assert prompt("front_door", "front_door", "Front Entrance") == "[E]  Open the Front Door"
    assert prompt("flavor", "flavor_mirror_lobby", "Mirror") == "[E]  Look into the Mirror"
    assert gm._prompt_for(None) == ""


def test_restore_flags_and_save_payload_shape(tmp_path):
    grid = WorldGrid()
    gm = _bare_game_manager(grid)
    inv = gm.player.inventory
    gm.runtime.power_restored = True
    gm.runtime.secret_revealed = True
    gm.runtime.lever_used = True
    gm.runtime.front_unlocked = True
    gm.runtime.unlock_door("d_core")
    gm.runtime.unlock_door("d_vault")
    gm.runtime.unlock_door("d_manager")
    gm.runtime.extra["final_choice"] = "rewrite"
    gm.archive_terminal.solved = True
    gm._restore_flags_from_runtime()
    for flag in ("power_restored", "archive_unlocked", "core_unlocked", "vault_unlocked", "office_unlocked",
                 "secret_revealed", "lever_used", "front_unlocked", "final_choice:rewrite"):
        assert inv.has_flag(flag), flag
    # Objective moves to "leave" once purge/rewrite is chosen.
    gm.chapters.set_chapter(4)
    gm.player.inventory = inv
    gm.player.room_id = "archive"
    gm.player.layer = 1
    gm.archive_terminal = ArchiveTerminal(powered=True, solved=True)
    gm.memory.record_room_enter("archive", t=1.0)
    inv.add_item("flashlight")
    inv.add_item("core_override")
    for doc in DOCUMENT_ORDER[:4] + ("doc_incident",):
        inv.add_document(doc, read=(doc != "doc_incident"))
    data = gm._build_save()
    # The payload survives a real save/load cycle with checksum validation.
    sm = SaveManager(tmp_path)
    sm.save("auto", data, label=f"Chapter {data['chapter']} - {data['room_name']}")
    meta, loaded = sm.load("auto")
    assert loaded["chapter"] == 4
    assert loaded["room_name"] == L.ROOMS["archive"].name
    assert loaded["playtime"] == pytest.approx(12.5)
    assert loaded["runtime"]["extra"]["final_choice"] == "rewrite"
    assert loaded["runtime"]["front_unlocked"] is True
    assert loaded["runtime"]["power_restored"] is True
    assert loaded["archive_terminal"]["solved"] is True
    assert "power_restored" in loaded["flags"] and "final_choice:rewrite" in loaded["flags"]
    assert loaded["player"]["room_id"] == "archive"
    assert loaded["ai"]["chapter"] == 1 and loaded["ai"]["active"] is False
    assert loaded["truth_count"] == truth_count(inv) == 1
    assert loaded["memory"]["room_visits"]["archive"] == 1
    assert "final_choice:rewrite" in loaded["inventory"]["flags"]
    info = sm.slot_info("auto")
    assert info["truth"] == 1 and info["chapter"] == 4
