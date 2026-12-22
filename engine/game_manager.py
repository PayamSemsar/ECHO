"""Top-level game manager: scene lifecycle, input dispatch, ECHO integration, saves and endings.

This module imports Ursina lazily so the rules-heavy helpers remain importable in headless tests.
"""
from __future__ import annotations

import math
import random
import traceback

import config
from config import ensure_directories
from engine.audio_manager import AudioManager, audio_backend_hint
from engine.input_manager import InputManager
from enemy.echo_ai import EchoAI
from enemy.echo_entity import EchoEntity
from enemy.echo_memory import EchoMemory
from enemy.perception import NoiseStimulus
from player.camera_rig import CameraRig
from player.controller import MoveControls
from player.player import Player
from story.chapters import CHAPTERS, ChapterManager, objective_for
from story.endings import dominant_pattern_phrase, resolve_ending, truth_count
from story.narrative import (
    ARCHIVE_TERMINAL_TEXT,
    DOCUMENTS,
    DOCUMENT_ORDER,
    INTERACTION_MESSAGES as MSG,
    STORY_LINES,
)
from systems.dialogue_system import DialogueSystem
from systems.event_system import EventBus, HorrorDirector
from systems.puzzle_system import ArchiveTerminal, CoreTerminal, install_fuse
from systems.save_manager import SaveManager, SaveError
from ui.hud import HUD, ROMAN, dialogue_visible
from ui.main_menu import MainMenu
from ui.pause_menu import PauseMenu
from ui.screens import (
    CoreTerminalScreen,
    DocumentScreen,
    EndingScreen,
    GameOverScreen,
    InventoryScreen,
    LoadingScreen,
    TerminalScreen,
    fmt_time,
)
from ui.settings_menu import SettingsMenu
from world import building_layout as L
from world.lighting import LightingManager
from world.room_generator import WorldGrid, WorldRuntime
from world.world_generator import WorldGenerator

ITEM_PICKUP_LINES = {
    "flashlight": "A rubber torch. The battery gauge holds at full.",
    "office_key": "A brass key stamped MANAGER. The office is off the corridor.",
    "fuse": "A 30A fuse in a paper sleeve. The electrical panel is missing one.",
    "vault_key": "A cold steel key tagged VAULT - ORIGINALS ONLY.",
    "battery": "A spare D-cell. Use it from the inventory if the torch runs low.",
}

FLAVOR_LINES = {
    "lobby": STORY_LINES["lobby_mirror"][0][1],
    "apt1a": "Your reflection arrives half a second late. It looks tired.",
    "apt101": "The woman in the glass has your face. You do not remember borrowing it.",
    "apt102": "For a moment the reflection is not standing where you are.",
}

STATE_PRESENCE = {
    "DORMANT": 0.0,
    "OBSERVING": 0.22,
    "INVESTIGATING": 0.35,
    "SEARCHING": 0.45,
    "STALKING": 0.65,
    "HUNTING": 0.9,
    "ATTACKING": 1.0,
    "RETREATING": 0.2,
}


class GameManager:
    def __init__(self, app, settings, args=None) -> None:
        self.app = app
        self.settings = settings
        self.args = args
        ensure_directories()
        self.save_manager = SaveManager(config.SAVE_DIR)
        self.input_manager = InputManager({})
        self.input_manager.apply_settings(settings)
        no_audio = bool(self._arg("no_audio", False))
        self.audio = AudioManager(
            settings,
            config.AUDIO_CACHE_DIR,
            base=getattr(app, "base", None) or app,
            enabled=not no_audio,
            generate=not no_audio,
        )
        if self._arg("mute", False) or no_audio:
            self.audio.enabled = False
        self.audio.refresh_settings(settings)
        if self.audio.enabled and not self.audio.available:
            print("[audio] No sound will play this run. " + audio_backend_hint(self.audio.error))
        self.bus = EventBus()
        self.director = HorrorDirector(self.bus, rng=random.Random(2009))
        self._random = random.Random(1979)
        self._subscribe_events()

        # Menu / UI
        self.menu = None
        self.pause_menu = None
        self.settings_menu = None
        self.settings_return = ""
        self.loading = None
        self.overlay_screen = None
        self.overlay_kind = ""
        self.result_screen = None
        self.hud = None
        self._pending_doc_id = None

        # Gameplay session
        self.world = None
        self.grid = None
        self.runtime = None
        self.lighting = None
        self.collision = None
        self.interaction = None
        self.player = None
        self.memory = None
        self.ai = None
        self.rig = None
        self.entity = None
        self.archive_terminal = None
        self.core_terminal = None
        self.dialogue = None
        self.chapters = ChapterManager()
        self.playtime = 0.0
        self.last_room_id = ""
        self.focus = None

        # Menu backdrop
        self._menu_gen = None
        self._menu_lighting = None
        self._menu_echo = None
        self._menu_player = None
        self._menu_clock = 0.0

        # Runtime bookkeeping
        self.mode = "boot"
        self._real_time = 0.0
        self._pending_action = None
        self._loading_delay = 0.0
        self._jump_requested = False
        self._autosave_timer = 0.0
        self._mouse_just_locked = False
        self._step_queue: list[tuple[float, str, tuple[float, float, float], float, float]] = []
        self._noise_seq = 0
        self._memory_line_times: dict[str, float] = {}
        self._flags_dialogue: set[str] = set()

    def _arg(self, name: str, default=None):
        if self.args is None:
            return default
        if isinstance(self.args, dict):
            return self.args.get(name, default)
        return getattr(self.args, name, default)

    # ==================================================================
    # Startup and scene lifecycle
    # ==================================================================
    def start(self) -> None:
        from ursina import held_keys
        self.input_manager.held_keys = held_keys
        self._show_main_menu()

    def _set_mouse(self, capture: bool) -> None:
        try:
            from ursina import mouse
            mouse.locked = bool(capture)
            mouse.visible = not capture
            if capture:
                mouse.velocity = (0, 0)
        except Exception:
            pass
        self._mouse_just_locked = bool(capture)

    def _show_loading(self, message: str) -> None:
        if self.loading is not None:
            self.loading.close()
        self.loading = LoadingScreen(message, audio=self.audio)
        self._loading_delay = 0.0

    def _close_loading(self) -> None:
        if self.loading is not None:
            self.loading.close()
            self.loading = None

    def _menu_callbacks(self) -> dict:
        return {
            "new": self._request_new_game,
            "continue": self._request_continue,
            "settings": lambda: self._open_settings("menu"),
            "quit": self._quit,
        }

    def _show_main_menu(self, error: str = "") -> None:
        from ursina import application
        if self.menu is not None:
            self.menu.close()
            self.menu = None
        self._close_pause()
        self._destroy_overlay_only()
        if self.settings_menu is not None:
            self.settings_menu.close()
            self.settings_menu = None
        if self.result_screen is not None:
            self.result_screen.close()
            self.result_screen = None
        self._close_loading()
        self._destroy_game()
        self.mode = "menu"
        self._set_mouse(False)
        if self._menu_gen is None:
            self._build_menu_scene()
        try:
            application.base.win.setClearColor((0.0, 0.0, 0.0, 1.0))
        except Exception:
            pass
        slot = None
        try:
            slot = self.save_manager.latest_slot()
        except Exception:
            slot = None
        save_info = self.save_manager.slot_info(slot) if slot else None
        save_error = error
        if not save_error and save_info is None:
            try:
                if self.save_manager.corrupt_slots():
                    save_error = "Saved records were unreadable and have been ignored."
            except Exception:
                pass
        self.menu = MainMenu(self._menu_callbacks(), save_info, save_error, audio=self.audio)

    def _build_menu_scene(self) -> None:
        """A live diorama of the corridor with ECHO waiting in it, used behind the title menu."""
        try:
            from ursina import camera, color
            from world.lighting import get_unlit_shader
            unlit_with_fog_shader = get_unlit_shader()
            grid = WorldGrid()
            runtime = WorldRuntime(grid)
            lighting = LightingManager(runtime, self.settings)
            world = WorldGenerator(grid, runtime, self.settings, lighting)
            world.build()
            entity = EchoEntity(lighting.lit_shader, unlit_with_fog_shader, color)
            lighting.register_entity(entity.body)
            lighting.register_entity(entity.mask)
            entity.set_pose_for_menu((17.0, 0.0, 9.0), 90.0)
            self._menu_gen = world
            self._menu_lighting = lighting
            self._menu_echo = entity
            self._menu_player = Player(27.4, 0.0, 9.0)
            self._menu_player.flashlight_on = False
            self._menu_clock = 0.0
            camera.fov = 62.0
            camera.position = (27.4, 1.63, 9.0)
            camera.rotation_x = -1.0
            camera.rotation_y = -90.0
            camera.rotation_z = 0.0
        except Exception as exc:
            print(f"[menu backdrop] 3D backdrop unavailable: {exc}")
            traceback.print_exc(limit=2)
            self._destroy_menu_scene()

    def _destroy_menu_scene(self) -> None:
        try:
            if self._menu_echo is not None:
                self._menu_echo.destroy()
        except Exception:
            pass
        try:
            if self._menu_gen is not None:
                self._menu_gen.destroy()
        except Exception:
            pass
        self._menu_gen = None
        self._menu_lighting = None
        self._menu_echo = None
        self._menu_player = None

    def _update_menu_scene(self, dt: float) -> None:
        if self._menu_lighting is None or self._menu_gen is None or self._menu_player is None:
            return
        try:
            from ursina import camera
            self._menu_clock += dt
            now = self._menu_clock
            yaw = -math.pi / 2 + math.sin(now * 0.16) * 0.055
            pitch = -0.025 + math.sin(now * 0.11) * 0.012
            x = 27.35 + math.sin(now * 0.11) * 0.22
            z = 9.0 + math.sin(now * 0.17) * 0.24
            y = 1.63 + math.sin(now * 0.23) * 0.025
            camera.position = (x, y, z)
            camera.rotation_y = math.degrees(yaw)
            camera.rotation_x = math.degrees(pitch)
            camera.rotation_z = 0.0
            self._menu_player.yaw = yaw
            self._menu_player.pitch = pitch
            fwd = (math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch))
            self._menu_gen.update(dt, now)
            self._menu_lighting.update(dt, now, (x, y, z), fwd, self._menu_player, 2, 0)
        except Exception as exc:
            print(f"[menu backdrop] update failed: {exc}")
            self._menu_lighting = None

    def _destroy_game(self) -> None:
        self._destroy_overlay_only()
        self._close_pause()
        if self.hud is not None:
            self.hud.close()
            self.hud = None
        if self.settings_menu is None and self.pause_menu is None:
            pass
        try:
            if self.entity is not None:
                self.entity.destroy()
        except Exception:
            pass
        try:
            if self.world is not None:
                self.world.destroy()
        except Exception:
            pass
        try:
            self.audio.stop_all()
        except Exception:
            pass
        self.world = None
        self.grid = None
        self.runtime = None
        self.lighting = None
        self.collision = None
        self.interaction = None
        self.player = None
        self.memory = None
        self.ai = None
        self.rig = None
        self.entity = None
        self.archive_terminal = None
        self.core_terminal = None
        self.dialogue = None
        self.focus = None
        self.last_room_id = ""
        self._pending_doc_id = None
        self._step_queue = []
        self._jump_requested = False
        self._autosave_timer = 0.0

    # ==================================================================
    # New game and loading
    # ==================================================================
    def _request_new_game(self) -> None:
        if self.mode != "menu":
            return
        if self.menu is not None:
            self.menu.close()
            self.menu = None
        self.mode = "loading"
        self._set_mouse(False)
        self._show_loading("Reconstructing Halden House")
        self._pending_action = ("new", self._arg("chapter", None))

    def _request_continue(self) -> None:
        if self.mode != "menu":
            return
        try:
            slot = self.save_manager.latest_slot()
        except Exception:
            slot = None
        if slot is None:
            self._show_main_menu(error="No readable save was found.")
            return
        self._request_load(slot)

    def _request_load(self, slot: str) -> None:
        self._destroy_overlay_only()
        self._close_pause()
        if self.settings_menu is not None:
            self.settings_menu.close()
            self.settings_menu = None
        self.mode = "loading"
        self._set_mouse(False)
        self._show_loading("Restoring the record")
        self._pending_action = ("load", slot)

    def _loading_failed(self, message: str) -> None:
        self._close_loading()
        self._show_main_menu(error=message)

    def _create_session(self) -> None:
        """Build a fresh playable house and attach all gameplay systems."""
        from ursina import color
        from world.lighting import get_unlit_shader
        unlit_with_fog_shader = get_unlit_shader()
        self._destroy_overlay_only()
        self._close_pause()
        if self.hud is not None:
            self.hud.close()
            self.hud = None
        try:
            self.audio.stop_all()
        except Exception:
            pass
        self.grid = WorldGrid()
        self.runtime = WorldRuntime(self.grid)
        self.lighting = LightingManager(self.runtime, self.settings)
        self.world = WorldGenerator(self.grid, self.runtime, self.settings, self.lighting)
        self.world.build()
        self.collision = self.world.collision
        self.interaction = self.world.interaction
        self.player = Player(*L.START_POSITION)
        self.player.set_position(L.START_POSITION[0], L.START_POSITION[1], L.START_POSITION[2], self.grid)
        self.player.set_look(L.START_YAW, L.START_PITCH)
        self.memory = EchoMemory()
        self.ai = EchoAI(self.memory, self.grid, self.runtime, hooks=self._ai_hooks())
        self.archive_terminal = ArchiveTerminal()
        self.core_terminal = CoreTerminal()
        self.dialogue = DialogueSystem()
        self.chapters.reset()
        self.director.reset(1)
        self.director.enabled = True
        self.rig = CameraRig(self.settings)
        self.hud = HUD(audio=self.audio)
        self.entity = EchoEntity(self.lighting.lit_shader, unlit_with_fog_shader, color)
        self.lighting.register_entity(self.entity.body)
        self.lighting.register_entity(self.entity.mask)
        self.entity.set_visible(False)
        self.focus = None
        self._pending_doc_id = None
        self._step_queue = []
        self._noise_seq = 0
        self._memory_line_times = {}
        self._flags_dialogue = set()
        self._jump_requested = False
        self._autosave_timer = 0.0
        self.audio.start_ambient()

    def _begin_new_game(self, chapter_arg=None) -> None:
        self._close_loading()
        if self.menu is not None:
            self.menu.close()
            self.menu = None
        self._destroy_menu_scene()
        self._destroy_game()
        self.playtime = 0.0
        self._create_session()
        chapter = 1
        try:
            if chapter_arg is not None:
                chapter = max(1, min(4, int(chapter_arg)))
        except Exception:
            chapter = 1
        self.chapters.set_chapter(chapter)
        snap = self.player.snapshot(self.grid)
        self.player.room_id = snap.room_id
        self.player.layer = snap.layer
        self.last_room_id = snap.room_id or "apt1a"
        self.memory.record_room_enter(self.last_room_id)
        self.director.reset(chapter)
        self.director.enabled = True
        self.mode = "playing"
        self._set_mouse(True)
        self.rig.snap(self.player, self.memory.clock)
        if chapter <= 1:
            info = self.chapters.info()
            self.hud.show_chapter_card(info)
            for line in info.intro_lines:
                self.dialogue.say(line)
            self._autosave_timer = 0.0
            self._save_game("auto", silent=True)
        else:
            self._on_chapter_started(chapter, initial=True)
        self.audio.play_ui("ui_select", volume=0.4)

    def _begin_load(self, slot: str) -> None:
        _meta, data = self.save_manager.load(slot)  # raises SaveError before anything is destroyed
        self._close_loading()
        if self.menu is not None:
            self.menu.close()
            self.menu = None
        self._destroy_menu_scene()
        self._destroy_game()
        self._create_session()
        chapter = max(1, min(4, int(data.get("chapter", 1))))
        self.chapters.set_chapter(chapter)
        self.player.load_dict(data.get("player", {}), self.grid)
        inv = self.player.inventory
        flags = data.get("flags", [])
        if isinstance(flags, (list, tuple)):
            for flag in flags:
                inv.set_flag(str(flag))
        runtime_data = data.get("runtime") if isinstance(data.get("runtime"), dict) else {}
        self.runtime.load_dict(runtime_data)
        extra = runtime_data.get("extra", {}) if isinstance(runtime_data, dict) else {}
        self.runtime.extra = {str(k): str(v) for k, v in extra.items()} if isinstance(extra, dict) else {}
        self.archive_terminal = ArchiveTerminal.from_dict(data.get("archive_terminal"))
        if self.runtime.power_restored:
            self.archive_terminal.powered = True
        self.core_terminal = CoreTerminal.from_dict(data.get("core_terminal"))
        if self.core_terminal.chosen in ("purge", "rewrite") and "final_choice" not in self.runtime.extra:
            self.runtime.extra["final_choice"] = self.core_terminal.chosen
        self.memory = EchoMemory.from_dict(data.get("memory"))
        self.ai = EchoAI(self.memory, self.grid, self.runtime, hooks=self._ai_hooks())
        self.ai.configure(chapter)
        self.ai.load_dict(data.get("ai") if isinstance(data.get("ai"), dict) else None, now=self.memory.clock)
        self._restore_flags_from_runtime()
        if self.archive_terminal.solved:
            inv.set_flag("archive_unlocked")
        try:
            self.playtime = max(0.0, float(data.get("playtime", 0.0)))
        except Exception:
            self.playtime = 0.0
        self.world.apply_runtime_state()
        self._sync_interactables()
        snap = self.player.snapshot(self.grid)
        self.player.room_id = snap.room_id
        self.player.layer = snap.layer
        self.last_room_id = snap.room_id
        choice = self.runtime.extra.get("final_choice") or self.core_terminal.chosen
        if self.ai.cfg.enabled and not self.ai.active and choice not in ("purge", "rewrite", "merge"):
            self.ai.activate(self.memory.clock, snap)
        self.director.reset(chapter)
        self.director.enabled = True
        self.mode = "playing"
        self._set_mouse(True)
        self._autosave_timer = 0.0
        self.entity.set_visible(False)
        self.rig.snap(self.player, self.memory.clock)
        self.audio.play_ui("ui_select", volume=0.4)

    def _sync_interactables(self) -> None:
        if self.interaction is None or self.runtime is None:
            return
        # After the secret passage is revealed the bookcase itself is no longer a usable panel.
        self.interaction.set_enabled("door:d_secret", not self.runtime.secret_revealed)

    def _restore_flags_from_runtime(self) -> None:
        if self.player is None or self.runtime is None:
            return
        inv = self.player.inventory
        rt = self.runtime
        if rt.power_restored:
            inv.set_flag("power_restored")
        if self.archive_terminal is not None and self.archive_terminal.solved:
            inv.set_flag("archive_unlocked")
        if not rt.door_locked("d_core"):
            inv.set_flag("core_unlocked")
        if not rt.door_locked("d_manager"):
            inv.set_flag("office_unlocked")
        if not rt.door_locked("d_vault"):
            inv.set_flag("vault_unlocked")
        if rt.secret_revealed:
            inv.set_flag("secret_revealed")
        if rt.lever_used:
            inv.set_flag("lever_used")
        if rt.front_unlocked:
            inv.set_flag("front_unlocked")
        choice = rt.extra.get("final_choice")
        if choice:
            inv.set_flag("final_choice:" + str(choice))

    # ==================================================================
    # Main update
    # ==================================================================
    def update(self) -> None:
        dt = 0.0
        try:
            from ursina import time as ursina_time
            dt = float(ursina_time.dt)
        except Exception:
            dt = 0.016
        dt = max(0.0, min(0.1, dt))
        self._real_time += dt
        mode = self.mode
        if mode == "loading":
            if self.loading is not None:
                self.loading.update(dt, self._real_time)
            self._loading_delay += dt
            if self._pending_action is not None and self._loading_delay >= 0.05:
                action = self._pending_action
                self._pending_action = None
                kind, arg = action
                try:
                    if kind == "new":
                        self._begin_new_game(arg)
                    elif kind == "load":
                        self._begin_load(arg)
                except SaveError as exc:
                    self._loading_failed(str(exc))
                except Exception as exc:
                    print(f"[game] could not start session: {exc}")
                    traceback.print_exc(limit=4)
                    self._loading_failed("The house could not be reconstructed. See the terminal for details.")
            return
        if mode == "menu":
            self._update_menu_scene(dt)
            if self.menu is not None:
                self.menu.update(dt, self._real_time)
            return
        if mode == "playing":
            self._update_playing(dt)

    def _update_playing(self, dt: float) -> None:
        from ursina import mouse
        player = self.player
        mem = self.memory
        if player is None or mem is None or self.ai is None:
            return
        vel = (mouse.velocity[0], mouse.velocity[1]) if mouse.locked else (0.0, 0.0)
        if self._mouse_just_locked:
            vel = (0.0, 0.0)
            self._mouse_just_locked = False
        self.rig.update(player, mem.clock, dt, vel, mouse.locked)

        looked = player.update_look_tracking(dt, player.yaw)
        if looked:
            mem.observe_look_behind(player.room_id or self.last_room_id)

        axes = self.input_manager.move_axes()
        controls = MoveControls(
            move_x=axes[0],
            move_z=axes[1],
            run=self.input_manager.down("run"),
            crouch=self.input_manager.down("crouch"),
            jump=self._jump_requested,
        )
        self._jump_requested = False
        events = player.update(dt, controls, self.runtime, self.collision, self.grid)

        if player.moving:
            mode = "run" if player.running else ("crouch" if player.crouching else "walk")
            mem.observe_movement(mode, dt)
        mem.tick(dt, player.room_id or self.last_room_id)
        now = mem.clock

        # Footsteps: audio + noise stimulus for ECHO.
        for step in events.get("footsteps", []):
            kind = str(step.get("kind", "walk"))
            loud = float(step.get("loudness", 0.5))
            self.audio.footsteps(player.position, kind, volume=1.0 if kind == "run" else 0.9)
            self._emit_noise(player.position, loud, player.room_id or self.last_room_id, player.layer,
                             kind="land" if kind == "land" else "step")
        if events.get("flashlight_toggled") is False:
            self.audio.play("flashlight_click", volume=0.55)
        if events.get("hide_spot"):
            mem.record_hide(player.room_id or self.last_room_id, (player.layer, int(player.x // 1), int(player.z // 1)))

        snap = player.snapshot(self.grid)
        player.room_id = snap.room_id
        player.layer = snap.layer
        self._handle_room_change(snap.room_id, snap.layer)

        eyes = player.eye_position
        forward = player.forward_vector()
        flashlight_on_echo = self._flashlight_on_echo(eyes, forward, snap)
        state = self.ai.update(dt, now, snap, camera_forward=forward, flashlight_on_echo=flashlight_on_echo)
        self.entity.update_from_ai(dt, now, self.ai, player)

        self.focus = self.interaction.best(eyes, forward)
        prompt = self._prompt_for(self.focus)

        if self._update_vitals(dt, now, state, snap):
            return
        if self.mode != "playing":
            return

        self._update_scheduled_audio(now)
        try:
            self.director.update(
                dt,
                self.chapters.chapter,
                {"position": player.position, "yaw": player.yaw, "room_id": snap.room_id},
                mem,
                state,
            )
        except Exception as exc:
            print(f"[director] update failed: {exc}")
        self.dialogue.update(dt)
        self.world.update(dt, now)
        self._update_lighting(dt, now, forward, snap.layer)
        self._update_ambience(dt, state, snap)

        objective = objective_for(self.chapters.chapter, player.inventory.flags, player.inventory)
        self.hud.update(
            dt,
            now,
            self.chapters.info(),
            objective,
            prompt,
            player,
            echo_state=state,
            echo_active=self.ai.active,
            profile=mem.profile(),
            dialogue=self.dialogue if self.settings.subtitles else None,
            chapter=self.chapters.chapter,
        )

        self._autosave_timer += dt
        if self._autosave_timer >= 45.0:
            self._autosave_timer = 0.0
            self._save_game("auto", silent=True)

    def _update_lighting(self, dt: float, now: float, forward: tuple[float, float, float], layer: int) -> None:
        cam = self.rig.camera
        try:
            cam_pos = (float(cam.x), float(cam.y), float(cam.z))
        except Exception:
            pos = tuple(getattr(cam, "position", (0.0, 0.0, 0.0)))
            cam_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        self.lighting.update(dt, now, cam_pos, forward, self.player, self.chapters.chapter, layer)

    # ==================================================================
    # Chapters and rooms
    # ==================================================================
    def _handle_room_change(self, room_id: str, layer: int) -> None:
        if not room_id or room_id == self.last_room_id:
            return
        previous = self.last_room_id
        self.last_room_id = room_id
        self.memory.record_room_enter(room_id)
        new_chapter = self.chapters.check_transition("enter_room", room_id, layer)
        if new_chapter:
            self._on_chapter_started(new_chapter, from_room=previous)

    def _on_chapter_started(self, chapter: int, initial: bool = False, from_room: str = "") -> None:
        info = CHAPTERS[chapter]
        self.chapters.set_chapter(chapter)
        inv = self.player.inventory
        inv.set_flag(f"chapter:{chapter}")
        self.ai.configure(chapter)
        if self.ai.cfg.enabled and not self.ai.active:
            snap = self.player.snapshot(self.grid)
            self.ai.activate(self.memory.clock, snap)
        self.hud.show_chapter_card(info)
        extra_first = {"2": "ch2_intro", "3": "ch3_intro", "4": "ch4_intro"}.get(str(chapter))
        if extra_first:
            for speaker, text in STORY_LINES.get(extra_first, []):
                self.dialogue.say(text, speaker=speaker, priority=1)
        for line in info.intro_lines:
            self.dialogue.say(line)
        if info.echo_line:
            self.dialogue.say(info.echo_line, speaker="ECHO", style="echo", priority=1)
        try:
            self.director.on_chapter(chapter)
        except Exception:
            pass
        if chapter >= 2:
            self.audio.play("stinger_echo", volume=0.8)
            self.audio.play("echo_ambient", position=tuple(self.ai.pos), volume=0.45)
            self.lighting.trigger_flicker(self.player.room_id or self.last_room_id or from_room, 2.4, self.memory.clock)
            self._flags_dialogue.discard("first_stalk")
        self._autosave_timer = 0.0
        if not initial:
            self._save_game("auto", silent=True)

    # ==================================================================
    # ECHO hooks
    # ==================================================================
    def _ai_hooks(self) -> dict:
        return {
            "open_door": self._hook_open_door,
            "on_state_changed": self._hook_state_changed,
            "on_attack": self._hook_attack,
            "on_attack_miss": self._hook_attack_miss,
            "on_memory_used": self._hook_memory_used,
            "on_sound": self._hook_sound,
            "on_echo_step": self._hook_echo_step,
        }

    def _hook_open_door(self, door_id: str, opened_by_echo: bool = True) -> None:
        if self.runtime is None:
            return
        if self.runtime.door_passable_by_echo(door_id):
            self.runtime.set_door_open(door_id, True)
            visual = self.world.doors.get(door_id) if self.world is not None else None
            if visual is not None:
                c = visual.center
                self.audio.play("door_open", (c[0], visual.base_y + 1.1, c[1]), volume=0.5, max_distance=13.0)

    def _hook_state_changed(self, new_state: str, old_state: str, reason: str) -> None:
        if self.mode != "playing" or self.player is None:
            return
        if new_state == "HUNTING":
            self.audio.play("stinger_echo", volume=0.55)
            self.rig.shake = max(self.rig.shake, 0.45)
        elif new_state == "STALKING":
            if "first_stalk" not in self._flags_dialogue:
                self._flags_dialogue.add("first_stalk")
                lines = STORY_LINES.get("first_stalk", [])
                if lines:
                    self.dialogue.say(lines[0][1], speaker=lines[0][0] or "ECHO", style="echo", priority=2)
            self.audio.play("stinger_echo", volume=0.35)
        elif new_state == "RETREATING" and old_state in ("STALKING", "HUNTING", "ATTACKING", "SEARCHING", "INVESTIGATING"):
            self.audio.play("echo_retreat", position=tuple(self.ai.pos), volume=0.8, max_distance=16.0)
        elif new_state == "ATTACKING":
            self.audio.play("stinger_echo", volume=0.7)
            self.rig.shake = max(self.rig.shake, 0.7)
        elif new_state == "INVESTIGATING":
            self.audio.play("echo_ambient", position=tuple(self.ai.pos), volume=0.35, max_distance=14.0)
        elif new_state == "SEARCHING":
            self.audio.play("whisper", position=tuple(self.ai.pos), volume=0.4, max_distance=13.0)

    def _hook_attack(self, health_damage: float, stability_damage: float) -> None:
        if self.player is None:
            return
        self.player.apply_damage(float(health_damage), float(stability_damage))
        self.rig.shake = 1.0
        self.hud.pulse_damage(1.25)
        if "attacked_once" not in self._flags_dialogue:
            self._flags_dialogue.add("attacked_once")
            lines = STORY_LINES.get("attacked_once", [])
            if lines:
                self.dialogue.say(lines[0][1], priority=2)
        else:
            lines = STORY_LINES.get("attack_hit", [])
            if lines and self._random.random() < 0.6:
                self.dialogue.say(lines[0][1], speaker=lines[0][0] or "ECHO", style="echo", priority=2)

    def _hook_attack_miss(self) -> None:
        if self.rig is not None:
            self.rig.shake = max(self.rig.shake, 0.55)

    def _hook_memory_used(self, kind: str, detail: str) -> None:
        if self.hud is not None:
            self.hud.flash_memory(kind)
        if self.mode != "playing":
            return
        now = self.memory.clock if self.memory is not None else 0.0
        last = self._memory_line_times.get(kind, -999.0)
        if now - last < 22.0:
            return
        lines = STORY_LINES.get("mem_" + str(kind), [])
        if not lines:
            return
        speaker, text = lines[0]
        self.dialogue.say(text, speaker=speaker or "ECHO", style="echo", priority=2)
        self._memory_line_times[kind] = now
        if self.ai is not None:
            self.audio.play("echo_ambient", position=tuple(self.ai.pos), volume=0.4, max_distance=14.0)

    def _hook_sound(self, name: str, pos, volume: float = 1.0) -> None:
        self.audio.play(name, position=tuple(pos), volume=float(volume), max_distance=18.0, pitch=1.0)

    def _hook_echo_step(self, pos, kind: str) -> None:
        self.audio.footsteps(tuple(pos), "run" if kind == "run" else "walk", volume=0.85)

    def _emit_noise(self, pos, loudness: float, room_id: str, layer: int, kind: str = "step") -> None:
        if self.ai is None or self.memory is None:
            return
        self._noise_seq += 1
        stim = NoiseStimulus(
            x=float(pos[0]), y=float(pos[1]), z=float(pos[2]), layer=int(layer),
            room_id=str(room_id), loudness=max(0.0, min(1.0, float(loudness))), kind=kind,
            time=self.memory.clock, seq=self._noise_seq,
        )
        self.ai.receive_noise(stim)

    def _flashlight_on_echo(self, eyes, forward, snap) -> bool:
        p = self.player
        ai = self.ai
        if not (p.flashlight_on and p.inventory.has_item("flashlight") and ai.active):
            return False
        target = (ai.pos[0], ai.pos[1] + 1.35, ai.pos[2])
        dist = math.dist(eyes, target)
        limit = float(self.settings.quality.get("flashlight_range", 16.0)) + 1.0
        if dist > limit or dist < 0.05:
            return False
        vx, vy, vz = target[0] - eyes[0], target[1] - eyes[1], target[2] - eyes[2]
        vl = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
        dot = (vx * forward[0] + vy * forward[1] + vz * forward[2]) / vl
        if dot < 0.45:
            return False
        return bool(self.grid.line_of_sight(eyes, target, snap.layer, ai.layer, self.runtime.sight_blocked()))

    # ==================================================================
    # Vitals, ambience and game over
    # ==================================================================
    def _update_vitals(self, dt: float, now: float, state: str, snap) -> bool:
        p = self.player
        ai = self.ai
        lit = self.lighting.lit_amount_at(p.x, p.eye_position[1] - 0.5, p.z)
        dark = lit < 0.32 and not p.flashlight_on
        if dark:
            p.add_darkness_drain(dt)
        active = ai.active
        near = False
        dist = 999.0
        if active:
            dist = math.hypot(p.x - ai.pos[0], p.z - ai.pos[2])
            near = abs((p.y + 0.9) - (ai.pos[1] + 1.0)) < 2.6
        if active and near:
            if state == "STALKING" and dist < 9.0:
                p.drain_stability(0.36 * dt)
            elif state == "HUNTING" and dist < 12.0:
                p.drain_stability(0.90 * dt)
            elif state == "OBSERVING" and dist < 6.0:
                p.drain_stability(0.12 * dt)
        aggressive_near = active and near and state in ("STALKING", "HUNTING", "ATTACKING", "SEARCHING", "INVESTIGATING") and dist < 9.0
        if not dark and lit >= 0.5 and not aggressive_near:
            p.recover_stability(dt, True, True)
        if p.stability < 30.0 and "stability_low" not in self._flags_dialogue:
            self._flags_dialogue.add("stability_low")
            lines = STORY_LINES.get("stability_low", [])
            if lines:
                self.dialogue.say(lines[0][1], priority=2)
        if p.dead:
            reason = "health" if p.health <= 0.0 else "stability"
            self._trigger_game_over(reason)
            return True
        return False

    def _update_ambience(self, dt: float, state: str, snap) -> None:
        p = self.player
        ai = self.ai
        self.audio.set_listener(p.eye_position, p.yaw)
        basement = snap.layer == 1
        self.audio.set_loop_volume("ambient_house", 0.32 if basement else 0.95)
        self.audio.set_loop_volume("ambient_basement", 0.95 if basement else 0.06)
        presence = 0.0
        heartbeat = 0.0
        active = ai.active
        dist = 999.0
        if active:
            dist = math.hypot(p.x - ai.pos[0], p.z - ai.pos[2]) + abs(p.y - ai.pos[1]) * 0.7
            base = STATE_PRESENCE.get(state, 0.2)
            if dist < 18.0:
                presence = base * max(0.0, min(1.0, 1.0 - (dist - 2.0) / 16.0))
            if state in ("STALKING", "HUNTING", "ATTACKING"):
                heartbeat = max(heartbeat, (0.55 if state == "STALKING" else 0.85) * max(0.0, min(1.0, 1.0 - (dist - 3.0) / 11.0)))
        low = max(0.0, (45.0 - p.stability) / 45.0)
        if low > 0.0:
            heartbeat = max(heartbeat, low * 0.75)
        if p.health < 35.0:
            heartbeat = max(heartbeat, 0.35)
        self.audio.set_loop_volume("presence", presence)
        self.audio.set_loop_volume("heartbeat", heartbeat)
        self.audio.set_loop_pitch("heartbeat", 1.0 + 0.35 * max(0.0, min(1.0, (35.0 - p.stability) / 35.0)) + (0.2 if state == "HUNTING" else 0.0))

    def _trigger_game_over(self, reason: str) -> None:
        if self.mode != "playing" or self.player is None:
            return
        self.mode = "gameover"
        self.focus = None
        self._set_mouse(False)
        try:
            self.audio.stop_all()
            self.audio.play("stinger_echo", volume=0.75)
        except Exception:
            pass
        try:
            self.rig.downed = 1.0
        except Exception:
            pass
        inv = self.player.inventory
        if reason == "health":
            title = "YOUR BODY GIVES OUT"
            reason_text = "ECHO reached you."
            quote = STORY_LINES["gameover_health"][0][1]
        else:
            title = "YOUR MIND GIVES WAY"
            reason_text = "You stopped being different."
            quote = STORY_LINES["gameover_stability"][0][1]
        stats = {
            "TIME": fmt_time(self.playtime),
            "DOCS": f"{inv.read_count()}/{len(DOCUMENT_ORDER)}",
            "TRUTHS": f"{truth_count(inv)}/5",
        }
        try:
            can_load = self.save_manager.latest_slot() is not None
        except Exception:
            can_load = False
        callbacks = {
            "load": self._gameover_load,
            "main_menu": self._gameover_menu,
            "quit": self._quit,
        }
        self.result_screen = GameOverScreen(callbacks, title, reason_text, quote, stats, can_load=can_load, audio=self.audio)

    def _gameover_load(self) -> None:
        slot = None
        try:
            slot = self.save_manager.latest_slot()
        except Exception:
            slot = None
        if slot is None:
            return
        if self.result_screen is not None:
            self.result_screen.close()
            self.result_screen = None
        self._request_load(slot)

    def _gameover_menu(self) -> None:
        if self.result_screen is not None:
            self.result_screen.close()
            self.result_screen = None
        self._return_to_menu(save_first=False)

    def _pause_to_menu(self) -> None:
        self._return_to_menu(save_first=True)

    # ==================================================================
    # Endings
    # ==================================================================
    def _trigger_ending(self, ending) -> None:
        if self.mode == "ending" or self.player is None:
            return
        self._destroy_overlay_only()
        self.mode = "ending"
        self.focus = None
        self._set_mouse(False)
        try:
            self.audio.stop_all()
            self.audio.play("stinger_echo", volume=0.5)
        except Exception:
            pass
        try:
            self.hud.root.enabled = False
        except Exception:
            pass
        p = self.player
        inv = p.inventory
        profile = self.memory.profile() if self.memory is not None else {}
        stats = [
            ("TIME IN HALDEN HOUSE", fmt_time(self.playtime)),
            ("CHAPTERS REACHED", f"{self.chapters.chapter}/4"),
            ("DOCUMENTS READ", f"{inv.read_count()}/{len(DOCUMENT_ORDER)}"),
            ("TRUTHS RECOVERED", f"{truth_count(inv)}/5"),
            ("ECHO OBSERVATIONS", f"{int(profile.get('total_evidence', 0))}"),
            ("LOOK-BACKS", f"{int(profile.get('looks_behind', 0))}"),
            ("HIDING PLACES", f"{int(profile.get('hide_events', 0))}"),
            ("ROOMS VISITED", f"{int(profile.get('unique_rooms', 0))}"),
        ]
        phrase = dominant_pattern_phrase(profile)
        self.result_screen = EndingScreen(ending, stats, phrase, {"main_menu": self._ending_menu, "quit": self._quit}, audio=self.audio)

    def _ending_menu(self) -> None:
        if self.result_screen is not None:
            self.result_screen.close()
            self.result_screen = None
        self._return_to_menu(save_first=False)

    def _return_to_menu(self, save_first: bool = False) -> None:
        if save_first and self.player is not None:
            self._save_game("auto", silent=True)
        self._close_pause()
        self._destroy_overlay_only()
        if self.settings_menu is not None:
            self.settings_menu.close()
            self.settings_menu = None
        self._destroy_game()
        self._show_main_menu()

    # ==================================================================
    # Pause and settings
    # ==================================================================
    def _pause_game(self) -> None:
        if self.mode != "playing":
            return
        self.mode = "paused"
        self._set_mouse(False)
        self._show_pause_menu()

    def _pause_callbacks(self) -> dict:
        return {
            "resume": self._resume_game,
            "save": self._pause_save,
            "load": self._pause_load,
            "settings": lambda: self._open_settings("pause"),
            "main_menu": self._pause_to_menu,
            "quit": self._quit,
        }

    def _show_pause_menu(self) -> None:
        if self.player is None or self.hud is None:
            return
        info = self.chapters.info()
        objective = objective_for(self.chapters.chapter, self.player.inventory.flags, self.player.inventory)
        label = f"CHAPTER {ROMAN.get(info.number, str(info.number))}  //  {info.title}"
        try:
            can_load = self.save_manager.latest_slot() is not None
        except Exception:
            can_load = False
        self.pause_menu = PauseMenu(self._pause_callbacks(), label, objective.get("title", ""), objective.get("text", ""),
                                    audio=self.audio, can_load=can_load)

    def _close_pause(self) -> None:
        if self.pause_menu is not None:
            self.pause_menu.close()
            self.pause_menu = None

    def _resume_game(self) -> None:
        self._close_pause()
        if self.mode != "paused":
            return
        self.mode = "playing"
        self._set_mouse(True)

    def _pause_save(self) -> None:
        ok = self._save_game("manual", silent=False)
        if self.pause_menu is not None:
            self.pause_menu.set_save_status("Saved to the manual record." if ok else "Save failed. Check the data folder.", ok)

    def _pause_load(self) -> None:
        try:
            slot = self.save_manager.latest_slot()
        except Exception:
            slot = None
        if slot is None:
            if self.pause_menu is not None:
                self.pause_menu.set_save_status("No valid save exists yet.", False)
            return
        self._request_load(slot)

    def _open_settings(self, context: str) -> None:
        self._set_mouse(False)
        if context == "menu":
            if self.menu is not None:
                self.menu.close()
                self.menu = None
            self.mode = "menu"
        elif context == "pause":
            self._close_pause()
            self.mode = "paused"
        self.settings_return = context
        self.settings_menu = SettingsMenu(self.settings, self.input_manager, self.audio, self._apply_settings,
                                          self._close_settings, start_tab="audio")

    def _apply_settings(self, settings) -> None:
        self.settings = settings
        self.input_manager.apply_settings(settings)
        if self.rig is not None:
            self.rig.apply_settings(settings)
        if self.lighting is not None:
            try:
                self.lighting.apply_settings(settings)
            except Exception:
                self.lighting.settings = settings
        if self._menu_lighting is not None:
            try:
                self._menu_lighting.apply_settings(settings)
            except Exception:
                pass
        try:
            self.audio.refresh_settings(settings)
        except Exception:
            pass

    def _close_settings(self) -> None:
        if self.settings_menu is not None:
            self.settings_menu.close()
            self.settings_menu = None
        context = self.settings_return
        self.settings_return = ""
        if context == "menu":
            self._show_main_menu()
        elif context == "pause":
            self.mode = "paused"
            self._show_pause_menu()

    # ==================================================================
    # Keyboard dispatch
    # ==================================================================
    def on_key(self, key) -> None:
        k = str(key).strip().lower()
        if self.settings_menu is not None:
            if self.settings_menu.handle_key(k):
                return
            if k == "escape":
                self.settings_menu._back()
            return
        if k.endswith(" up") or k.endswith(" down") or "mouse" in k or "scroll" in k or "wheel" in k:
            return
        mode = self.mode
        if mode == "playing":
            if k == "escape" or k == self.input_manager.key_for("pause"):
                self._pause_game()
            elif k == "f5" or k == self.input_manager.key_for("save"):
                self._manual_save()
            elif k == self.input_manager.key_for("interact"):
                self._on_interact_pressed()
            elif k == self.input_manager.key_for("flashlight"):
                self._on_flashlight_key()
            elif k == "tab" or k == self.input_manager.key_for("inventory"):
                self._open_inventory()
            elif k == self.input_manager.key_for("jump"):
                self._jump_requested = True
        elif mode == "paused":
            if k == "escape" or k == self.input_manager.key_for("pause"):
                self._resume_game()
        elif mode == "overlay":
            kind = self.overlay_kind
            if kind == "document":
                if k == "escape" or k == self.input_manager.key_for("interact"):
                    if self.overlay_screen is not None:
                        self.overlay_screen.close_document()
            elif kind == "inventory":
                if k == "escape" or k == "tab" or k == self.input_manager.key_for("inventory"):
                    self._close_overlay()
            elif kind == "archive":
                if k == "escape":
                    self._close_overlay()
                elif len(k) == 1 and k.isdigit():
                    self._archive_digit(k)
                elif k == "backspace":
                    self._archive_backspace()
                elif k in ("enter", "return"):
                    self._archive_enter()
            elif kind == "core":
                if k == "escape" and self.overlay_screen is not None:
                    self.overlay_screen.cancel_or_close()
        elif mode == "gameover":
            if k == "escape":
                self._gameover_menu()

    def _manual_save(self) -> None:
        if self.mode != "playing" or self.player is None:
            return
        ok = self._save_game("manual", silent=False)
        if self.hud is not None:
            self.hud.flash_save(ok)

    def _on_flashlight_key(self) -> None:
        if self.player is None:
            return
        inv = self.player.inventory
        if not inv.has_item("flashlight"):
            self.dialogue.say("You have no light source.", style="system", duration=1.9, priority=1)
            return
        was_on = self.player.flashlight_on
        now_on = self.player.toggle_flashlight()
        if now_on != was_on:
            self.audio.play("flashlight_click", volume=0.7)
        elif not now_on:
            self.dialogue.say("The flashlight battery is dead.", style="system", duration=2.2, priority=1)

    # ==================================================================
    # Overlay screens
    # ==================================================================
    def _enter_overlay(self, screen, kind: str) -> None:
        self._destroy_overlay_only()
        self.overlay_screen = screen
        self.overlay_kind = kind
        self.mode = "overlay"
        self._set_mouse(False)
        self.focus = None

    def _destroy_overlay_only(self) -> None:
        if self.overlay_screen is not None:
            try:
                self.overlay_screen.close()
            except Exception:
                pass
            self.overlay_screen = None
        self.overlay_kind = ""

    def _close_overlay(self) -> None:
        self._destroy_overlay_only()
        self._pending_doc_id = None
        if self.world is not None and self.player is not None:
            self.mode = "playing"
            self._set_mouse(True)

    def _open_document(self, doc_id: str, play_sound: bool = True) -> None:
        info = DOCUMENTS.get(doc_id)
        if info is None:
            return
        self._pending_doc_id = doc_id
        read_before = bool(self.player.inventory.documents.get(doc_id, False))
        if play_sound:
            self.audio.play("paper", volume=0.6)
        screen = DocumentScreen(info, on_close=self._on_document_closed, audio=self.audio, read_before=read_before)
        self._enter_overlay(screen, "document")

    def _on_document_closed(self) -> None:
        doc_id = self._pending_doc_id
        self._pending_doc_id = None
        was_read = True
        if doc_id is not None and self.player is not None:
            inv = self.player.inventory
            was_read = bool(inv.documents.get(doc_id, False))
            inv.mark_document_read(doc_id)
            if not was_read:
                self.memory.record_interaction("doc:" + doc_id, "document")
        self._close_overlay()
        if not was_read and self.mode == "playing":
            self._save_game("auto", silent=True)

    def _open_inventory(self) -> None:
        if self.mode != "playing":
            return
        callbacks = {"open_doc": self._inventory_open_doc, "use_battery": self._inventory_use_battery}
        screen = InventoryScreen(self.player.inventory, callbacks, audio=self.audio)
        self._enter_overlay(screen, "inventory")

    def _inventory_open_doc(self, doc_id: str) -> None:
        self._close_overlay()
        self._open_document(doc_id, play_sound=True)

    def _inventory_use_battery(self) -> None:
        if self.overlay_kind != "inventory" or self.overlay_screen is None:
            return
        result = self.player.use_battery()
        if result == "used":
            self.audio.play("pickup", volume=0.8)
            self.memory.record_interaction("spare_battery", "use")
            callbacks = {"open_doc": self._inventory_open_doc, "use_battery": self._inventory_use_battery}
            screen = InventoryScreen(self.player.inventory, callbacks, audio=self.audio)
            self._enter_overlay(screen, "inventory")
            screen.set_message("Spare battery loaded. Flashlight charge +45%.", True)
            self._save_game("auto", silent=True)
        elif result == "full":
            self.overlay_screen.set_message(MSG.get("battery_full", "The flashlight is already fully charged."), False)
            self.audio.play_ui("ui_back", volume=0.4)
        else:
            self.overlay_screen.set_message("You have no spare battery.", False)

    # ==================================================================
    # Interactions: prompts and dispatch
    # ==================================================================
    def _current_focus(self):
        if self.player is None or self.interaction is None:
            return None
        return self.interaction.best(self.player.eye_position, self.player.forward_vector())

    def _prompt_for(self, focus) -> str:
        if focus is None:
            return ""
        key = self.input_manager.key_for("interact").upper()
        prefix = f"[{key}]  "
        kind = focus.kind
        if kind == "door":
            if self.runtime.door_locked(focus.target_id):
                return prefix + f"Try {focus.name}"
            verb = "Close" if self.runtime.door_open(focus.target_id) else "Open"
            return prefix + f"{verb} {focus.name}"
        if kind == "secret_panel":
            return prefix + ("Secret Passage" if self.runtime.secret_revealed else "Push the Bookcase")
        if kind == "pickup":
            spec = L.PICKUPS.get(focus.id)
            if spec is None:
                return prefix + focus.name
            return prefix + (f"Read {focus.name}" if spec.kind == "document" else f"Take {focus.name}")
        if kind == "panel":
            return prefix + "Use the Electrical Panel"
        if kind == "archive_terminal":
            return prefix + "Use the Archive Terminal"
        if kind == "core_terminal":
            return prefix + "Use the ECHO Core Terminal"
        if kind == "lever":
            return prefix + "Pull the Brass Lever"
        if kind == "front_door":
            return prefix + ("Open the Front Door" if self.runtime.front_unlocked else "Try the Front Door")
        if kind == "flavor":
            return prefix + ("Look into the Mirror" if focus.id.startswith("flavor_mirror") else f"Look at {focus.name}")
        return prefix + focus.name

    def _on_interact_pressed(self) -> None:
        if self.mode != "playing":
            return
        # E finishes a subtitle and still interacts with whatever is in focus.
        if dialogue_visible(self.dialogue):
            self.dialogue.skip_or_finish()
        focus = self._current_focus()
        if focus is None:
            return
        self.focus = focus
        kind = focus.kind
        if kind == "door":
            self._interact_door(focus)
            return
        handler = {
            "secret_panel": self._interact_secret_panel,
            "pickup": self._interact_pickup,
            "panel": self._interact_panel,
            "archive_terminal": self._interact_archive_terminal,
            "core_terminal": self._interact_core_terminal,
            "lever": self._interact_lever,
            "front_door": self._interact_front_door,
            "flavor": self._interact_flavor,
        }.get(kind)
        if handler is not None:
            handler(focus)

    # ---- doors -------------------------------------------------------
    def _door_rooms(self, door_id: str) -> tuple[str, str]:
        spec = L.DOORS.get(door_id)
        if spec is None:
            return self.player.room_id or self.last_room_id, ""
        a, b = spec.nodes()
        ca = self.grid.cells.get(a)
        cb = self.grid.cells.get(b)
        ra = ca.room_id if ca is not None else ""
        rb = cb.room_id if cb is not None else ""
        current = self.player.room_id or self.last_room_id
        if current == ra:
            return ra, rb
        if current == rb:
            return rb, ra
        # Fall back to whichever side of the door the player is standing on.
        mid_x = (a[1] + b[1] + 1.0) / 2.0
        mid_z = (a[2] + b[2] + 1.0) / 2.0
        da = (self.player.x - mid_x) ** 2 + (self.player.z - mid_z) ** 2
        return (ra, rb) if da < 8.0 else (rb, ra)

    def _interact_door(self, focus) -> None:
        door_id = focus.target_id
        spec = L.DOORS.get(door_id)
        if spec is None:
            return
        if self.runtime.door_locked(door_id):
            self._try_unlock_door(door_id, spec, focus)
            return
        opening = not self.runtime.door_open(door_id)
        result = self.runtime.toggle_door(door_id)
        if result is None:
            return
        from_room, to_room = self._door_rooms(door_id)
        self.audio.play("door_open" if opening else "door_close", focus.position, volume=0.85)
        self._emit_noise(focus.position, 0.5 if opening else 0.36, from_room or self.player.room_id, spec.layer, kind="door")
        fleeing = bool(self.ai.active and self.ai.sm.state.value in ("HUNTING", "ATTACKING", "STALKING"))
        self.memory.record_door_use(door_id, from_room, to_room, fleeing=fleeing)
        self.memory.record_interaction(focus.id, "door")

    def _try_unlock_door(self, door_id: str, spec, focus) -> None:
        inv = self.player.inventory
        self.audio.play("door_locked", focus.position, volume=0.8)
        key_id = getattr(spec, "key_id", "")
        if key_id and inv.has_item(key_id):
            self.runtime.unlock_door(door_id)
            self.runtime.set_door_open(door_id, True)
            if door_id == "d_manager":
                inv.set_flag("office_unlocked")
            elif door_id == "d_vault":
                inv.set_flag("vault_unlocked")
            elif door_id == "d_core":
                inv.set_flag("core_unlocked")
                self.runtime.extra["core_unlocked"] = "1"
            self.audio.play("door_unlock", focus.position, volume=0.9)
            self.audio.play("door_open", focus.position, volume=0.8)
            from_room, to_room = self._door_rooms(door_id)
            self._emit_noise(focus.position, 0.48, from_room, spec.layer, kind="door")
            self.memory.record_door_use(door_id, from_room, to_room)
            self.memory.record_interaction("door:" + door_id, "unlock")
            if door_id == "d_core":
                self.dialogue.say("The cipher fits. The steel door unlocks.", style="system", duration=3.2, priority=2)
            elif door_id == "d_manager":
                self.dialogue.say("The brass key turns. The manager's office is open.", style="system", duration=3.0, priority=2)
            elif door_id == "d_vault":
                self.dialogue.say("The archive key turns. Cold air leaks out of the vault.", style="system", duration=3.2, priority=2)
            self._save_game("auto", silent=True)
            return
        text = spec.lock_text or MSG.get("door_locked_generic", "Locked.")
        self.dialogue.say(text, duration=max(2.8, 0.9 + len(text) * 0.045), priority=1)
        self.memory.record_interaction("door:" + door_id, "locked")

    def _interact_secret_panel(self, focus) -> None:
        if self.runtime.secret_revealed:
            self.dialogue.say(MSG["secret_done"], priority=1)
            return
        self.audio.play("door_locked", focus.position, volume=0.65)
        self.dialogue.say(MSG["secret_panel_locked"], priority=1)
        self.memory.record_interaction("door:d_secret", "locked")

    def _interact_lever(self, focus) -> None:
        if self.runtime.secret_revealed:
            self.dialogue.say(MSG["secret_done"], duration=2.4, priority=1)
            return
        self.runtime.unlock_secret()
        inv = self.player.inventory
        inv.set_flag("secret_revealed")
        inv.set_flag("lever_used")
        self.world._update_specials()
        self._sync_interactables()
        self.audio.play("secret_open", focus.position, volume=0.95)
        self.audio.play("creak", focus.position, volume=0.7)
        self.lighting.trigger_flicker("manager", 1.6, self.memory.clock)
        self.dialogue.say(MSG["lever_used"], priority=2)
        self.dialogue.say(MSG["secret_revealed"], priority=1)
        self.memory.record_interaction("lever_secret", "puzzle")
        self._save_game("auto", silent=True)

    def _interact_front_door(self, focus) -> None:
        inv = self.player.inventory
        if not self.runtime.front_unlocked:
            first = "front_sealed" not in self._flags_dialogue
            self._flags_dialogue.add("front_sealed")
            self.dialogue.say(MSG["front_sealed"] if first else MSG["front_sealed2"], priority=1)
            self.audio.play("door_locked", focus.position, volume=0.8)
            self.memory.record_interaction("front_door", "locked")
            return
        choice = self.runtime.extra.get("final_choice") or self.core_terminal.chosen or ""
        ending = resolve_ending(choice, True, inv)
        if ending is None:
            self.dialogue.say(MSG["front_sealed2"], priority=1)
            return
        self.audio.play("door_open", focus.position, volume=0.95)
        self.memory.record_interaction("front_door", "exit")
        self._trigger_ending(ending)

    # ---- pickups -----------------------------------------------------
    def _interact_pickup(self, focus) -> None:
        spec = L.PICKUPS.get(focus.id)
        if spec is None or focus.id in self.runtime.picked:
            return
        inv = self.player.inventory
        self.world.set_pickup_picked(focus.id)
        self.audio.play("pickup", focus.position, volume=0.85)
        self.memory.record_interaction(focus.id, "pickup")
        if spec.kind == "document":
            inv.add_document(spec.target_id, read=False)
            self.audio.play("paper", volume=0.55)
            self._open_document(spec.target_id, play_sound=False)
            return
        inv.add_item(spec.target_id, 1)
        self.memory.record_interaction(spec.target_id, "item")
        line = ITEM_PICKUP_LINES.get(spec.target_id)
        if line:
            self.dialogue.say(line, duration=max(3.0, 0.8 + len(line) * 0.05), priority=1)
        if spec.target_id == "flashlight":
            key = self.input_manager.key_for("flashlight").upper()
            self.dialogue.say(f"Press {key} to switch the flashlight on. Light draws attention.", style="system", duration=4.4, priority=1)
        self._save_game("auto", silent=True)

    # ---- electrical panel --------------------------------------------
    def _interact_panel(self, focus) -> None:
        inv = self.player.inventory
        if self.runtime.power_restored:
            self.dialogue.say(MSG["panel_done"], duration=2.8, priority=1)
            self.audio.play("terminal_key", position=focus.position, volume=0.5)
            return
        result = install_fuse(inv, self.archive_terminal)
        if result == "installed":
            self.runtime.power_restored = True
            inv.set_flag("power_restored")
            self.runtime.extra["power_restored"] = "1"
            self.world._update_specials()
            self.audio.play("fuse_install", focus.position, volume=0.95)
            self.lighting.trigger_flicker("electrical", 1.8, self.memory.clock)
            self.lighting.trigger_flicker("underpass", 2.4, self.memory.clock)
            self.dialogue.say(MSG["panel_installed"], priority=2)
            self.memory.record_interaction("panel_install", "puzzle")
            self._save_game("auto", silent=True)
        elif result == "already":
            self.dialogue.say(MSG["panel_done"], duration=2.8, priority=1)
        else:
            self.audio.play("door_locked", focus.position, volume=0.6)
            self.dialogue.say(MSG["panel_needs_fuse"], priority=1)
            self.memory.record_interaction("panel_install", "locked")

    # ---- archive terminal --------------------------------------------
    def _interact_archive_terminal(self, focus) -> None:
        from systems.puzzle_system import TerminalStatus
        terminal = self.archive_terminal
        if terminal.status() == TerminalStatus.OFFLINE:
            self.audio.play("terminal_error", focus.position, volume=0.7)
            self.dialogue.say(MSG["terminal_unpowered"], priority=1)
            self.memory.record_interaction("archive_terminal", "offline")
            return
        terminal.last_feedback = ""
        callbacks = {
            "digit": self._archive_digit,
            "backspace": self._archive_backspace,
            "clear": self._archive_clear,
            "enter": self._archive_enter,
            "close": self._close_overlay,
        }
        screen = TerminalScreen(callbacks, audio=self.audio)
        self._enter_overlay(screen, "archive")
        self.audio.play("terminal_boot", volume=0.7)
        self.memory.record_interaction("archive_terminal", "terminal")
        self._refresh_archive_screen()

    def _refresh_archive_screen(self, feedback: str = "", feedback_kind: str = "rust") -> None:
        screen = self.overlay_screen
        if not isinstance(screen, TerminalScreen):
            return
        terminal = self.archive_terminal
        status = terminal.status().value
        if status == "locked":
            fb = feedback
            if not fb and terminal.last_feedback == "wrong":
                fb = ARCHIVE_TERMINAL_TEXT["denied"]
            screen.set_state("locked", ARCHIVE_TERMINAL_TEXT["prompt"], entry=terminal.entry, feedback=fb, feedback_kind=feedback_kind)
        elif status == "unlocked":
            key = "unlocked" if self.player.inventory.has_item("core_override") else "already"
            screen.set_state("unlocked", ARCHIVE_TERMINAL_TEXT[key], feedback=feedback, feedback_kind="green")
        else:
            screen.set_state("offline", ARCHIVE_TERMINAL_TEXT["offline"], feedback=feedback, feedback_kind=feedback_kind)

    def _archive_digit(self, digit: str) -> None:
        from systems.puzzle_system import TerminalStatus
        if self.overlay_kind != "archive" or self.archive_terminal.status() != TerminalStatus.LOCKED:
            return
        self.archive_terminal.last_feedback = ""
        before = self.archive_terminal.entry
        self.archive_terminal.press_digit(str(digit))
        if self.archive_terminal.entry != before:
            self.audio.play("terminal_key", volume=0.6)
        self._refresh_archive_screen()

    def _archive_backspace(self) -> None:
        from systems.puzzle_system import TerminalStatus
        if self.overlay_kind != "archive" or self.archive_terminal.status() != TerminalStatus.LOCKED:
            return
        self.archive_terminal.last_feedback = ""
        self.archive_terminal.backspace()
        self.audio.play("terminal_key", volume=0.5)
        self._refresh_archive_screen()

    def _archive_clear(self) -> None:
        from systems.puzzle_system import TerminalStatus
        if self.overlay_kind != "archive" or self.archive_terminal.status() != TerminalStatus.LOCKED:
            return
        self.archive_terminal.last_feedback = ""
        self.archive_terminal.clear_entry()
        self.audio.play("terminal_key", volume=0.5)
        self._refresh_archive_screen()

    def _archive_enter(self) -> None:
        from systems.puzzle_system import TerminalStatus
        if self.overlay_kind != "archive" or self.archive_terminal.status() != TerminalStatus.LOCKED:
            return
        result = self.archive_terminal.submit()
        if result == "ok":
            self.audio.play("terminal_ok", volume=0.9)
            self.runtime.extra["archive_unlocked"] = "1"
            inv = self.player.inventory
            inv.set_flag("archive_unlocked")
            if not inv.has_item("core_override"):
                inv.add_item("core_override", 1)
            self.memory.record_interaction("archive_terminal", "solved")
            self._refresh_archive_screen(feedback="OVERRIDE CIPHER COPIED TO INVENTORY", feedback_kind="green")
            self._save_game("auto", silent=True)
        elif result == "wrong":
            self.audio.play("terminal_error", volume=0.85)
            self._refresh_archive_screen()
        else:
            self._refresh_archive_screen()

    # ---- core terminal -----------------------------------------------
    def _interact_core_terminal(self, focus) -> None:
        if self.chapters.chapter < 4:
            self.dialogue.say("The terminal is dark. It is not ready to answer you yet.", style="system", priority=1)
            return
        if self.core_terminal.chosen in ("purge", "rewrite"):
            self.dialogue.say("The choice is made. Leave through the front doors in the lobby.", style="system", priority=1)
            return
        if self.core_terminal.chosen == "merge":
            return
        screen = CoreTerminalScreen(self.player.inventory, self._on_core_choice, self._close_overlay,
                                    audio=self.audio, truth_found=truth_count(self.player.inventory))
        self._enter_overlay(screen, "core")
        self.audio.play("terminal_boot", volume=0.75)
        self.memory.record_interaction("core_terminal", "terminal")

    def _on_core_choice(self, choice: str) -> None:
        inv = self.player.inventory
        event = self.core_terminal.choose(choice, inv)
        if event is None:
            self.audio.play("terminal_error", volume=0.8)
            return
        self.memory.record_interaction("core_terminal", "choice")
        if event == "ending:merge":
            self.runtime.extra["final_choice"] = "merge"
            inv.set_flag("final_choice:merge")
            ending = resolve_ending("merge", False, inv)
            self._close_overlay()
            if ending is not None:
                self._trigger_ending(ending)
            return
        if event in ("opened:purge", "opened:rewrite"):
            selected = "purge" if event == "opened:purge" else "rewrite"
            self.runtime.extra["final_choice"] = selected
            inv.set_flag("final_choice:" + selected)
            self.runtime.front_unlocked = True
            inv.set_flag("front_unlocked")
            try:
                self.world._apply_front_door()
            except Exception:
                pass
            self.ai.deactivate()
            self.audio.play("secret_open", volume=0.65)
            self.lighting.trigger_flicker(self.player.room_id or "core", 3.0, self.memory.clock)
            self._close_overlay()
            if selected == "purge":
                inv.set_flag("echo_purged")
                for speaker, text in STORY_LINES.get("echo_purge", []):
                    self.dialogue.say(text, speaker=speaker or "ECHO", style="echo", priority=2)
                for speaker, text in STORY_LINES.get("echo_deactivated", []):
                    self.dialogue.say(text, speaker=speaker, priority=1)
                self.audio.play("echo_retreat", position=tuple(self.ai.pos), volume=0.8)
            else:
                inv.set_flag("echo_rewritten")
                for speaker, text in STORY_LINES.get("echo_rewrite", []):
                    self.dialogue.say(text, speaker=speaker or "ECHO", style="echo", priority=2)
                self.dialogue.say("The front doors in the lobby are open. Leave.", priority=1)
                self.audio.play("whisper", volume=0.5)
            self._save_game("auto", silent=True)

    # ---- mirrors and flavor ------------------------------------------
    def _interact_flavor(self, focus) -> None:
        room = focus.room_id
        text = FLAVOR_LINES.get(room, "Nothing about it is quite where you left it.")
        self.dialogue.say(text, duration=max(3.0, 0.9 + len(text) * 0.05), priority=1)
        self.audio.play("whisper", position=focus.position, volume=0.35, max_distance=9.0)
        self.memory.record_interaction(focus.id, "flavor")

    # ==================================================================
    # Saving
    # ==================================================================
    def _build_save(self) -> dict:
        p = self.player
        inv = p.inventory
        room_id = p.room_id or self.last_room_id
        room_name = L.ROOMS[room_id].name if room_id in L.ROOMS else "Halden House"
        runtime = self.runtime.to_dict()
        runtime["extra"] = {str(k): str(v) for k, v in self.runtime.extra.items()}
        return {
            "player": p.to_dict(),
            "inventory": inv.to_dict(),
            "flags": sorted(inv.flags),
            "runtime": runtime,
            "chapter": self.chapters.chapter,
            "room_id": room_id,
            "room_name": room_name,
            "layer": int(p.layer),
            "playtime": float(self.playtime),
            "memory": self.memory.to_dict(),
            "ai": self.ai.to_dict(),
            "archive_terminal": self.archive_terminal.to_dict(),
            "core_terminal": self.core_terminal.to_dict(),
            "truth_count": truth_count(inv),
        }

    def _save_game(self, slot: str = "auto", silent: bool = True) -> bool:
        if self.player is None or self.world is None or self.mode not in ("playing", "paused", "overlay"):
            return False
        try:
            data = self._build_save()
            room_name = data.get("room_name", "Halden House")
            label = f"Chapter {data['chapter']} - {room_name}"
            self.save_manager.save(slot, data, label=label)
            return True
        except Exception as exc:
            print(f"[save] failed: {exc}")
            return False

    # ==================================================================
    # Horror director handlers
    # ==================================================================
    def _subscribe_events(self) -> None:
        self.bus.subscribe("anomaly:flicker", self._anomaly_flicker)
        self.bus.subscribe("anomaly:blackout", self._anomaly_blackout)
        self.bus.subscribe("anomaly:creak", self._anomaly_creak)
        self.bus.subscribe("anomaly:distant_steps", self._anomaly_distant_steps)
        self.bus.subscribe("anomaly:whisper", self._anomaly_whisper)
        self.bus.subscribe("anomaly:behind", self._anomaly_behind)
        self.bus.subscribe("anomaly:auto_door", self._anomaly_auto_door)
        self.bus.subscribe("anomaly:haunt_object", self._anomaly_haunt)
        self.bus.subscribe("anomaly:lure", self._anomaly_lure)

    def _now(self) -> float:
        return self.memory.clock if self.memory is not None else 0.0

    def _anomaly_flicker(self, room_id: str = "", **payload) -> None:
        if self.lighting is None or self.player is None:
            return
        room = room_id or self.player.room_id or self.last_room_id
        self.lighting.trigger_flicker(room, 2.6, self._now())

    def _anomaly_blackout(self, room_id: str = "", duration: float = 2.5, **payload) -> None:
        if self.lighting is None or self.player is None:
            return
        room = room_id or self.player.room_id or self.last_room_id
        self.lighting.blackout_room(room, duration, self._now())
        if room == (self.player.room_id or self.last_room_id):
            self.player.drain_stability(4.5)
            if self.hud is not None:
                self.hud.pulse_damage(0.25)
            self.audio.play("creak", position=self.player.position, volume=0.35, pitch=0.65)

    def _anomaly_creak(self, position=None, **payload) -> None:
        if position is None:
            return
        self.audio.play("creak", position=tuple(position), volume=0.85, max_distance=16.0)

    def _anomaly_distant_steps(self, position=None, count: int = 3, **payload) -> None:
        if position is None:
            return
        now = self._now()
        count = max(1, min(6, int(count)))
        px, py, pz = float(position[0]), float(position[1]), float(position[2])
        for i in range(count):
            jx = self._random.uniform(-0.25, 0.25)
            jz = self._random.uniform(-0.25, 0.25)
            self._step_queue.append((now + 0.36 * i, "distant_step", (px + jx, py, pz + jz), 0.7, self._random.uniform(0.82, 1.0)))

    def _update_scheduled_audio(self, now: float) -> None:
        if not self._step_queue:
            return
        remaining = []
        for due, name, pos, volume, pitch in self._step_queue:
            if due <= now:
                self.audio.play(name, position=pos, volume=volume, pitch=pitch, max_distance=18.0, random_pitch=0.08)
            else:
                remaining.append((due, name, pos, volume, pitch))
        self._step_queue = remaining

    def _anomaly_whisper(self, position=None, **payload) -> None:
        if position is None or self.player is None:
            return
        self.audio.play("whisper", position=tuple(position), volume=0.82, max_distance=12.0)
        if self.chapters.chapter >= 3:
            self.player.drain_stability(2.5)

    def _anomaly_behind(self, position=None, **payload) -> None:
        if self.player is None:
            return
        pos = tuple(position) if position is not None else self.player.position
        self.audio.play("behind_whisper", position=pos, volume=0.9, max_distance=9.0)
        self.player.drain_stability(4.5)
        if self.hud is not None:
            self.hud.pulse_damage(0.25)
        now = self._now()
        if now - self._memory_line_times.get("attention", -999.0) > 30.0:
            lines = STORY_LINES.get("mem_attention", [])
            if lines:
                if self.hud is not None:
                    self.hud.flash_memory("attention")
                self.dialogue.say(lines[0][1], speaker=lines[0][0] or "ECHO", style="echo", priority=2)
                self._memory_line_times["attention"] = now

    def _pick_auto_door(self, prefer_room: str = "", exclude_current: bool = False):
        if self.world is None or self.runtime is None or self.player is None:
            return None
        p = self.player
        current = p.room_id or self.last_room_id
        candidates = []
        for spec in L.REAL_DOORS:
            if spec.kind == "secret" or spec.id in ("d_core", "d_manager", "d_vault"):
                continue
            if self.runtime.door_locked(spec.id) or self.runtime.door_open(spec.id):
                continue
            visual = self.world.doors.get(spec.id)
            if visual is None:
                continue
            rooms = set()
            for node in spec.nodes():
                cell = self.grid.cells.get(node)
                if cell is not None:
                    rooms.add(cell.room_id)
            if exclude_current and current in rooms:
                continue
            cx, cz = visual.center
            base_y = visual.base_y
            dist = math.hypot(p.x - cx, p.z - cz) + abs(p.y - base_y)
            if dist < 2.0 or dist > 14.0:
                continue
            preferred = 0 if (prefer_room and prefer_room in rooms) else 1
            candidates.append(((preferred, dist), spec.id, (cx, base_y + 1.1, cz)))
        if not candidates:
            return None
        if prefer_room:
            preferred_only = [c for c in candidates if c[0][0] == 0]
            if preferred_only:
                candidates = preferred_only
            else:
                return None
        candidates.sort(key=lambda item: item[0])
        pick = self._random.choice(candidates[:3])
        return pick[1], pick[2]

    def _anomaly_auto_door(self, room_id: str = "", **payload) -> None:
        pick = self._pick_auto_door()
        if pick is None:
            return
        door_id, pos = pick
        if self.runtime.door_passable_by_echo(door_id) and not self.runtime.door_open(door_id):
            self.runtime.set_door_open(door_id, True)
            self.audio.play("door_open", position=pos, volume=0.8, max_distance=14.0)
            self._emit_noise(pos, 0.35, room_id or self.player.room_id, L.DOORS[door_id].layer, kind="door")
            if "door_self" not in self._flags_dialogue:
                self._flags_dialogue.add("door_self")
                lines = STORY_LINES.get("door_self", [])
                if lines:
                    self.dialogue.say(lines[0][1], priority=1)

    def _anomaly_haunt(self, exclude_room: str = "", **payload) -> None:
        if self.world is None or self.player is None:
            return
        current = self.player.room_id or self.last_room_id
        options = [h for h in L.HAUNT_LIST if h.room_id != exclude_room and h.room_id != current]
        if not options:
            return
        haunt = self._random.choice(options)
        if self.world.toggle_haunt(haunt.id):
            alt_x, alt_z, _rot = haunt.alternate
            base_y = L.BASEMENT_Y if L.ROOMS[haunt.room_id].layer == 1 else 0.0
            self.audio.play("creak", position=(alt_x, base_y + 0.5, alt_z), volume=0.65, max_distance=15.0, pitch=0.85)

    def _anomaly_lure(self, target_room: str = "", used_memory: bool = False, **payload) -> None:
        if self.player is None or self.runtime is None:
            return
        lines = STORY_LINES.get("mem_lure", [])
        if lines:
            self.dialogue.say(lines[0][1], priority=1)
        pick = None
        if target_room:
            pick = self._pick_auto_door(prefer_room=str(target_room))
        if pick is not None:
            door_id, pos = pick
            if self.runtime.door_passable_by_echo(door_id) and not self.runtime.door_open(door_id):
                self.runtime.set_door_open(door_id, True)
                self.audio.play("door_open", position=pos, volume=0.8, max_distance=15.0)
                self.audio.play("creak", position=pos, volume=0.55, max_distance=15.0, pitch=0.9)
                self._emit_noise(pos, 0.32, str(target_room), L.DOORS[door_id].layer, kind="door")
            return
        if target_room and target_room in L.ROOMS:
            cx, cz = L.room_center(target_room)
            layer = L.ROOMS[target_room].layer
            base_y = L.BASEMENT_Y if layer == 1 else 0.0
            now = self._now()
            for i in range(4):
                self._step_queue.append((now + 0.34 * i, "distant_step", (cx + self._random.uniform(-0.3, 0.3), base_y, cz + self._random.uniform(-0.3, 0.3)), 0.75, self._random.uniform(0.82, 1.0)))

    # ==================================================================
    # Quit
    # ==================================================================
    def _quit(self) -> None:
        if self.player is not None and self.mode in ("playing", "paused", "overlay"):
            self._save_game("auto", silent=True)
        try:
            self.audio.shutdown()
        except Exception:
            pass
        try:
            from ursina import application
            application.quit()
        except Exception:
            raise SystemExit
