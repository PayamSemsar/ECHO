# Testing ECHO

The suite is split into two groups so tests stay useful on machines without a screen.

## Headless suite (default)

No window, GPU or audio device is needed.

```bash
# Linux
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python -m pytest --tb=short -q

# Windows
.venv\Scripts\python -m pytest --tb=short -q
```

Compile check:

```bash
./.venv/bin/python -m compileall -q main.py config.py story systems world player enemy engine ui tests
```

## GUI suite (`--gui` flag)

Tests marked `gui` open the real Ursina window and need a display, an OpenGL driver
and the installed Ursina package. They are skipped by default.

```bash
./.venv/bin/python -m pytest --gui tests/test_gui_smoke.py
```

The flag and marker are defined in `conftest.py` and `pytest.ini`. `tests/test_gui_smoke.py`
starts the real game window in a subprocess with `--safe`-like settings, checks that
the main menu loads, starts a new game, pauses, resumes, returns to the menu and quits.
It uses a temporary data folder and does not touch your saves.

## What the headless suite covers

| File | Area |
| --- | --- |
| `tests/test_core.py` | Settings validation and persistence, chapters, objectives, endings, ECHO memory, state machine. |
| `tests/test_world_player.py` | World grid and rooms, door/path connectivity, line of sight, ramp, layer collision, movement, stamina, hiding, flashlight, look-behind, interaction selection, inventory, every layout prop builds. |
| `tests/test_enemy.py` | Chapter 2 observation, sight and light repel, noise and wall rules, memory-driven search, chapter 4 hunt/attack, AI save round-trip, memory hook timers. |
| `tests/test_systems_audio.py` | Save integrity and tampering, dialogue queue, terminals and fuse, event bus and director, synthesis of all 46 sounds, spatial audio, missing audio device no-op, key rebinding, prompts, save payload shape. |
| `tests/test_audit.py` | Windows/Linux/override data paths, bad settings JSON, failed writes clean up temp files, damaged player/AI/terminal save data, audio hint text, world destroy frees entities and fixtures, shader fallback to unlit. |

## Last result in the build VM (headless Linux, no display, no audio device)

```
57 collected: 56 passed, 1 skipped (the GUI smoke test, skipped without --gui)
compileall: passed
```

## What these tests cannot prove

- That the real Ursina window opens and looks right.
- That the GLSL lighting shader compiles and produces correct light on a specific GPU.
- That sound is audible through a real audio device and is balanced correctly.
- Real frame rate, memory use over hours, mouse feel and a full manual playthrough.

Use `pytest --gui` and a manual run with `./.venv/bin/python main.py` on a desktop
machine for those. Record what you saw in your bug report.
