"""Central configuration for ECHO — IT REMEMBERS YOU.

This module must not import Ursina. It is safe to import from tests and tools.
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
GAME_TITLE = "ECHO — IT REMEMBERS YOU"
VERSION = "1.0.0"
SAVE_VERSION = 3

DEFAULT_KEYBINDINGS: dict[str, str] = {
    "forward": "w",
    "backward": "s",
    "left": "a",
    "right": "d",
    "run": "left shift",
    "crouch": "c",
    "jump": "space",
    "interact": "e",
    "flashlight": "f",
    "inventory": "tab",
    "pause": "escape",
    "save": "f5",
}

KEYBIND_LABELS: dict[str, str] = {
    "forward": "Move forward",
    "backward": "Move backward",
    "left": "Strafe left",
    "right": "Strafe right",
    "run": "Run",
    "crouch": "Crouch",
    "jump": "Jump",
    "interact": "Interact / read",
    "flashlight": "Flashlight",
    "inventory": "Inventory & archive",
    "pause": "Pause",
    "save": "Save game",
}

RESERVED_KEYS = {"escape", "tab", "f5"}

GRAPHICS_QUALITY = {
    "low": {
        "label": "Low",
        "point_lights": 2,
        "fog_start": 2.5,
        "fog_end": 16.0,
        "particles": 14,
        "flashlight_range": 13.0,
        "flashlight_power": 2.4,
        "dpr": 0.6,
        "rain": 0,
        "ui_motion": False,
    },
    "medium": {
        "label": "Medium",
        "point_lights": 4,
        "fog_start": 3.0,
        "fog_end": 22.0,
        "particles": 28,
        "flashlight_range": 16.0,
        "flashlight_power": 2.8,
        "dpr": 0.8,
        "rain": 1,
        "ui_motion": True,
    },
    "high": {
        "label": "High",
        "point_lights": 5,
        "fog_start": 4.0,
        "fog_end": 28.0,
        "particles": 44,
        "flashlight_range": 19.0,
        "flashlight_power": 3.1,
        "dpr": 1.0,
        "rain": 1,
        "ui_motion": True,
    },
}

RESOLUTIONS: list[tuple[int, int]] = [(1024, 576), (1280, 720), (1600, 900), (1920, 1080)]


def default_data_dir() -> Path:
    """Per-user data folder. Override with ECHO_DATA_DIR on any platform."""
    override = os.environ.get("ECHO_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / "echo_it_remembers_you"
        return Path.home() / "AppData" / "Local" / "echo_it_remembers_you"
    base = os.environ.get("XDG_DATA_HOME")
    if base:
        return Path(base).expanduser() / "echo_it_remembers_you"
    return Path.home() / ".local" / "share" / "echo_it_remembers_you"


DATA_DIR = default_data_dir()
SAVE_DIR = DATA_DIR / "saves"
AUDIO_CACHE_DIR = DATA_DIR / "audio_cache"
SETTINGS_FILE = DATA_DIR / "settings.json"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class Settings:
    master_volume: float = 0.85
    music_volume: float = 0.70
    sfx_volume: float = 0.90
    mouse_sensitivity: float = 40.0
    invert_y: bool = False
    fov: float = 72.0
    graphics_quality: str = "medium"
    fullscreen: bool = False
    resolution: list[int] = field(default_factory=lambda: [1280, 720])
    vsync: bool = True
    head_bob: bool = True
    film_grain: bool = True
    subtitles: bool = True
    keybindings: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_KEYBINDINGS))

    def normalize(self) -> "Settings":
        """Clamp values and fill missing keys. Never raises on bad user data."""
        self.master_volume = _clamp(_to_float(self.master_volume, 0.85), 0.0, 1.0)
        self.music_volume = _clamp(_to_float(self.music_volume, 0.70), 0.0, 1.0)
        self.sfx_volume = _clamp(_to_float(self.sfx_volume, 0.90), 0.0, 1.0)
        self.mouse_sensitivity = _clamp(_to_float(self.mouse_sensitivity, 40.0), 5.0, 140.0)
        self.invert_y = bool(self.invert_y)
        self.fov = _clamp(_to_float(self.fov, 72.0), 55.0, 100.0)
        if self.graphics_quality not in GRAPHICS_QUALITY:
            self.graphics_quality = "medium"
        self.fullscreen = bool(self.fullscreen)
        self.vsync = bool(self.vsync)
        self.head_bob = bool(self.head_bob)
        self.film_grain = bool(self.film_grain)
        self.subtitles = bool(self.subtitles)
        try:
            w, h = int(self.resolution[0]), int(self.resolution[1])
            if not (640 <= w <= 7680 and 360 <= h <= 4320):
                raise ValueError
            self.resolution = [w, h]
        except Exception:
            self.resolution = [1280, 720]
        bindings = dict(DEFAULT_KEYBINDINGS)
        if isinstance(self.keybindings, dict):
            for action, key in self.keybindings.items():
                if action in bindings and isinstance(key, str) and key.strip():
                    bindings[action] = key.strip().lower()
        # Do not let two actions share the same key.
        seen: set[str] = set()
        for action in DEFAULT_KEYBINDINGS:
            key = bindings[action]
            if key in seen:
                bindings[action] = DEFAULT_KEYBINDINGS[action]
                key = bindings[action]
            seen.add(key)
        self.keybindings = bindings
        return self

    @property
    def quality(self) -> dict[str, Any]:
        return GRAPHICS_QUALITY.get(self.graphics_quality, GRAPHICS_QUALITY["medium"])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        if not isinstance(data, dict):
            return cls().normalize()
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: copy.deepcopy(v) for k, v in data.items() if k in allowed}).normalize()

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Settings":
        file_path = Path(path) if path else SETTINGS_FILE
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return cls.from_dict(data)
        except Exception:
            return cls().normalize()

    def save(self, path: str | Path | None = None) -> bool:
        file_path = Path(path) if path else SETTINGS_FILE
        tmp = file_path.with_suffix(file_path.suffix + ".tmp")
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2, sort_keys=True)
            os.replace(tmp, file_path)
            return True
        except Exception:
            try:
                tmp.unlink()
            except OSError:
                pass
            return False


def _to_float(value: Any, default: float) -> float:
    try:
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            return default
        return result
    except Exception:
        return default


def ensure_directories(data_dir: str | Path | None = None) -> None:
    base = Path(data_dir) if data_dir else DATA_DIR
    (base / "saves").mkdir(parents=True, exist_ok=True)
    (base / "audio_cache").mkdir(parents=True, exist_ok=True)
