# ECHO Roadmap and Phase 0–1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Get the finished v1.0.0 build in front of a real player, then make the game's core promise — "it remembers you" — stronger with difficulty presets and memory that survives between runs.

**Architecture:** The game stays one Python process (Ursina / Panda3D) with pure-Python logic modules that tests can import without a window. Phase 0 adds no gameplay code: it publishes, verifies on real hardware and adds CI. Phase 1 adds one pure module (`systems/echo_profile.py`) and small, optional parameters in `config.py`, `enemy/echo_ai.py`, `systems/event_system.py` and `engine/game_manager.py`. Nothing in Phase 1 changes the save payload.

**Tech Stack:** Python 3.10+, Ursina 8 / Panda3D, NumPy, pytest. No other dependencies.

**Spec:** No product spec exists yet. `README.md` describes v1.0.0 as built. This document is the direction for what comes after it. Phases 2–5 are outlines only: write a spec and a separate plan per subsystem before building any of them.

## Global Constraints

- Dependencies: only `ursina>=8.0,<9`, `numpy>=1.26,<3`, `pytest>=8,<10`, plus the standard library.
- No external models, textures or audio files. All visuals and sound stay procedural.
- `config.py` must not import Ursina.
- All tests are headless pytest tests. No test opens a window or needs an audio device.
- `SAVE_VERSION` stays 3. The save payload shape must not change. A save written by v1.0.0 must load or fail with `SaveError`, never crash.
- Commands: tests `./.venv/bin/python -m pytest --tb=short -q`; compile check `./.venv/bin/python -m compileall -q main.py config.py story systems world player enemy engine ui`.
- Never state that a feature works until it ran. Headless tests cover logic only. Visual, audio and frame-rate results go in `docs/VERIFICATION.md`.
- Commit subjects are imperative: "Add difficulty presets", not "Added difficulty presets".

## Review Focus

Failure modes and inputs that no task's happy-path test covers, most likely first. Each one has a test in the task named beside it.

1. **Corrupt, tampered or newer-version `echo_profile.json`** — New Game must start with an empty memory, never crash or refuse to start. Tested in Task 4.
2. **Difficulty or long-memory setting changed with the settings menu during a run, then the setting screen closed** — ECHO and the director must use the new values at once, and changing difficulty twice must not compound the sight scale. Tested in Task 2.
3. **Old `settings.json` with no `difficulty` or `long_memory` key, or with an unknown difficulty name** — must load as `standard` difficulty and long memory on. Tested in Task 1.
4. **A v1.0.0 save (version 3, no new fields) loaded by the new build** — must load and play with the current settings. The save payload must still contain exactly the fields `_build_save` produces today. Tested in Task 1 and Task 5.
5. **Long memory disabled in Settings** — New Game must start with an empty memory and the ending must not write the profile file. Tested in Task 5.

---

## Where ECHO stands

- v1.0.0 source is committed locally as `d2a5280` (42 files). It is **not yet pushed**: `https://github.com/PayamSemsar/ECHO` is still empty and no GitHub credential is available in the build VM.
- Verified in the headless VM: `compileall`, 46 pytest tests, stub-Ursina UI and GameManager probes, synthesis of all 46 sounds.
- Never verified: opening the real window, the GLSL lighting shader on a GPU, audio through a real device, frame rate, and one full mouse-and-keyboard playthrough.
- Known unused hook: `EchoMemory.retention` is saved and loaded but nothing reads it. Do not build on it yet.

## Roadmap at a glance

| Phase | Question it answers | Exit criteria |
| --- | --- | --- |
| 0. Ship and see it | Does the game actually run and feel right? | Pushed to `main`, CI green, one full playthrough done on Linux, blocker bugs fixed, v1.0.1 tagged |
| 1. Remember you across runs | Why is ECHO different from other horror enemies? | Difficulty presets and cross-run memory shipped with tests |
| 2. Deeper horror | Why play a second time? | New Game+ cycle, remembered hiding spots, richer director, pattern journal |
| 3. Reach players | How do other people get it? | Standalone builds, GitHub Release, trailer and screenshots, optional Persian localization |
| 4. Grow the world | What comes after Halden House? | Data-driven custom houses or a prequel, decided by player feedback |

Do not start Phase 2 while Phase 0 is open. A bigger game that nobody has seen run is a bigger risk, not a better product. Do not rewrite it in another engine, add multiplayer, or chase realistic art assets before Phase 3.

---

## Phase 0 — Ship what exists and watch it run (do this first)

### Task 0.1: Push `d2a5280` to `main`

**Files:** none. Needs the GitHub secret `GITHUB_TOKEN`.

**Interfaces:** none.

- [ ] **Step 1: User creates the token.** Fine-grained PAT, Resource owner `PayamSemsar`, repository `PayamSemsar/ECHO`, permission Contents: Read and write. Save it as `GITHUB_TOKEN` in Freebuff Settings → Project settings → Secrets. Never paste it in chat.
- [ ] **Step 2: Confirm the secret is visible, without printing it.**

Run: `test -n "$GITHUB_TOKEN" && echo set || echo missing`
Expected: `set`

- [ ] **Step 3: Push using the environment variable, not a file.**

```bash
git push "https://x-access-token:${GITHUB_TOKEN}@github.com/PayamSemsar/ECHO.git" HEAD:refs/heads/main
```

- [ ] **Step 4: Verify the remote ref.**

Run: `git ls-remote https://github.com/PayamSemsar/ECHO.git refs/heads/main`
Expected: one line ending with `d2a5280f394281c8ac921b831b844b2d27dd07a7`.

If the token is not saved yet, stop here and tell the user. Do not guess credentials.

### Task 0.2: Continuous integration

**Files:**
- Create: `.github/workflows/tests.yml`
- Modify: `README.md` (add a CI badge line under the title)

**Interfaces:** none.

- [ ] **Step 1: Write the workflow.**

```yaml
name: tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.10", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - run: pip install -r requirements.txt
      - run: python -m compileall -q main.py config.py story systems world player enemy engine ui
      - run: python -m pytest --tb=short -q
```

- [ ] **Step 2: Verify locally that the two commands the workflow runs pass.**

Run: `./.venv/bin/python -m compileall -q main.py config.py story systems world player enemy engine ui && ./.venv/bin/python -m pytest --tb=short -q`
Expected: compileall silent, pytest reports all tests passed.

- [ ] **Step 3: Push and confirm the run.** On GitHub, open the Actions tab and check both matrix jobs are green. The workflow cannot be executed in this VM. If `pip install -r requirements.txt` fails on a runner for a missing system library, record the exact error and fix the workflow, not the requirements.

- [ ] **Step 4: Commit.**

```bash
git add .github/workflows/tests.yml README.md
git commit -m "Add CI workflow for tests and compile check"
```

### Task 0.3: Real-hardware verification and one full playthrough

**Files:**
- Create: `docs/VERIFICATION.md`
- Create: `docs/PLAYTEST.md`
- Modify: `README.md` ("Verification status" section gets the real results after this task)

**Interfaces:** none. This task is run by the user on a Linux desktop, not in the VM.

- [ ] **Step 1: First run on the user's machine.**

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python main.py --safe
```

- [ ] **Step 2: Fill `docs/VERIFICATION.md`** with one table: date, GPU and driver, desktop/compositor, Ursina/Panda3D version, and rows for window opens, custom lighting shader compiles, lamps and flashlight visible, main menu readable, audio output, average FPS on Low and High. Each row is PASS, FAIL or NOT TESTED with a sentence. If the shader fails, copy the Panda3D error text into the file.
- [ ] **Step 3: Play one full run** from New Game to an ending with mouse and keyboard. Log every bug in `docs/PLAYTEST.md` as a line: severity (blocker / major / minor), chapter and room, what happened, expected. Cover at least: each of the four chapters reaches its next one, save with F5, Continue, pause and settings, one chase, one game over and load, and one ending screen.
- [ ] **Step 4: Fix blockers and majors.** Each fix gets a regression test only when the cause is logic in a pure module; visual fixes are recorded in `docs/PLAYTEST.md` as retested on the named date.
- [ ] **Step 5: Commit.**

```bash
git add docs/VERIFICATION.md docs/PLAYTEST.md README.md
git commit -m "Record real-hardware verification and playtest results"
```

**Exit criteria for Phase 0:** both CI jobs green; `docs/VERIFICATION.md` has no FAIL row without a note; one full playthrough finished.

### Task 0.4: Tag and release v1.0.1

**Files:** none tracked. Creates a GitHub Release and asset.

- [ ] **Step 1: Bump `VERSION` in `config.py`** to `"1.0.1"` only after Task 0.3 fixes are in.
- [ ] **Step 2: Run the full check** (compileall and pytest commands from Global Constraints). Both must pass.
- [ ] **Step 3: Commit, tag, push.**

```bash
git add config.py
git commit -m "Release v1.0.1"
git tag -a v1.0.1 -m "ECHO v1.0.1"
git push origin main --tags
```

- [ ] **Step 4: Create the GitHub Release** for `v1.0.1` with `git archive --format=zip -o dist/ECHO-source.zip v1.0.1` attached and two screenshots from the playthrough in the release text. `dist/` is gitignored, so the zip is never committed.

---

## Phase 1 — Remember you across runs

Two features, both small enough to test headlessly:

1. **Difficulty presets** — Calm, Standard, Relentless. They scale ECHO's sight, the damage it deals and how often the director fires.
2. **Long memory** — after an ending, a reduced copy of this run's `EchoMemory` is merged into `echo_profile.json`. The next New Game seeds ECHO's memory from it, so it starts out already knowing your favourite rooms and doors. A player can turn this off.

### Task 1: Difficulty presets in `config.py`

**Files:**
- Modify: `config.py`
- Test: `tests/test_core.py`

**Interfaces:**
- Produces: `DIFFICULTY_PRESETS: dict[str, dict[str, Any]]` with keys `calm`, `standard`, `relentless`; each value has `label`, `sight_scale`, `damage_scale`, `director_interval_scale`.
- Produces: `Settings.difficulty: str = "standard"` and `Settings.difficulty_preset -> dict[str, Any]` (always a valid preset).
- Produces: `Settings.long_memory: bool = True`.

- [ ] **Step 1: Write the failing test in `tests/test_core.py`.**

```python
def test_difficulty_presets_and_long_memory_setting():
    from config import DIFFICULTY_PRESETS
    assert set(DIFFICULTY_PRESETS) == {"calm", "standard", "relentless"}
    calm, std, rel = (DIFFICULTY_PRESETS[k] for k in ("calm", "standard", "relentless"))
    assert calm["sight_scale"] < std["sight_scale"] < rel["sight_scale"]
    assert calm["damage_scale"] < std["damage_scale"] < rel["damage_scale"]
    assert calm["director_interval_scale"] > std["director_interval_scale"] > rel["director_interval_scale"]
    s = Settings().normalize()
    assert s.difficulty == "standard" and s.long_memory is True
    assert s.difficulty_preset == std
    # Old settings files have no difficulty key; unknown names fall back to standard.
    old = Settings.from_dict({"master_volume": 0.5})
    assert old.difficulty == "standard" and old.long_memory is True
    bad = Settings.from_dict({"difficulty": "nightmare", "long_memory": 0})
    assert bad.difficulty == "standard" and bad.long_memory is False
    assert Settings.from_dict(bad.to_dict()).difficulty == "standard"
```

- [ ] **Step 2: Run it and see it fail.**

Run: `./.venv/bin/python -m pytest tests/test_core.py::test_difficulty_presets_and_long_memory_setting -v`
Expected: FAIL with `ImportError: cannot import name 'DIFFICULTY_PRESETS'`.

- [ ] **Step 3: Implement in `config.py`.** Next to `GRAPHICS_QUALITY`:

```python
DIFFICULTY_PRESETS: dict[str, dict[str, Any]] = {
    "calm": {"label": "Calm", "sight_scale": 0.85, "damage_scale": 0.6, "director_interval_scale": 1.35},
    "standard": {"label": "Standard", "sight_scale": 1.0, "damage_scale": 1.0, "director_interval_scale": 1.0},
    "relentless": {"label": "Relentless", "sight_scale": 1.15, "damage_scale": 1.3, "director_interval_scale": 0.75},
}
```

Add `difficulty: str = "standard"` and `long_memory: bool = True` as fields of the `Settings` dataclass. In `Settings.normalize`, set `difficulty = "standard"` when it is not in `DIFFICULTY_PRESETS`, and `self.long_memory = bool(self.long_memory)`. Add the property `difficulty_preset` returning `DIFFICULTY_PRESETS.get(self.difficulty, DIFFICULTY_PRESETS["standard"])`.

- [ ] **Step 4: Run the test again.**
Expected: PASS. Then run the whole suite once: `./.venv/bin/python -m pytest --tb=short -q`.

- [ ] **Step 5: Commit.**

```bash
git add config.py tests/test_core.py
git commit -m "Add difficulty presets and long memory setting"
```

### Task 2: Apply difficulty in ECHO, the director and damage

**Files:**
- Modify: `enemy/echo_ai.py`, `systems/event_system.py`, `engine/game_manager.py`
- Test: `tests/test_enemy.py`, `tests/test_systems_audio.py`

**Interfaces:**
- `EchoAI.configure(self, chapter: int, difficulty: str = "standard") -> None` (existing method gains an optional argument; old calls keep working).
- `HorrorDirector.set_difficulty(self, difficulty: str) -> None`; unknown names use the standard scale; new attribute `self.interval_scale: float = 1.0`.
- `GameManager._hook_attack(self, health_damage: float, stability_damage: float)` multiplies both values by `self.settings.difficulty_preset["damage_scale"]`.

- [ ] **Step 1: Write the failing tests.**

In `tests/test_enemy.py`:

```python
def test_difficulty_scales_echo_sight_without_compounding(grid):
    ai, _runtime, _memory = _make_ai(grid, 2)
    base = ai.cfg.sight_range
    ai.configure(2, "calm")
    assert ai.cfg.sight_range == pytest.approx(base * 0.85)
    ai.configure(2, "relentless")
    assert ai.cfg.sight_range == pytest.approx(base * 1.15)
    ai.configure(2, "unknown-name")
    assert ai.cfg.sight_range == pytest.approx(base)
```

In `tests/test_systems_audio.py`:

```python
def test_director_difficulty_scales_intervals():
    d_std = HorrorDirector(EventBus(), rng=random.Random(42)); d_std.reset(2)
    d_calm = HorrorDirector(EventBus(), rng=random.Random(42)); d_calm.set_difficulty("calm"); d_calm.reset(2)
    d_rel = HorrorDirector(EventBus(), rng=random.Random(42)); d_rel.set_difficulty("relentless"); d_rel.reset(2)
    d_bad = HorrorDirector(EventBus(), rng=random.Random(42)); d_bad.set_difficulty("nope"); d_bad.reset(2)
    assert d_calm.timer > d_std.timer > d_rel.timer
    assert d_bad.timer == pytest.approx(d_std.timer)


def test_attack_damage_follows_difficulty(grid):
    gm = _bare_game_manager(grid)
    gm.rig = type("R", (), {"shake": 0.0})()
    gm.hud = type("H", (), {"pulse_damage": lambda self, v: None})()
    gm.dialogue = type("D", (), {"say": lambda self, *a, **k: None})()
    gm._flags_dialogue = set()
    gm.player.apply_damage = lambda hp, st: setattr(gm, "_applied", (hp, st))
    gm.settings.difficulty = "calm"
    gm._hook_attack(20.0, 10.0)
    assert gm._applied == pytest.approx((12.0, 6.0))
```

Note: the fake `rig`, `hud`, `dialogue` and the empty `_flags_dialogue` set keep `_hook_attack` on its first-dialogue-line branch, so no random or real UI is touched. Make sure `random`, `HorrorDirector` and `EventBus` are imported at the top of the test file.

- [ ] **Step 2: Run the new tests and see them fail.**
Expected: `TypeError: configure() takes 2 positional arguments but 3 were given`, and `AttributeError: 'HorrorDirector' object has no attribute 'set_difficulty'`.

- [ ] **Step 3: Implement.**

- `enemy/echo_ai.py`: import `DIFFICULTY_PRESETS` from `config`. In `configure`, build `cfg = self.cfg.for_chapter(self.chapter)`, then `if preset["sight_scale"] != 1.0: cfg = replace(cfg, sight_range=round(cfg.sight_range * preset["sight_scale"], 3))`, assign `self.cfg = cfg`, keep the rest unchanged. `for_chapter` reads `CHAPTER_CONFIG`, so repeated calls never compound.
- `systems/event_system.py`: import `DIFFICULTY_PRESETS` from `config`. In `set_difficulty`, store `self.interval_scale = float(DIFFICULTY_PRESETS.get(difficulty, DIFFICULTY_PRESETS["standard"])["director_interval_scale"])`. In `reset`, `on_chapter` and `update`, multiply the chosen `lo` and `hi` by `self.interval_scale` before calling `self.rng.uniform`.
- `engine/game_manager.py`:
  - `_begin_load`: `self.ai.configure(chapter, self.settings.difficulty)` and, before `self.director.reset(chapter)`, `self.director.set_difficulty(self.settings.difficulty)`.
  - `_on_chapter_started`: `self.ai.configure(chapter, self.settings.difficulty)`.
  - `_apply_settings`: `self.director.set_difficulty(settings.difficulty)`; if `self.ai is not None`: `self.ai.configure(self.ai.chapter, settings.difficulty)`.
  - `_hook_attack`: multiply `health_damage` and `stability_damage` by `self.settings.difficulty_preset["damage_scale"]` before `self.player.apply_damage`.
  - `_create_session`: `self.director.set_difficulty(self.settings.difficulty)` after creating the director is not needed there; do it in `_begin_new_game` right before `self.director.reset(chapter)`.

- [ ] **Step 4: Run both new tests and then the whole suite.**
Expected: all pass, including `tests/test_core.py::test_difficulty_presets_and_long_memory_setting`.

- [ ] **Step 5: Commit.**

```bash
git add enemy/echo_ai.py systems/event_system.py engine/game_manager.py tests/test_enemy.py tests/test_systems_audio.py
git commit -m "Scale ECHO, the director and damage by difficulty"
```

### Task 3: GAME tab in the settings menu

**Files:**
- Modify: `ui/settings_menu.py`
- Test: `tests/test_systems_audio.py`

**Interfaces:**
- Consumes: `DIFFICULTY_PRESETS`, `Settings.difficulty`, `Settings.long_memory` from Task 1.
- Produces: `SettingsMenu.TABS == (("audio", "AUDIO"), ("controls", "CONTROLS"), ("graphics", "GRAPHICS"), ("game", "GAME"))`; method `SettingsMenu._set_difficulty(self, key: str) -> None`.

- [ ] **Step 1: Update the failing test in `tests/test_systems_audio.py`.**

```python
assert SettingsMenu.TABS == (("audio", "AUDIO"), ("controls", "CONTROLS"), ("graphics", "GRAPHICS"), ("game", "GAME"))
```

- [ ] **Step 2: Run `./.venv/bin/python -m pytest tests/test_systems_audio.py::test_ui_helpers_and_constants -v`.** Expected: FAIL on the tuple.

- [ ] **Step 3: Implement in `ui/settings_menu.py`.**
  - Extend `TABS`. Four tabs fit: the existing x formula `self.left + 0.11 + i * 0.20` with width 0.175 stays inside the frame.
  - In `_build_content`, add a branch for `self.tab == "game"` that calls a new `_build_game_tab()`.
  - `_build_game_tab`: a row labelled `DIFFICULTY` at `y = 0.204` with three buttons from `DIFFICULTY_PRESETS` (label `.upper()`), `filled=(s.difficulty == key)`, `on_click` calling `self._set_difficulty(key)`. `_set_difficulty` mirrors `_set_quality`: set `self.settings.difficulty = key`, call `self._apply()`, `self._set_status(f"Difficulty set to {DIFFICULTY_PRESETS[key]['label']}.", True)`, then `self._build_content()`. Below it, a `LONG MEMORY` row with note text "ECHO keeps a reduced memory of finished runs for your next game." and the existing `_toggle` wired to `self.settings.long_memory = value`. `_apply` is called by `_toggle` already. No restart is needed for either setting.
  - Import `DIFFICULTY_PRESETS` from `config`.

- [ ] **Step 4: Run the test again and the whole suite.**
Expected: all pass. The GAME tab itself is UI: it is verified only by a stub-Ursina probe or a real run, and that result goes in `docs/VERIFICATION.md`.

- [ ] **Step 5: Commit.**

```bash
git add ui/settings_menu.py tests/test_systems_audio.py
git commit -m "Add GAME settings tab for difficulty and long memory"
```

### Task 4: The echo profile module

**Files:**
- Create: `systems/echo_profile.py`
- Modify: `config.py` (add `PROFILE_VERSION = 1` and `PROFILE_FILE = DATA_DIR / "echo_profile.json"`)
- Test: `tests/test_echo_profile.py`

**Interfaces:**
- Produces: `EchoProfile` with attributes `runs: int`, `looks_behind: int`, `run_time`, `walk_time`, `crouch_time: float`, and dict weights `hide_rooms`, `room_visits`, `door_usage`, `escape_routes: dict[str, float]`, `transitions: dict[str, dict[str, float]]`; property `has_history -> bool` (`runs > 0`); `merge(self, memory, decay: float = 0.5, cap: float = 60.0) -> None`; `seed_memory(self, memory, share: float = 0.25) -> None`; `to_dict() -> dict`; `EchoProfile.from_dict(data) -> EchoProfile`.
- Produces: `EchoProfileStore(path)` with `load() -> EchoProfile` (never raises; returns an empty profile on any problem) and `save(profile) -> bool`.
- Consumes: `EchoMemory` fields `looks_behind`, `run_time`, `walk_time`, `crouch_time`, `hide_rooms`, `room_visits`, `door_usage`, `transitions`, `escape_routes` (see `enemy/echo_memory.py`).

- [ ] **Step 1: Write the failing tests in `tests/test_echo_profile.py`.**

```python
from enemy.echo_memory import EchoMemory
from systems.echo_profile import EchoProfile, EchoProfileStore


def _memory():
    m = EchoMemory()
    m.looks_behind = 8
    m.run_time, m.walk_time, m.crouch_time = 30.0, 60.0, 5.0
    m.room_visits.update({"corridor": 6, "apt1a": 3})
    m.hide_rooms.update({"apt1a": 2})
    m.door_usage.update({"d_lobby": 4})
    m.transitions["corridor"]["apt1a"] = 2
    m.escape_routes["corridor>apt1a|d_lobby"] = 2
    return m


def test_profile_merge_decays_then_accumulates():
    p = EchoProfile()
    assert p.has_history is False
    p.merge(_memory())
    assert p.runs == 1 and p.has_history
    assert p.room_visits["corridor"] == 6 and p.looks_behind == 8
    assert p.transitions["corridor"]["apt1a"] == 2
    p.merge(_memory())
    assert p.runs == 2
    assert p.room_visits["corridor"] == pytest.approx(6 * 0.5 + 6)
    assert p.door_usage["d_lobby"] == pytest.approx(4 * 0.5 + 4)
    assert p.looks_behind == int(8 * 0.5) + 8
    for _ in range(40):
        p.merge(_memory())
    assert p.room_visits["corridor"] <= 60.0 and p.looks_behind <= 60


def test_profile_seed_shares_a_fraction_and_is_read_only():
    p = EchoProfile()
    p.merge(_memory())
    before = p.to_dict()
    m = EchoMemory()
    p.seed_memory(m, share=0.25)
    assert m.room_visits["corridor"] >= 1
    assert m.hide_rooms["apt1a"] == 1 and m.door_usage["d_lobby"] == 1
    assert m.looks_behind == 2
    assert m.run_time == pytest.approx(7.5)
    assert all(isinstance(v, int) for v in m.room_visits.values())
    empty = EchoMemory()
    EchoProfile().seed_memory(empty)
    assert not empty.room_visits and empty.looks_behind == 0
    assert p.to_dict() == before


def test_profile_store_roundtrip_and_tamper(tmp_path):
    path = tmp_path / "echo_profile.json"
    store = EchoProfileStore(path)
    assert store.load().runs == 0
    p = EchoProfile(); p.merge(_memory())
    assert store.save(p) is True
    loaded = store.load()
    assert loaded.runs == 1 and loaded.room_visits["corridor"] == 6
    path.write_text(path.read_text(encoding="utf-8").replace('"corridor": 6', '"corridor": 99'), encoding="utf-8")
    assert store.load().runs == 0
    path.write_text("{not json", encoding="utf-8")
    assert store.load().runs == 0
    path.write_text('{"meta": {"version": 99, "checksum": "x"}, "data": {}}', encoding="utf-8")
    assert store.load().runs == 0


def test_profile_from_bad_dict_is_empty():
    for bad in (None, [], {"runs": "many"}, {"room_visits": "x", "runs": -3}):
        p = EchoProfile.from_dict(bad)
        assert p.runs == 0 and p.room_visits == {}
```

- [ ] **Step 2: Run the tests.** Expected: FAIL with `ModuleNotFoundError: No module named 'systems.echo_profile'`.

- [ ] **Step 3: Implement `systems/echo_profile.py`.**
  - `merge`: multiply every existing weight (including nested `transitions`) by `decay`, add the new run's values, clamp each weight with `min(cap, ...)`; `looks_behind = min(int(cap), int(self.looks_behind * decay) + int(memory.looks_behind))`; the three time totals are decayed and summed without a cap; `runs += 1`. Treat memory values with `int(v)` for count dicts.
  - `seed_memory`: for each count dict, for every non-zero weight set `memory.<field>[key] = memory.<field>.get(key, 0) + max(1, int(round(weight * share)))`; add `memory.looks_behind = max(1, int(round(self.looks_behind * share)))` when `self.looks_behind > 0`; add `* share` to the three time totals; create no keys for zero weights; never write to `self`.
  - `to_dict` returns plain JSON-safe dicts; `from_dict` ignores anything that is not the right type or is negative, and returns an empty profile on bad input.
  - File format: `{"meta": {"version": PROFILE_VERSION, "game": "echo_it_remembers_you", "checksum": sha256}, "data": profile.to_dict()}`. Checksum is sha256 of the compact sorted JSON of the payload with `meta.checksum` removed (same idea as `SaveManager._checksum`). `save` writes to `path + ".tmp"`, fsyncs and `os.replace`s; returns False on any exception. `load` returns an empty profile if the file is missing, unreadable, not matching the checksum, has `version != PROFILE_VERSION`, or `from_dict` cannot read `data`.
  - Keep the module Ursina-free.

- [ ] **Step 4: Run the four new tests and the whole suite.** Expected: all pass.

- [ ] **Step 5: Commit.**

```bash
git add systems/echo_profile.py config.py tests/test_echo_profile.py
git commit -m "Add persistent ECHO profile store"
```

### Task 5: Wire long memory into runs, endings and the title screen

**Files:**
- Modify: `engine/game_manager.py`, `story/narrative.py`, `ui/main_menu.py`
- Test: `tests/test_echo_profile.py` (two new tests on helper methods)
- Verify manually later: `docs/VERIFICATION.md` (new-game line and title text are UI)

**Interfaces:**
- Produces: `GameManager._seed_long_memory(self) -> bool` (True when memory was seeded from a profile with history; False when long memory is off, the profile is empty or the file is unusable).
- Produces: `GameManager._remember_run(self) -> bool` (True when the finished run was merged and saved into the profile).
- Produces: `MainMenu(callbacks, save_info=None, save_error="", audio=None, profile_runs: int = 0)`.
- Produces: `STORY_LINES["long_memory"] = [("ECHO", "You have been here before. I remember what you taught me.")]`.

- [ ] **Step 1: Write the failing tests in `tests/test_echo_profile.py`.**

```python
from config import Settings
from engine.game_manager import GameManager
from systems.save_manager import SaveManager


def _bare_gm(tmp_path, long_memory=True):
    gm = GameManager.__new__(GameManager)
    gm.settings = Settings().normalize()
    gm.settings.long_memory = long_memory
    gm.memory = _memory()
    gm.profile_store = EchoProfileStore(tmp_path / "echo_profile.json")
    return gm


def test_long_memory_seed_and_record(tmp_path):
    gm = _bare_gm(tmp_path)
    fresh = EchoMemory(); gm.memory = fresh
    assert gm._seed_long_memory() is False and fresh.looks_behind == 0
    gm.memory = _memory()
    assert gm._remember_run() is True
    second = _bare_gm(tmp_path)
    second.memory = EchoMemory()
    assert second._seed_long_memory() is True
    assert second.memory.room_visits["corridor"] >= 1
    off = _bare_gm(tmp_path, long_memory=False)
    off.memory = EchoMemory()
    assert off._seed_long_memory() is False
    off.memory = _memory()
    assert off._remember_run() is False
    assert off.profile_store.load().runs == 1  # only the first run was saved


def test_save_payload_shape_is_unchanged():
    grid = WorldGrid()
    gm = _bare_game_manager(grid)
    keys = set(gm._build_save())
    assert keys == {"player", "inventory", "flags", "runtime", "chapter", "room_id", "room_name", "layer",
                    "playtime", "memory", "ai", "archive_terminal", "core_terminal", "truth_count"}
```

Add `from systems.save_manager import SaveManager` only if used; drop unused imports. `_bare_game_manager` and `WorldGrid` already exist in `tests/test_systems_audio.py`, so either import them from there or copy the six-line fixture into `tests/test_echo_profile.py` (prefer copying to keep test files independent).

- [ ] **Step 2: Run the new tests.** Expected: FAIL with `AttributeError: '_seed_long_memory'`.

- [ ] **Step 3: Implement.**
  - `GameManager.__init__`: `self.profile_store = EchoProfileStore(config.PROFILE_FILE)` next to `self.save_manager`.
  - `_remember_run`: if not `self.settings.long_memory` or `self.memory is None`, return False. Load the profile, `merge(self.memory)`, return `self.profile_store.save(profile)`; wrap in try/except and return False on error.
  - `_seed_long_memory`: if not `self.settings.long_memory` or `self.memory is None`, return False. Load the profile; if not `profile.has_history`, return False; `profile.seed_memory(self.memory)` and return True.
  - `_begin_new_game`: after `_create_session()` and after `self.chapters.set_chapter(chapter)`, if `self._seed_long_memory()` and `chapter == 1`, say the `STORY_LINES["long_memory"]` line with `speaker="ECHO", style="echo", priority=1`.
  - `_trigger_ending`: right after the early-return guard, call `self._remember_run()`. Endings are the only place a run is recorded.
  - `_show_main_menu`: before creating the menu, `runs = self.profile_store.load().runs` in a try/except that falls back to 0, and pass `profile_runs=int(runs)` to `MainMenu(...)` as a keyword argument.
  - `ui/main_menu.py`: add `profile_runs: int = 0` to `__init__`. In the branch where `save_info is None` and `save_error` is empty, show `f"IT REMEMBERS {profile_runs} PREVIOUS CYCLE{'S' if profile_runs != 1 else ''}"` when `profile_runs > 0`, else keep `"NO RECORDED CYCLES YET"`.
  - `story/narrative.py`: add the `long_memory` key to `STORY_LINES`.
  - No change to `SAVE_VERSION` or `_build_save`.

- [ ] **Step 4: Run the test file, then the whole suite and compileall.**
Expected: all pass, including `test_narrative_content_is_complete` and `test_save_payload_shape_is_unchanged`.

- [ ] **Step 5: Commit.**

```bash
git add engine/game_manager.py story/narrative.py ui/main_menu.py tests/test_echo_profile.py
git commit -m "Carry ECHO's memory across runs"
```

**Phase 1 exit criteria:** full suite green; `docs/VERIFICATION.md` gets three new rows from a real run: a second New Game starts with ECHO already knowing your rooms, the title menu counts your cycles, and turning Long Memory off makes New Game start cold.

---

## Phase 2 — Deeper horror, reason to replay (outline only)

Write a spec first; split into separate plans per item.

- **New Game+ ("Cycle 10"):** after any ending, offer a harder cycle with the full profile (not a 25% share) seeded into ECHO and a small extra document. Needs a spec for what carries over.
- **Remembered hiding spots:** `EchoProfile.hide_cells` was left out of Phase 1 on purpose. Add it together with AI search that checks favourite cells first, and a test proving ECHO still finds them only through its memory, never the live player position.
- **Director 2.0:** escalation arcs (quiet → pressure → release) per chapter, two or three new anomaly kinds (phone ring, radio static, knocking sequence), using existing audio synthesis.
- **Pattern journal:** a title-menu screen showing "what it knows" from the profile, separate from the ending screen.
- **Combat/agency review:** playtest data first. Add a defensive item or a reason to hide only if Phase 0 playtests show players want it.

## Phase 3 — Reach players (outline only)

- Standalone builds (PyInstaller one-folder for Linux x86_64, then Windows if someone can test it), uploaded to GitHub Releases.
- A 60–90 second trailer and four screenshots from a real run. Recruit 3–5 outside players and log their blind playthroughs.
- Gamepad support and a first-run controls card.
- Persian localization: needs a bundled font with Arabic-script glyphs and right-to-left text in `ui/theme.py`; this breaks the "no external assets" rule for one font file. Decide that explicitly in the spec. It is the only localization worth doing first because the author can review it.
- An itch.io page before Steam. Steam needs a paid partner account and its own integration work.

## Phase 4 — Grow the world (outline only)

- **Data-driven houses:** the building layout is already data (`world/building_layout.py`). Turn it into a documented JSON room/door/prop format so other people can build houses and share them.
- **A prequel or side story:** Halden Institute's 1979 experiment (the archive terminal already hints at it), as a separate chapter pack reusing the engine.
- Pick one of these based on what players ask for after Phase 3. Do not build both.
