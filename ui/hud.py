"""Heads-up display: chapter/objective, ECHO state, prompts, subtitles, vitals, chapter cards."""
from __future__ import annotations

import math

from ui.theme import Screen, wrap

ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV"}

STATE_COLORS = {
    "DORMANT": ("faint", 0.6),
    "OBSERVING": ("teal", 0.95),
    "INVESTIGATING": ("amber", 0.95),
    "SEARCHING": ("amber", 0.95),
    "STALKING": ("amber", 1.0),
    "HUNTING": ("rust", 1.0),
    "ATTACKING": ("rust", 1.0),
    "RETREATING": ("dim", 0.9),
}

MEMORY_LINES = {
    "attention": "IT KNOWS YOU LOOK BEHIND YOU",
    "hide": "IT REMEMBERS THIS HIDING PLACE",
    "route": "IT KNOWS THIS ROUTE",
    "runner": "IT HEARD YOU RUN",
}


class HUD(Screen):
    def __init__(self, audio=None) -> None:
        super().__init__(audio=audio, z=-0.22, name="hud")
        a = self.aspect
        self.left = -a / 2 + 0.045
        self.right = a / 2 - 0.045
        self.top = 0.465
        self._prompt_text = ""
        self._chapter_text = ""
        self._echo_text = ""
        self._echo_sub_text = ""
        self._objective_title = ""
        self._objective_text = ""
        self._hint_text = ""
        self._dialogue_key = None
        self._card_t = 99.0
        self._card_total = 5.8
        self._card_active = False
        self._damage_t = 0.0
        self._notice_t = 0.0
        self._notice_text = ""
        self._notice_color = "amber"

        # ---- damage / low-stability veil -----------------------------
        self.danger = self.quad(0, 0, a + 0.5, 1.2, self.col("rust", 0.0), z=0.08)

        # ---- top-left: chapter + objective ---------------------------
        self.chapter_label = self.mono("", self.left, self.top, size=0.0135, name="amber", alpha=0.95)
        self.objective_title = self.text("", self.left, self.top - 0.030, size=0.027, name="bone", origin=(-0.5, 0.5))
        self.objective_text = self.text("", self.left, self.top - 0.070, size=0.0185, name="dim", origin=(-0.5, 0.5), line_height=1.28)
        self.objective_hint = self.text("", self.left, self.top - 0.070, size=0.0155, name="faint", origin=(-0.5, 0.5), line_height=1.28)

        # ---- top-right: ECHO state and what it has learned ----------
        self.echo_label = self.mono("", self.right, self.top, size=0.015, name="teal", alpha=0.95, origin=(0.5, 0.5))
        self.echo_sub = self.mono("", self.right, self.top - 0.022, size=0.0115, name="faint", alpha=0.95, origin=(0.5, 0.5))
        self.memory_notice = self.mono("", self.right, self.top - 0.043, size=0.0125, name="amber", alpha=0.0, origin=(0.5, 0.5))

        # ---- reticle and interaction prompt --------------------------
        self.crosshair = self.quad(0, 0, 0.0045, 0.0045, self.col("bone", 0.55), z=-0.05)
        self.prompt_bg = self.quad(0, -0.132, 0.30, 0.036, self.col("ink", 0.62), z=-0.035)
        self.prompt_bg.enabled = False
        self.prompt = self.mono("", 0, -0.132, size=0.0175, name="bone", alpha=0.97, origin=(0, 0), z=-0.05)
        self.prompt.enabled = False

        # ---- subtitles ------------------------------------------------
        self.sub_bg = self.quad(0, -0.315, 0.5, 0.07, self.col("ink", 0.66), z=-0.035)
        self.sub_speaker = self.mono("", 0, -0.258, size=0.0145, name="rust", alpha=0.98, origin=(0, 1), z=-0.05)
        self.sub_text = self.text("", 0, -0.278, size=0.0235, name="bone", alpha=0.98, origin=(0, 1), z=-0.05, line_height=1.25)
        self.sub_bg.enabled = False
        self.sub_speaker.enabled = False
        self.sub_text.enabled = False

        # ---- vitals (bottom-left) ------------------------------------
        self._bars = {}
        for i, (key, label, color) in enumerate((("stability", "COMPOSURE", "teal"), ("health", "VITALITY", "rust"), ("stamina", "BREATH", "amber"))):
            y = -0.385 - i * 0.030
            self.mono(label, self.left, y, size=0.0115, name="dim", alpha=0.95)
            bx, bw = self.left + 0.172, 0.16
            self.quad(bx, y - 0.005, bw, 0.008, self.col("faint", 0.32), z=-0.03)
            fill = self.quad(bx, y - 0.005, bw, 0.008, self.col(color, 0.95), z=-0.04)
            value_text = self.mono("100", self.left + 0.262, y, size=0.0115, name="dim", alpha=0.95)
            self._bars[key] = {"x": bx, "w": bw, "fill": fill, "text": value_text, "color": color}

        # ---- flashlight (bottom-right) -------------------------------
        self.flash_label = self.mono("NO LIGHT", self.right, -0.385, size=0.0115, name="dim", alpha=0.95, origin=(0.5, 0.5))
        self._flash_x = self.right - 0.115
        self._flash_w = 0.18
        self.quad(self._flash_x, -0.405, self._flash_w, 0.008, self.col("faint", 0.32), z=-0.03)
        self.flash_fill = self.quad(self._flash_x, -0.405, self._flash_w, 0.008, self.col("amber", 0.95), z=-0.04)
        self.flash_percent = self.mono("", self.right, -0.420, size=0.0115, name="dim", alpha=0.95, origin=(0.5, 0.5))

        # ---- chapter card --------------------------------------------
        self.card_bg = self.quad(0, 0.01, a + 0.5, 0.34, self.col("ink", 0.0), z=0.02)
        self.card_kicker = self.mono("", 0, 0.115, size=0.017, name="amber", alpha=0.0, origin=(0, 0), z=-0.05)
        self.card_title = self.text("", 0, 0.035, size=0.085, name="bone", alpha=0.0, origin=(0, 0), z=-0.05)
        self.card_tagline = self.text("", 0, -0.055, size=0.022, name="dim", alpha=0.0, origin=(0, 0), z=-0.05)
        self.card_line = self.quad(0, -0.092, 0.22, 0.002, self.col("rust", 0.0), z=-0.04)

    # ------------------------------------------------------------------
    # Events from gameplay
    # ------------------------------------------------------------------
    def show_chapter_card(self, chapter_info) -> None:
        self._card_t = 0.0
        self._card_active = True
        try:
            self.card_kicker.text = f"CHAPTER {ROMAN.get(chapter_info.number, str(chapter_info.number))}   //   {chapter_info.title}"
            self.card_title.text = chapter_info.title
            self.card_tagline.text = chapter_info.tagline
        except Exception:
            pass

    def pulse_damage(self, strength: float = 1.0) -> None:
        self._damage_t = max(self._damage_t, 0.55 * max(0.2, min(1.5, strength)))

    def flash_memory(self, kind: str) -> None:
        text = MEMORY_LINES.get(str(kind))
        if not text:
            return
        self._notice_text = text
        self._notice_color = "amber"
        self._notice_t = 4.2
        try:
            self.memory_notice.text = text
        except Exception:
            pass

    def flash_save(self, okay: bool = True) -> None:
        self._notice_text = "RECORD SAVED" if okay else "SAVE FAILED - CHECK DATA FOLDER"
        self._notice_color = "green" if okay else "rust"
        self._notice_t = 2.4
        try:
            self.memory_notice.text = self._notice_text
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------
    def update(self, dt: float, now: float, chapter_info, objective: dict, prompt: str | None, player,
               echo_state: str = "DORMANT", echo_active: bool = False, profile: dict | None = None,
               dialogue=None, chapter: int = 1) -> None:
        # Chapter and objective.
        kicker = ""
        if chapter_info is not None:
            kicker = f"CHAPTER {ROMAN.get(chapter_info.number, str(chapter_info.number))}   //   {chapter_info.title}"
        if kicker != self._chapter_text:
            self._chapter_text = kicker
            self.chapter_label.text = kicker
        title = str((objective or {}).get("title", ""))
        text = self._fit(str((objective or {}).get("text", "")), 58)
        hint = self._fit(str((objective or {}).get("hint", "")), 64)
        if title != self._objective_title:
            self._objective_title = title
            self.objective_title.text = title
        if text != self._objective_text:
            self._objective_text = text
            self.objective_text.text = text
        if hint != self._hint_text:
            self._hint_text = hint
            self.objective_hint.text = hint
        lines = text.count("\n") + 1 if text else 0
        hint_y = self.top - 0.070 - lines * 0.0235 - 0.010
        self.objective_hint.y = hint_y
        self.objective_hint.enabled = bool(hint)

        # ECHO readout.
        show_echo = bool(echo_active) and chapter >= 2 and echo_state != "DORMANT"
        self.echo_label.enabled = show_echo
        self.echo_sub.enabled = show_echo
        if show_echo:
            label = f"ECHO  //  {echo_state}"
            if label != self._echo_text:
                self._echo_text = label
                self.echo_label.text = label
            cname, alpha = STATE_COLORS.get(echo_state, ("dim", 0.9))
            self.echo_label.color = self.col(cname, alpha)
            prof = profile or {}
            sub = f"RECALL  {int(prof.get('total_evidence', 0)):02d}   /   LOOK-BACKS  {int(prof.get('looks_behind', 0)):02d}   /   HIDES  {int(prof.get('hide_events', 0)):02d}"
            if sub != self._echo_sub_text:
                self._echo_sub_text = sub
                self.echo_sub.text = sub

        # Memory notice fade.
        if self._notice_t > 0.0:
            self._notice_t = max(0.0, self._notice_t - dt)
            if self.memory_notice.text != self._notice_text:
                self.memory_notice.text = self._notice_text
            fade = min(1.0, self._notice_t / 0.6) * (0.72 + 0.28 * (1.0 if (int(now * 6.0) % 2 == 0) else 0.6))
            self.memory_notice.color = self.col(self._notice_color, 0.95 * fade)
        else:
            self.memory_notice.color = self.col(self._notice_color, 0.0)

        # Prompt.
        prompt = prompt or ""
        if prompt != self._prompt_text:
            self._prompt_text = prompt
            self.prompt.text = prompt
            self.prompt.enabled = bool(prompt)
            self.prompt_bg.enabled = bool(prompt)
            if prompt:
                self.prompt_bg.scale_x = max(0.16, min(0.78, len(prompt) * 0.0086 + 0.05))
        self.crosshair.enabled = not bool(prompt) and not dialogue_visible(dialogue)
        if prompt:
            self.crosshair.enabled = False

        # Subtitles.
        self._update_subtitles(dialogue)

        # Vitals.
        self._set_bar("stability", getattr(player, "stability", 100.0))
        self._set_bar("health", getattr(player, "health", 100.0))
        self._set_bar("stamina", getattr(player, "stamina", 100.0))
        self._update_flashlight(player)

        # Damage / low stability veil.
        stability = float(getattr(player, "stability", 100.0))
        health = float(getattr(player, "health", 100.0))
        low = max(0.0, (35.0 - stability) / 35.0) + max(0.0, (28.0 - health) / 28.0) * 0.6
        pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(now * 3.4))
        alpha = min(0.46, low * 0.24 * pulse)
        if self._damage_t > 0.0:
            self._damage_t = max(0.0, self._damage_t - dt)
            alpha = max(alpha, min(0.55, self._damage_t * 1.15))
        if echo_state in ("HUNTING", "ATTACKING") and echo_active:
            alpha = max(alpha, 0.10 + 0.032 * (0.5 + 0.5 * math.sin(now * 6.0)))
        if alpha > 0.003:
            self.danger.color = self.col("rust", alpha)
            self.danger.enabled = True
        else:
            self.danger.enabled = False

        # Chapter card.
        self._update_card(dt)

    # ------------------------------------------------------------------
    def _fit(self, text: str, width: int) -> str:
        return wrap(text, width) if text else ""

    def _set_bar(self, key: str, value: float) -> None:
        bar = self._bars.get(key)
        if bar is None:
            return
        value = max(0.0, min(100.0, float(value)))
        frac = value / 100.0
        try:
            bar["fill"].enabled = frac > 0.004
            bar["fill"].x = bar["x"] - bar["w"] / 2 + bar["w"] * frac / 2
            bar["fill"].scale_x = max(0.0001, bar["w"] * frac)
            bar["text"].text = f"{int(round(value)):d}"
            if key == "stability" and value < 35.0:
                bar["fill"].color = self.col("rust", 0.95)
            elif key == "stamina" and value < 20.0:
                bar["fill"].color = self.col("rust", 0.95)
            else:
                bar["fill"].color = self.col(bar["color"], 0.95)
        except Exception:
            pass

    def _update_flashlight(self, player) -> None:
        try:
            owns = bool(player is not None and player.inventory.has_item("flashlight"))
        except Exception:
            owns = False
        if not owns:
            self.flash_label.text = "NO LIGHT"
            self.flash_label.color = self.col("faint", 0.9)
            self.flash_fill.enabled = False
            self.flash_percent.text = ""
            return
        battery = max(0.0, min(100.0, float(getattr(player, "flashlight_battery", 0.0))))
        frac = battery / max(1.0, float(getattr(player, "flashlight_battery_max", 100.0)))
        on = bool(getattr(player, "flashlight_on", False))
        label = "FLASHLIGHT  //  ON" if on else "FLASHLIGHT  //  OFF"
        self.flash_label.text = label
        if battery < 18.0:
            self.flash_label.color = self.col("rust", 0.95)
        elif on:
            self.flash_label.color = self.col("amber", 0.97)
        else:
            self.flash_label.color = self.col("dim", 0.95)
        self.flash_fill.enabled = frac > 0.004
        self.flash_fill.x = self._flash_x - self._flash_w / 2 + self._flash_w * frac / 2
        self.flash_fill.scale_x = max(0.0001, self._flash_w * frac)
        self.flash_fill.color = self.col("rust" if battery < 18.0 else "amber", 0.95)
        self.flash_percent.text = f"{battery:.0f}%"

    def _update_subtitles(self, dialogue) -> None:
        speaker, text = ("", "")
        if dialogue is not None:
            try:
                speaker, text = dialogue.visible_text()
            except Exception:
                speaker, text = "", ""
        if not text:
            if self.sub_bg.enabled:
                self.sub_bg.enabled = False
                self.sub_speaker.enabled = False
                self.sub_text.enabled = False
                self._dialogue_key = None
            return
        shown = wrap(text, 86)
        if shown != self._dialogue_key:
            self._dialogue_key = shown
            self.sub_text.text = shown
            self.sub_text.enabled = True
            lines = shown.count("\n") + 1
            width = min(0.98, max(0.34, max((len(line) for line in shown.split("\n")), default=10) * 0.0122 + 0.07))
            self.sub_bg.enabled = True
            self.sub_bg.scale_x = width
            self.sub_bg.scale_y = 0.030 + lines * 0.029 + (0.026 if speaker else 0.0)
            top = -0.258
            if speaker:
                self.sub_speaker.enabled = True
                self.sub_speaker.text = speaker.upper()
                self.sub_speaker.y = top
            else:
                self.sub_speaker.enabled = False
            self.sub_text.y = top - (0.024 if speaker else 0.0)
            bottom = self.sub_text.y - lines * 0.029 - 0.012
            center = (top + 0.014 + bottom) / 2
            self.sub_bg.y = center

    def _update_card(self, dt: float) -> None:
        if not self._card_active:
            return
        self._card_t += dt
        t = self._card_t
        if t >= self._card_total:
            self._card_active = False
            for el, name, a in ((self.card_kicker, "amber", 0.0), (self.card_title, "bone", 0.0), (self.card_tagline, "dim", 0.0)):
                el.color = self.col(name, a)
            self.card_bg.color = self.col("ink", 0.0)
            self.card_line.color = self.col("rust", 0.0)
            return
        fade_in = min(1.0, t / 0.65)
        fade_out = min(1.0, max(0.0, (self._card_total - t) / 1.1))
        k = fade_in * fade_out
        self.card_kicker.color = self.col("amber", 0.95 * k)
        self.card_title.color = self.col("bone", 0.98 * k)
        self.card_tagline.color = self.col("dim", 0.9 * k)
        self.card_bg.color = self.col("ink", 0.62 * k)
        self.card_line.color = self.col("rust", 0.9 * k)


def dialogue_visible(dialogue) -> bool:
    if dialogue is None:
        return False
    try:
        _, text = dialogue.visible_text()
        return bool(text)
    except Exception:
        return False
