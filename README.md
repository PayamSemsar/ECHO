# ECHO — IT REMEMBERS YOU

A first-person psychological horror game written in Python with Ursina / Panda3D and NumPy.
Every room, piece of furniture, light, sound and screen is generated in code. There are no external
models, textures or audio files.

You wake in a sealed apartment in Halden House with no memory of how you arrived. Something in the
building watches how you move, what you look at, where you hide, which doors you open and when you
run. It learns those patterns. It remembers you.

---

## Requirements

- Linux (X11 or Wayland/XWayland) or Windows, with a working OpenGL 3.2+ driver and a desktop session
- 64-bit Python 3.10 or newer
- Audio device (optional: the game runs silently and prints one `[audio]` hint if none is available)
- Dependencies from `requirements.txt`:
  - `ursina>=8.0,<9` (brings Panda3D)
  - `numpy>=1.26,<2.4`
  - `pytest>=8,<10` (only for the test suite)

Built and tested with Python 3.12, Ursina 8.3.0, Panda3D 1.10.16 and NumPy 2.3.5
(the same pins work on Windows).

## Documentation

- [Install and troubleshoot (Linux and Windows)](docs/INSTALL.md)
- [Controls and gameplay](docs/CONTROLS_AND_GAMEPLAY.md)
- [Testing](docs/TESTING.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [License (MIT)](LICENSE)

NumPy 2.4 and newer need a CPU with the `x86-64-v2` instruction set (SSE4.2, POPCNT; about 2009
or later). On older x86-64 CPUs, NumPy fails to import with a `RuntimeError` that mentions
`X86_V2`. The `numpy<2.4` pin in `requirements.txt` keeps the game working on those CPUs. If
you already installed a newer NumPy in `.venv`, run `./.venv/bin/pip install -r requirements.txt`
again to downgrade it.

## Install and run (Linux)

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python main.py
```

If system Python blocks `pip`, keep using the `.venv` copy of pip as shown above.

### Install and run (Windows)

```bat
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

See [docs/INSTALL.md](docs/INSTALL.md) for first-run tips and sound, graphics and
driver troubleshooting on both systems.

### Command line options

| Option | Effect |
| --- | --- |
| `--safe` | Low graphics, 1024x576 window, no audio, no vsync. Best first try on modest hardware. |
| `--windowed` / `--fullscreen` | Override the saved display mode for this run. |
| `--mute` | Start with the audio library disabled for this run. |
| `--no-audio` | Skip audio initialization and sound generation entirely. |
| `--chapter {1,2,3,4}` | Start a New Game directly at that chapter (debug shortcut). |

Settings changed in the in-game menu are stored in `settings.json`; command line overrides only
apply to the current run unless you save the settings screen afterwards.

## Controls

| Action | Default key |
| --- | --- |
| Move | `W` `A` `S` `D` |
| Run | `Left Shift` |
| Crouch | `C` |
| Jump | `Space` |
| Interact / read / open | `E` |
| Flashlight | `F` |
| Inventory and archive | `Tab` |
| Pause | `Esc` |
| Save game | `F5` |
| Look | Mouse |

All actions except `Esc`, `Tab` and `F5` can be rebound in **Settings → Controls**. Mouse
sensitivity, inverted Y, FOV, sound volumes, subtitles and graphics quality are also configurable.
The archive and core terminals accept mouse clicks on their keypad and button elements.

## The house

- 17 rooms on two levels: ground floor apartments, lobby, corridors, stairwell, manager's office,
  electrical room, laundry, storage, boiler room and the basement underpass, archive and core.
- Doors that open and close with collision and sound, windows, furniture, lamps, mirrors, an
  electrical panel, a hidden bookcase passage and a fusable archive terminal.
- A custom GLSL lighting shader handles the flashlight cone, nearby lamps, fog, emergency
  flicker and blackout lighting without shadow maps. The CPU selects only the nearest few lights
  so each material has a small, fixed number of light slots.
- Procedural audio is synthesized once with NumPy into WAV files in the data directory and then
  played through Ursina/Panda3D with manual 3D distance attenuation and stereo panning. If audio
  cannot start, the game falls back to a silent no-op manager. On Linux, Panda3D needs OpenAL
  (`sudo apt install libopenal1`) and a working sound output device; do not use `--safe`,
  `--mute` or `--no-audio` when you want sound.

## How ECHO works

ECHO is an AI director and enemy, not a scripted jumpscare.

- **Perception is honest.** It uses distance, line-of-sight checks against the same collision map
  the player uses, sound events (footsteps, running, doors, objects, terminals) and its own memory.
  It does not read your input or your position through walls.
- **Memory persists.** It records which rooms you visit and how often, where you linger, which
  hiding places you use, how often you look behind, when you run, which doors you use and what you
  interact with. The memory is saved with the game.
- **Behaviour adapts.** Repeated hiding and looking behind make it suspicious of hiding spots and
  of open rooms behind you. Running gives it a louder trail. Flashlight discipline matters: light
  makes you easier to notice, but a bright beam held on ECHO can also repel it.
- **States.** Its finite state machine uses `DORMANT`, `OBSERVING`, `INVESTIGATING`, `SEARCHING`,
  `STALKING`, `HUNTING`, `ATTACKING` and `RETREATING`, with legal transitions, search paths and
  cooldowns.

## Chapters

1. **AWAKENING** — Apartment 1A. Find a light, read what the previous tenant left, and get the
   front door open.
2. **OBSERVATION** — The ground floor. ECHO begins watching. Find the manager's key, fuse the
   electrical panel and reach the archive.
3. **REFLECTION** — The basement. Solve the archive terminal, learn what Halden Institute did, and
   take the override cipher to the core.
4. **THE TRUTH** — The core terminal. Decide what should happen to ECHO, then live with it.

The objective tracker in the HUD always shows the current goal and a hint. Reading documents adds
them to the Archive tab of the inventory so you can reread them at any time.

## Endings

There are three endings with several variations:

- **Daybreak** — purge ECHO and walk out. It is a partial outcome unless you discovered enough of
  the truth first.
- **Reflection** — accept ECHO's offer to merge. This ends immediately.
- **Release** — the true ending. It requires the key truth documents and is only available when
  the rewrite option is unlocked at the core terminal.

Final choices, unlocked doors, read documents, ECHO's memory, terminals, pickups and chapter state
are all included in the save.

## Saving

- Autosaves happen after chapter transitions, important unlocks, terminal progress and choices.
- `F5` writes a manual save. Pause menu also offers save and load.
- **Continue** loads the most recent valid save.
- Saves are checksummed JSON written atomically. Corrupt or tampered slots are ignored instead of
  crashing the game, and a corrupt manual save does not destroy older slots.

Data location: `~/.local/share/echo_it_remembers_you/` on Linux (or
`$XDG_DATA_HOME/echo_it_remembers_you/`), and `%LOCALAPPDATA%\echo_it_remembers_you\`
on Windows (falling back to `%APPDATA%`).

- `settings.json` — settings and key bindings
- `saves/auto.json`, `saves/manual.json` — save slots
- `audio_cache/` — regenerated synthesized sound files

### Start error: `NumPy was built with baseline optimizations: (X86_V2)`

This means the CPU does not support x86-64-v2 and a NumPy 2.4+ wheel is installed. Fix it with:

```bash
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python main.py --safe
```

Set `ECHO_DATA_DIR=/some/path` to use a different folder.

## Graphics quality and performance

Presets are in **Settings → Graphics**:

| Preset | Point lights | Fog range | Flashlight range / power |
| --- | --- | --- | --- |
| Low | 2 | 2.5–16 m | 13 m / 2.4 |
| Medium | 4 | 3–22 m | 16 m / 2.8 |
| High | 5 | 4–28 m | 19 m / 3.1 |

The game is built for modest Linux hardware: low polygon baked meshes (static geometry batches),
no real-time shadows, no post-processing chain, a small fixed light count and cached audio.
Quality changes (light slots, fog distance, flashlight strength, ambient brightness) apply
immediately. FOV and volumes apply immediately too. Resolution, fullscreen and vsync changes
take effect on the next launch.

## Architecture

```
main.py                  CLI options, Panda3D PRC setup, Ursina init, global update/input hooks
config.py                Settings, key bindings, quality presets, paths (Ursina-free)
story/
  chapters.py            Chapter definitions, objectives and hints
  endings.py             Ending resolution and truth-document requirements
  narrative.py           Documents, items, dialogue lines, terminal text
player/
  controller.py          Kinematic character controller and collision resolution
  player.py              Health, composure, stamina, flashlight battery, look tracking
  interaction.py         Aim-assisted interaction focus selection
  inventory.py           Items, documents, flags
  camera_rig.py          First-person camera, head bob, crouch, downed effect
enemy/
  echo_memory.py         Behaviour memory and recall counters, saved with the game
  perception.py          Distance, line-of-sight and sound event handling
  state_machine.py       Legal state transitions and timers
  echo_ai.py             Director, navigation, searching, stalking, hunting, dialogue hooks
  echo_entity.py         Procedural ECHO model and animation
world/
  building_layout.py     Authoritative room, door, light, prop, pickup and interaction data
  room_generator.py      World grid, collision world, runtime flags
  mesh_builder.py        Procedural triangulated mesh builder
  objects.py             Procedural furniture and prop geometry
  lighting.py            Light runtime, nearest-light selection, custom GLSL shader
  world_generator.py     Builds the whole house, doors, fixtures, pickups, interactions
systems/
  save_manager.py        Checksummed atomic JSON saves
  puzzle_system.py       Archive keypad and core terminal state
  dialogue_system.py     Subtitles, speaker priority and queue
  event_system.py        Anomaly director (flicker, knock, phantom step, light changes)
engine/
  game_manager.py        Game modes, session lifecycle, input handling, endings, saves
  audio_manager.py       Sound synthesis, WAV cache, spatial playback, silent fallback
  input_manager.py       Rebinding and held-key helpers
ui/
  theme.py               Palette, screen base class, text wrapping
  main_menu.py           Title menu over a live 3D corridor diorama
  pause_menu.py          Pause screen
  settings_menu.py       Audio / controls / graphics tabs and key capture
  hud.py                 Objective, prompts, subtitles, vitals, ECHO status, cards, notices
  screens.py             Loading, document reader, inventory/archive, terminals, game over, ending
tests/                   Headless pytest suite (no Ursina window required)
```

## Tests

```bash
./.venv/bin/python -m pytest --tb=short -q
```

The headless suite covers story and ending rules, ECHO memory, perception and state machine,
world grid, collision, ramps and line of sight, player mechanics, terminal logic, save/load and
corrupt-save handling, audio synthesis, bad settings/save data, Windows/Linux data paths,
entity cleanup and shader fallback, and smoke generation of every layout prop and sound.

Tests that need the real Ursina window are marked `gui` and skipped by default. Run them on a
desktop machine with `./.venv/bin/python -m pytest --gui tests/test_gui_smoke.py`.
See [docs/TESTING.md](docs/TESTING.md) for details and the last recorded result.

## Verification status

This project was built and checked in a headless Linux VM without an OpenGL library or a display,
so the following is an honest account of what was and was not verified.

Verified here:

- `python -m compileall` over every source package
- 56 headless pytest tests pass; 1 GUI test is skipped without `--gui` (57 collected total)
- Headless construction and state updates of every UI screen using a stubbed Ursina API
- Headless integration runs through the real `GameManager` and world generator with a stubbed
  renderer: menu scene, new game, pickups, door unlocks, fuse and power, archive keypad, chapter
  transitions, pause/settings/save, inventory battery, all three endings, Continue/load, and
  Game Over → load
- Full synthesis of all 46 physical sounds into the WAV cache (no audio device needed)

Not verified here:

- Opening the real Ursina window, GPU shader compilation of the custom lighting shader, and the
  final on-screen appearance, layout and readability of the 3D world and UI (the new GUI smoke
  test opens the real window, but it needs a display and Ursina installed)
- Windows execution; the Windows data path is unit tested, but the game was not run on Windows
- Actual sound output through an audio device and perceived audio balance
- Frame rate and memory use on real hardware
- A full manual playthrough from the main menu with mouse and keyboard

If you hit a rendering issue on your machine, first run `./.venv/bin/python main.py --safe`.
If audio is silent, read the `[audio]` line in the terminal and see [docs/INSTALL.md](docs/INSTALL.md).
Known gaps and intentional limits are listed in [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## License

MIT. See [LICENSE](LICENSE).
