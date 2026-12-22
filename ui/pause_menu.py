"""Pause menu overlay."""
from __future__ import annotations

from ui.theme import Screen


class PauseMenu(Screen):
    def __init__(self, callbacks: dict, chapter_label: str, objective_title: str, objective_text: str, audio=None,
                 can_load: bool = True) -> None:
        super().__init__(audio=audio, z=-0.62, name="pause_menu")
        a = self.aspect
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.82), z=0.0)
        panel_w = 0.62
        self.quad(-a / 2 + 0.22 + panel_w / 2, 0.0, panel_w, 0.86, self.col("ink2", 0.94), z=-0.01)
        self.quad(-a / 2 + 0.22, 0.0, 0.0035, 0.86, self.col("rust", 0.9), z=-0.02)
        left = -a / 2 + 0.29
        self.mono(chapter_label, left, 0.385, size=0.0155, name="amber", alpha=0.95)
        self.text("PAUSED", left - 0.004, 0.325, size=0.085, name="bone", origin=(-0.5, 0.5))
        self.text(objective_title, left, 0.228, size=0.021, name="rust", origin=(-0.5, 0.5))
        self.text(objective_text, left, 0.198, size=0.0185, name="dim", origin=(-0.5, 0.5))
        self.line(left + 0.24, 0.165, 0.48, "faint", 0.55)

        self.save_status = self.mono("", left, 0.135, size=0.0145, name="green", alpha=0.95)
        y = 0.09
        step = 0.060
        self.resume_button = self.button("RESUME", left + 0.24, y, callbacks.get("resume", lambda: None),
                                         w=0.42, h=0.05, filled=True)
        self.button("SAVE GAME", left + 0.24, y - step, callbacks.get("save", lambda: None), w=0.42, h=0.05)
        self.load_button = self.button("LOAD LAST SAVE", left + 0.24, y - step * 2, callbacks.get("load", lambda: None),
                                       w=0.42, h=0.05, disabled=not can_load)
        self.set_button_enabled(self.load_button, can_load)
        self.button("SETTINGS", left + 0.24, y - step * 3, callbacks.get("settings", lambda: None), w=0.42, h=0.05)
        self.button("RETURN TO MAIN MENU", left + 0.24, y - step * 4, callbacks.get("main_menu", lambda: None), w=0.42, h=0.05)
        self.button("QUIT TO DESKTOP", left + 0.24, y - step * 5, callbacks.get("quit", lambda: None), w=0.42, h=0.05)
        self.mono("F5  QUICK SAVE     ·     ESC  RESUME", left, -0.365, size=0.0135, name="faint")

        # Right side: a short reminder of the core rule.
        rx = a / 2 - 0.26
        self.mono("IT IS STILL LISTENING", rx, 0.16, size=0.016, name="rust", alpha=0.9, origin=(0.5, 0.5))
        self.text("Running is loud.\nCrouching is quiet.\nStanding still in the dark makes you hard to see.\n\nWhat you repeat, ECHO remembers.",
                  rx, 0.125, size=0.0185, name="dim", alpha=0.85, origin=(0.5, 0.5), line_height=1.32)

    def set_save_status(self, message: str, okay: bool = True) -> None:
        try:
            self.save_status.text = message
            self.save_status.color = self.col("green" if okay else "rust", 0.95)
        except Exception:
            pass
