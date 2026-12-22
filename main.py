"""ECHO — IT REMEMBERS YOU. Entry point.

Run:  ./.venv/bin/python main.py
"""
from __future__ import annotations

import argparse
import sys

from config import GAME_TITLE, Settings, ensure_directories

_game = None


def update() -> None:
    if _game is not None:
        _game.update()


def input(key) -> None:  # noqa: A001 - Ursina calls this module-level hook by name
    if _game is not None:
        _game.on_key(key)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="echo",
        description="ECHO - IT REMEMBERS YOU. A first-person psychological horror game.",
    )
    parser.add_argument("--safe", action="store_true", help="Start with low graphics quality, a small window and no audio.")
    parser.add_argument("--windowed", action="store_true", help="Force windowed mode for this run.")
    parser.add_argument("--fullscreen", action="store_true", help="Force fullscreen for this run.")
    parser.add_argument("--mute", action="store_true", help="Start with audio disabled for this run.")
    parser.add_argument("--no-audio", action="store_true", help="Do not initialize audio at all for this run.")
    parser.add_argument("--chapter", type=int, choices=(1, 2, 3, 4), default=None,
                        help="Debug: start a new game directly at this chapter.")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    global _game
    args = parse_args(argv)
    try:
        from panda3d.core import loadPrcFileData
    except Exception as exc:
        print(f"ECHO needs Panda3D (installed with Ursina). Import failed: {exc}", file=sys.stderr)
        return 1

    from config import DATA_DIR, SETTINGS_FILE
    ensure_directories(DATA_DIR)
    settings = Settings.load(SETTINGS_FILE)
    # Command line overrides apply to this run only unless the player saves settings in the menu.
    if args.safe:
        settings.graphics_quality = "low"
        settings.resolution = [1024, 576]
        settings.fullscreen = False
        settings.vsync = False
    if args.windowed:
        settings.fullscreen = False
    if args.fullscreen:
        settings.fullscreen = True
    settings.normalize()

    if args.no_audio or args.safe:
        loadPrcFileData("", "audio-library-name null")
    elif args.mute:
        loadPrcFileData("", "audio-library-name null")
    if not settings.vsync:
        loadPrcFileData("", "sync-video 0")
    if not settings.fullscreen:
        loadPrcFileData("", "win-origin 40 40")

    try:
        from ursina import Ursina, window, mouse, application, color
    except Exception as exc:
        print(f"ECHO could not import Ursina/Panda3D: {exc}", file=sys.stderr)
        return 1

    if args.safe:
        args.mute = True

    try:
        app = Ursina(
            title=GAME_TITLE,
            borderless=False,
            fullscreen=bool(settings.fullscreen),
            size=(int(settings.resolution[0]), int(settings.resolution[1])),
            vsync=bool(settings.vsync),
            development_mode=False,
            editor_ui_enabled=False,
            show_ursina_splash=False,
        )
    except Exception as exc:
        print(
            "ECHO could not open a window. This needs a graphical session with OpenGL support.\n"
            f"Details: {exc}",
            file=sys.stderr,
        )
        return 1

    try:
        window.color = color.black
    except Exception:
        pass
    try:
        window.exit_button.enabled = False
        window.fps_counter.enabled = False
        window.entity_counter.enabled = False
        window.collider_counter.enabled = False
        window.cog_button.enabled = False
    except Exception:
        pass
    try:
        mouse.visible = True
    except Exception:
        pass
    try:
        application.development_mode = False
    except Exception:
        pass

    try:
        from engine.game_manager import GameManager
    except RuntimeError as exc:
        if "X86_V2" in str(exc):
            print(
                "This CPU does not support x86-64-v2, so NumPy 2.4 or newer cannot load.\n"
                "Install the pinned versions again: ./.venv/bin/pip install -r requirements.txt",
                file=sys.stderr,
            )
        else:
            print(f"ECHO could not import its engine modules: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"ECHO could not import its engine modules: {exc}", file=sys.stderr)
        return 1
    _game = GameManager(app, settings, args)
    try:
        _game.start()
        app.run()
    except KeyboardInterrupt:
        print("ECHO closed by user (Ctrl+C).")
    finally:
        # Always release audio handles, also when the window is closed or startup fails.
        try:
            _game.audio.shutdown()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
