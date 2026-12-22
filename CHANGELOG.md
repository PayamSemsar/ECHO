# Changelog

All notable changes to ECHO — IT REMEMBERS YOU are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased] — 2026-12-20

### Audit and hardening

- **Cross-platform data folder.** `config.default_data_dir()` now uses
  `%LOCALAPPDATA%\echo_it_remembers_you` (or `%APPDATA%`) on Windows and keeps
  `$XDG_DATA_HOME/echo_it_remembers_you` or `~/.local/share/echo_it_remembers_you`
  on Linux. `ECHO_DATA_DIR` still overrides both.
- **Safe loading of damaged saves.** Player, ECHO AI and terminal loaders now convert
  saved numbers defensively. Bad values fall back to defaults instead of failing the load.
- **Atomic settings and save writes clean up after a failure.** A failed write no
  longer leaves a `.tmp` file behind.
- **Real entity cleanup between sessions.** `WorldGenerator.destroy()` and
  `EchoEntity.destroy()` now destroy Ursina entities and clear fixture, pickup, haunt
  and screen references. This fixes a memory leak on long sessions with many
  menu → game → menu cycles.
- **Shader fallback.** If the custom GLSL lighting shader cannot be built, the game
  prints a clear `[graphics]` message in the terminal and falls back to the unlit
  shader instead of failing to start.
- **Audio fallback message.** When audio is requested but no backend is available,
  the terminal now prints a plain hint (including `sudo apt install libopenal1` on
  Linux). The game continues silently and does not crash.
- **Smaller cleanup.** Removed dead code (`WorldGrid._noop`, unused FOV term,
  unused lighting `restore`), replaced `__import__("math")` in the HUD, renamed the
  pause button to `LOAD LAST SAVE`, and made Ctrl+C during `app.run()` exit cleanly.

### Fixed

- Document reader title now uses dark ink on the paper sheet instead of the light
  default colour (readability).
- Save/load: corrupt `position`, `yaw`, `health`, `inventory`, `node` and similar
  fields no longer break the load flow.

### Tests and documentation

- Added `tests/test_audit.py` with 8 headless regression tests.
- Added `conftest.py` with a `--gui` flag and `gui` marker. GUI-only tests live in
  `tests/test_gui_smoke.py` and are skipped unless `--gui` is passed.
- Added `LICENSE`, `CHANGELOG.md`, `CONTRIBUTING.md`, `docs/INSTALL.md`,
  `docs/CONTROLS_AND_GAMEPLAY.md`, `docs/TESTING.md` and `docs/KNOWN_LIMITATIONS.md`.
- Updated `README.md` for Windows support, documentation links and honest
  verification status.

## [1.0.0] — 2026-12-16

- Complete playable game: 17 rooms over two floors, four chapters, three endings,
  procedural models and synthesised audio, ECHO memory and state machine,
  checksummed saves, settings with quality presets and rebindable keys.
- Graphics/audio/doors/subtitle fixes from the previous round: hinged doors, live
  quality changes, named-uniform lighting shader, Ursina 8.3 audio playback fix,
  subtitle visibility fix, sofa and lamp geometry fixes.
