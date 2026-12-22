"""Regression tests from the audit: paths, bad data, cleanup and fallbacks."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

import config
from config import Settings
from engine.audio_manager import AudioManager, audio_backend_hint
from enemy.echo_ai import EchoAI
from enemy.echo_memory import EchoMemory
from player.player import Player
from systems.puzzle_system import ArchiveTerminal, CoreTerminal
from systems.save_manager import SaveManager
from world import lighting
from world.lighting import get_lit_shader
from world.room_generator import WorldGrid, WorldRuntime
from world.world_generator import WorldGenerator


# ---------------------------------------------------------------------------
# Paths and settings
# ---------------------------------------------------------------------------
def test_data_dir_platforms_and_override(monkeypatch, tmp_path):
    monkeypatch.setenv("ECHO_DATA_DIR", str(tmp_path / "custom"))
    assert config.default_data_dir() == tmp_path / "custom"
    monkeypatch.delenv("ECHO_DATA_DIR")

    # pathlib picks WindowsPath from os.name, so keep the POSIX Path class for this test.
    monkeypatch.setattr(config, "Path", type(tmp_path))
    monkeypatch.setattr(config.os, "name", "nt")
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert config.default_data_dir() == tmp_path / "local" / "echo_it_remembers_you"
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.delenv("APPDATA", raising=False)
    assert config.default_data_dir() == tmp_path / "home" / "AppData" / "Local" / "echo_it_remembers_you"

    monkeypatch.setattr(config.os, "name", "posix")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert config.default_data_dir() == tmp_path / "xdg" / "echo_it_remembers_you"


def test_settings_load_handles_non_object_json_and_failed_save(tmp_path):
    for raw in ("[1, 2, 3]", "null", '"text"', "42", "{broken"):
        path = tmp_path / "settings.json"
        path.write_text(raw, encoding="utf-8")
        loaded = Settings.load(path)
        assert isinstance(loaded, Settings) and loaded.fov == 72.0
    # Saving onto a directory fails cleanly and leaves no temp file behind.
    target = tmp_path / "settings_dir"
    target.mkdir()
    assert Settings().save(target) is False
    assert not (tmp_path / "settings_dir.tmp").exists()


# ---------------------------------------------------------------------------
# Damaged save data must never crash loading
# ---------------------------------------------------------------------------
def test_player_load_dict_survives_bad_values():
    grid = WorldGrid()
    player = Player()
    player.load_dict({
        "position": [4.65, 0.0, 5.55],
        "yaw": "nope",
        "pitch": None,
        "health": "bad",
        "stability": float("nan"),
        "stamina": "inf",
        "flashlight_battery": {"x": 1},
        "layer": "ground",
        "flashlight_on": "yes",
        "inventory": "not a dict",
    }, grid)
    assert (player.x, player.z) == pytest.approx((4.65, 5.55))
    assert player.yaw == 0.0 and player.pitch == 0.0
    assert player.health == 100.0 and player.stability == 100.0
    assert player.stamina == 100.0 and player.flashlight_battery == 100.0
    assert player.layer == 0 and player.flashlight_on is False
    assert player.inventory.items == {}


def test_ai_and_terminals_load_bad_values():
    grid = WorldGrid()
    runtime = WorldRuntime(grid)
    ai = EchoAI(EchoMemory(), grid, runtime)
    ai.configure(3)
    ai.load_dict({
        "chapter": "x",
        "active": True,
        "layer": "y",
        "pos": "nope",
        "yaw": "z",
        "node": [1, "bad", 2],
        "last_known": {"node": [1, "x", 2]},
        "last_heard": {"node": "bad"},
        "time_unseen": "q",
        "observe_timer": "w",
        "attack_cooldown_until": None,
        "last_exploit_time": "bad",
    })
    assert ai.chapter == 1 and ai.active is False
    assert ai.pos == [0.0, 0.0, 0.0] and ai.yaw == 0.0
    assert ai.layer == 0 and ai.node is None
    assert ai.time_unseen == 999.0 and ai.observe_timer == pytest.approx(0.6)

    term = ArchiveTerminal.from_dict({"powered": True, "attempts": "many", "entry": "ab"})
    assert term.attempts == 0 and term.entry == ""
    assert term.status().value == "locked"
    core = CoreTerminal.from_dict({"chosen": "bogus", "resolved_ending": 5})
    assert core.chosen is None and core.resolved_ending is None
    core = CoreTerminal.from_dict({"chosen": "purge"})
    assert core.chosen == "purge"


def test_save_manager_failed_save_cleans_temp_file(tmp_path):
    sm = SaveManager(tmp_path)
    (tmp_path / "manual.json").mkdir()
    with pytest.raises(OSError):
        sm.save("manual", {"chapter": 1})
    assert not (tmp_path / "manual.json.tmp").exists()


# ---------------------------------------------------------------------------
# Audio fallback message
# ---------------------------------------------------------------------------
def test_audio_backend_hint_is_plain_and_actionable():
    hint = audio_backend_hint("device missing")
    assert "libopenal1" in hint and "device missing" in hint
    assert "libopenal1" in audio_backend_hint()
    # Without a backend the manager stays silent and reports unavailable.
    am = AudioManager(Settings().normalize(), "/tmp/echo_audit_cache_unused", base=None, enabled=True, generate=False)
    assert am.available is False
    am.play("ui_select")
    am.shutdown()


# ---------------------------------------------------------------------------
# Graphics fallback and entity cleanup
# ---------------------------------------------------------------------------
class _FakeLighting:
    def __init__(self) -> None:
        self.lit_entities = []
        self.fixture_entities = {"l_tmp": object()}

    def unregister_entity(self, entity) -> None:
        if entity in self.lit_entities:
            self.lit_entities.remove(entity)

    def clear_fixtures(self) -> None:
        self.fixture_entities.clear()


def test_world_destroy_frees_entities_and_fixtures(monkeypatch):
    destroyed = []

    def fake_destroy(entity):
        destroyed.append(entity)

    monkeypatch.setitem(sys.modules, "ursina", types.SimpleNamespace(destroy=fake_destroy))
    grid = WorldGrid()
    runtime = WorldRuntime(grid)
    fake_lighting = _FakeLighting()
    gen = WorldGenerator(grid, runtime, Settings().normalize(), fake_lighting)
    e1, e2 = object(), object()
    gen.entities = [e1, e2]
    gen._unlit_entities = [e2]
    fake_lighting.lit_entities = [e1, e2]
    gen.destroy()
    assert destroyed == [e1, e2]
    assert gen.entities == [] and gen._unlit_entities == []
    assert fake_lighting.lit_entities == [] and fake_lighting.fixture_entities == {}
    # Updates after destroy are harmless no-ops.
    gen.update(0.1, 1.0)


def test_lit_shader_falls_back_to_unlit_when_build_fails(monkeypatch, capsys):
    class _BrokenShader:
        GLSL = 1

        def __init__(self, **kwargs):
            raise RuntimeError("GLSL not supported on this driver")

    fake_ursina = types.SimpleNamespace(
        Vec2=object, Vec3=object, Vec4=object, color=object,
    )
    fake_shader_mod = types.SimpleNamespace(Shader=_BrokenShader)
    monkeypatch.setitem(sys.modules, "ursina", fake_ursina)
    monkeypatch.setitem(sys.modules, "ursina.shader", fake_shader_mod)
    sentinel = object()
    monkeypatch.setattr(lighting, "_SHADER_CACHE", {})
    monkeypatch.setattr(lighting, "get_unlit_shader", lambda: sentinel)
    assert get_lit_shader() is sentinel
    out = capsys.readouterr().out
    assert "[graphics]" in out and "unlit" in out.lower()
    # The fallback is cached and returned again without rebuilding.
    assert get_lit_shader() is sentinel
    lighting.clear_shader_cache()
    assert lighting._SHADER_CACHE == {}
