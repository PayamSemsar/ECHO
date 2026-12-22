"""GUI smoke test. Needs a real display, an OpenGL driver and Ursina installed.

Run on a desktop machine with:
    ./.venv/bin/python -m pytest --gui tests/test_gui_smoke.py

Without --gui this file is skipped by conftest.py. It is not part of the
headless suite and cannot run in a VM without a display.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.gui

ROOT = Path(__file__).resolve().parents[1]

_SCRIPT = textwrap.dedent(
    """
    import os
    import sys
    import types

    os.environ["ECHO_DATA_DIR"] = sys.argv[1]

    from config import Settings, ensure_directories, DATA_DIR
    import config
    ensure_directories(DATA_DIR)

    from ursina import Ursina, application

    app = Ursina(
        title="ECHO GUI smoke test",
        borderless=False,
        fullscreen=False,
        size=(1024, 576),
        vsync=False,
        development_mode=False,
        editor_ui_enabled=False,
        show_ursina_splash=False,
    )

    from engine.game_manager import GameManager

    args = types.SimpleNamespace(safe=True, windowed=True, fullscreen=False, mute=True, no_audio=True, chapter=1)
    settings = Settings().normalize()
    settings.graphics_quality = "low"
    gm = GameManager(app, settings, args)
    gm.start()
    for _ in range(20):
        gm.update()
        application.base.taskMgr.step()
    assert gm.mode == "menu", gm.mode

    gm._request_new_game()
    for _ in range(90):
        gm.update()
        application.base.taskMgr.step()
    assert gm.mode == "playing", "game did not reach the playing state: %s" % gm.mode

    gm._pause_game()
    assert gm.mode == "paused"
    gm._resume_game()
    assert gm.mode == "playing"

    gm._return_to_menu(save_first=False)
    for _ in range(20):
        gm.update()
        application.base.taskMgr.step()
    assert gm.mode == "menu"
    gm._quit()
    print("GUI_SMOKE_OK")
    """
)


def test_real_window_starts_menu_and_new_game():
    pytest.importorskip("ursina")
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory() as data_dir:
        proc = subprocess.run(
            [sys.executable, "-c", _SCRIPT, data_dir],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    assert "GUI_SMOKE_OK" in proc.stdout
