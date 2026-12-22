"""Configurable input bindings for keyboard actions. Uses a held_keys dict supplied by Ursina."""
from __future__ import annotations

from config import DEFAULT_KEYBINDINGS, KEYBIND_LABELS, RESERVED_KEYS


def normalize_key(key: str) -> str:
    return str(key).strip().lower()


class InputManager:
    def __init__(self, held_keys: dict | None = None) -> None:
        self.held_keys = held_keys if held_keys is not None else {}
        self.bindings: dict[str, str] = dict(DEFAULT_KEYBINDINGS)

    def apply_settings(self, settings) -> None:
        bindings = dict(DEFAULT_KEYBINDINGS)
        if isinstance(getattr(settings, "keybindings", None), dict):
            for action, key in settings.keybindings.items():
                if action in bindings and isinstance(key, str) and key.strip():
                    bindings[action] = normalize_key(key)
        self.bindings = bindings

    def key_for(self, action: str) -> str:
        return self.bindings.get(action, DEFAULT_KEYBINDINGS.get(action, ""))

    def label_for(self, action: str) -> str:
        return KEYBIND_LABELS.get(action, action.title())

    def down(self, action: str) -> bool:
        return bool(self.held_keys.get(self.key_for(action), 0))

    def move_axes(self) -> tuple[float, float]:
        x = (1.0 if self.down("right") else 0.0) - (1.0 if self.down("left") else 0.0)
        z = (1.0 if self.down("forward") else 0.0) - (1.0 if self.down("backward") else 0.0)
        return x, z

    def try_rebind(self, settings, action: str, new_key: str) -> tuple[bool, str]:
        """Rebind an action. Refuses menu-reserved keys and duplicates.

        Returns (success, message). On success the settings object is updated.
        """
        if action not in DEFAULT_KEYBINDINGS:
            return False, "Unknown action."
        key = normalize_key(new_key)
        if not key or key.endswith(" up") or key.endswith(" down"):
            return False, "That key cannot be bound."
        if key in RESERVED_KEYS:
            return False, f"'{key.title()}' is reserved for menus."
        for other, bound in settings.keybindings.items():
            if other != action and bound == key:
                return False, f"That key is already used by {KEYBIND_LABELS.get(other, other)}."
        settings.keybindings[action] = key
        settings.normalize()
        self.apply_settings(settings)
        return True, f"{KEYBIND_LABELS.get(action, action)} is now {key.title()}."
