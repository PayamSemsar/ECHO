"""Title screen: ECHO — IT REMEMBERS YOU."""
from __future__ import annotations

import math

from config import VERSION
from ui.theme import Screen


class MainMenu(Screen):
    def __init__(self, callbacks: dict, save_info: dict | None = None, save_error: str = "", audio=None) -> None:
        super().__init__(audio=audio, z=-0.55, name="main_menu")
        self.callbacks = callbacks
        a = self.aspect
        # Full dark veil over the live title diorama.
        self.quad(0, 0, a + 0.6, 1.25, self.col("ink", 0.56), z=0.0)
        # Left-to-right darkness gradient via overlapping veils.
        self.quad(-a / 2 + 0.20, 0, 0.85, 1.25, self.col("ink", 0.62), z=-0.003).rotation_z = 5
        self.quad(0, 0.40, a + 0.4, 0.28, self.col("ink", 0.50), z=-0.003)
        self.quad(0, -0.44, a + 0.4, 0.22, self.col("ink", 0.72), z=-0.003)
        # Thin left accent line.
        self.quad(-a / 2 + 0.105, 0.02, 0.003, 0.86, self.col("rust", 0.9), z=-0.02)
        self.quad(-a / 2 + 0.105, 0.31, 0.003, 0.26, self.col("amber", 0.95), z=-0.021)

        left = -a / 2 + 0.155
        self.mono("A HALDEN INSTITUTE RECORD", left, 0.445, size=0.0145, name="amber", alpha=0.92)
        self.title = self.text("E C H O", left - 0.012, 0.27, size=0.165, name="bone", alpha=0.97, origin=(-0.5, 0.5))
        self.text("IT REMEMBERS YOU", left + 0.004, 0.185, size=0.032, name="rust", alpha=0.96, origin=(-0.5, 0.5))
        self.line(left + 0.17, 0.155, 0.34, "faint", 0.55)
        self.text("Halden House has been empty for ten years.\nSomething inside it has been taking notes.", left, 0.128,
                  size=0.0225, name="dim", alpha=0.95, origin=(-0.5, 0.5), line_height=1.35)

        # Buttons column.
        by = 0.005
        step = 0.066
        self.buttons = {}
        self.buttons["new"] = self.button("NEW GAME", left + 0.16, by, callbacks.get("new", lambda: None),
                                          w=0.32, h=0.052, filled=True, text_size=0.85)
        self.continue_button = self.button("CONTINUE", left + 0.16, by - step, callbacks.get("continue", lambda: None),
                                           w=0.32, h=0.052, text_size=0.85, disabled=save_info is None)
        self.set_button_enabled(self.continue_button, save_info is not None)
        self.buttons["continue"] = self.continue_button
        self.buttons["settings"] = self.button("SETTINGS", left + 0.16, by - step * 2, callbacks.get("settings", lambda: None),
                                               w=0.32, h=0.052, text_size=0.85)
        self.buttons["quit"] = self.button("QUIT", left + 0.16, by - step * 3, callbacks.get("quit", lambda: None),
                                           w=0.32, h=0.052, text_size=0.85)
        # Save information below the buttons.
        info_y = by - step * 3 - 0.065
        if save_info is not None:
            chapters = {1: "I — AWAKENING", 2: "II — OBSERVATION", 3: "III — REFLECTION", 4: "IV — THE TRUTH"}
            info = (f"LAST RECORD  //  {chapters.get(int(save_info.get('chapter', 1)), 'UNKNOWN')}\n"
                    f"{save_info.get('room', 'Halden House') or 'Halden House'}   ·   {_fmt_time(save_info.get('playtime', 0.0))}   ·   "
                    f"{int(save_info.get('truth', 0))}/5 truths")
            self.text(info, left, info_y, size=0.0185, name="dim", alpha=0.92, origin=(-0.5, 0.5), line_height=1.3)
        elif save_error:
            self.mono("SAVE DATA UNREADABLE — starting a new game will replace nothing.", left, info_y, size=0.0155,
                      name="rust", alpha=0.95)
        else:
            self.mono("NO RECORDED CYCLES YET", left, info_y, size=0.0155, name="faint", alpha=0.95)

        # Right-hand vertical caption like an archive label.
        rx = a / 2 - 0.085
        self.quad(rx, 0.06, 0.0012, 0.64, self.col("faint", 0.4), z=-0.02)
        self.mono("SUBJECT ZERO", rx - 0.03, 0.325, size=0.014, name="dim", alpha=0.9, origin=(0.5, 0.5))
        self.mono("CYCLE 09", rx - 0.03, 0.30, size=0.014, name="faint", alpha=0.9, origin=(0.5, 0.5))
        tag = "IT LEARNS\nWHERE YOU HIDE.\n\nIT LEARNS\nWHICH DOOR\nYOU CHOOSE.\n\nIT LEARNS\nWHEN YOU\nLOOK BACK."
        self.text(tag, rx - 0.03, 0.255, size=0.0175, name="dim", alpha=0.8, origin=(0.5, 0.5), line_height=1.3)

        # Footer.
        self.mono("WASD  MOVE     MOUSE  LOOK     E  INTERACT     F  LIGHT     TAB  ARCHIVE     ESC  PAUSE",
                  -a / 2 + 0.105, -0.445, size=0.0135, name="faint", alpha=0.95)
        self.mono(f"VERSION {VERSION}", a / 2 - 0.105, -0.445, size=0.0135, name="faint", alpha=0.95, origin=(0.5, 0.5))
        self._t = 0.0

    def update(self, dt: float, now: float) -> None:
        self._t += dt
        # Subtle title breathing and rare lamp flicker; cheap and optional.
        try:
            pulse = 0.94 + 0.045 * math.sin(self._t * 0.9)
            flick = 1.0
            phase = (self._t % 11.0)
            if 6.2 < phase < 6.34 or 6.42 < phase < 6.50:
                flick = 0.72
            self.title.color = self.col("bone", pulse * flick)
        except Exception:
            pass

    def set_save_info(self, save_info: dict | None, save_error: str = "") -> None:
        # The menu is rebuilt by GameManager when save info changes; this is a safe no-op hook.
        _ = save_info, save_error


def _fmt_time(seconds: float) -> str:
    seconds = int(max(0, seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"
