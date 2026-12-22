# Contributing to ECHO

Thanks for helping. Keep changes small, testable and honest about what was verified.

## Rules

- Use only Python 3.10+, the standard library, `ursina>=8.0,<9`, `numpy>=1.26,<2.4`
  and `pytest>=8,<10`. Do not add heavy packages or asset files.
- All visuals and sounds stay procedural (generated in code).
- `config.py` and the logic modules under `story/`, `systems/`, `player/`, `enemy/`
  and `world/` must stay importable without Ursina. Keep Ursina calls inside functions
  or behind the existing lazy imports.
- Never commit secrets, tokens, `.env` files, saves, audio caches or virtual environments.
- Do not claim that a visual or audio feature works unless you ran the game on a
  machine with a display and an audio device.

## Development setup

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

On Windows:

```bat
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

## Before you commit

Run the same checks as CI would:

```bash
./.venv/bin/python -m pytest --tb=short -q
./.venv/bin/python -m compileall -q main.py config.py story systems world player enemy engine ui tests
```

On a desktop machine with a display, also run the real-window smoke test:

```bash
./.venv/bin/python -m pytest --gui tests/test_gui_smoke.py
```

All headless tests must pass. GUI tests are skipped by default with `--gui` absent.

## Code style

- 4 spaces, type hints on public functions, short docstrings on modules and non-obvious helpers.
- Pure logic in plain functions/dataclasses; Ursina-facing code only in the
  `*Generator`, `LightingManager`, `CameraRig`, `EchoEntity`, `AudioManager` playback
  and `ui/` modules.
- New gameplay rules need a headless test in `tests/`.
- User-facing settings or save-format changes must be backward compatible, or bump
  `SAVE_VERSION` and handle older files with `SaveError` (never crash).

## Commit messages

Use the imperative mood: `Fix door hinge direction`, not `Fixed door hinge direction`.
One topic per commit. Explain *why* in the body when it is not obvious.

## Bugs and reports

Please include:

1. Your OS, Python version, Ursina and NumPy versions (`pip freeze`).
2. The exact command you ran (`main.py` or `main.py --safe`).
3. The terminal output, especially lines starting with `[audio]`, `[graphics]`,
   `[save]`, `[game]` or `[director]`.
4. Whether sound works in another application, and whether `glxinfo | grep "OpenGL version"`
   (Linux) reports OpenGL 3.2 or newer.

## License

By contributing you agree that your contributions are licensed under the MIT License
in `LICENSE`.
