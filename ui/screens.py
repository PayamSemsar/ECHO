"""Overlay screens: loading, documents, inventory/archive, terminals, game over and endings."""
from __future__ import annotations

from config import VERSION
from story.narrative import (
    ARCHIVE_TERMINAL_TEXT,
    CORE_TERMINAL_TEXT,
    DOCUMENTS,
    DOCUMENT_ORDER,
    ENDING_CHOICE_TEXT,
    ITEMS,
    ITEM_ORDER,
)
from story.endings import truth_count
from ui.theme import Screen, wrap


def fmt_time(seconds: float) -> str:
    seconds = int(max(0.0, float(seconds)))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


# ===========================================================================
# Loading
# ===========================================================================
class LoadingScreen(Screen):
    def __init__(self, message: str = "Reconstructing Halden House", audio=None) -> None:
        super().__init__(audio=audio, z=-0.8, name="loading")
        a = self.aspect
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 1.0), z=0.0)
        self.mono("HALDEN INSTITUTE // RECONSTRUCTION", 0, 0.12, size=0.0145, name="amber", origin=(0, 0), alpha=0.95)
        self.title = self.text("E C H O", 0, 0.03, size=0.115, name="bone", origin=(0, 0))
        self.mono("IT REMEMBERS YOU", 0, -0.055, size=0.019, name="rust", origin=(0, 0))
        self.quad(0, -0.105, 0.24, 0.002, self.col("faint", 0.6), z=-0.02)
        self.message = message
        self.dots = 0
        self.status = self.mono("", 0, -0.16, size=0.015, name="dim", origin=(0, 0))
        self.timer = 0.0
        self._refresh()

    def _refresh(self) -> None:
        self.status.text = self.message + "." * self.dots

    def update(self, dt: float, now: float) -> None:
        self.timer += dt
        dots = int(self.timer * 2.2) % 4
        if dots != self.dots:
            self.dots = dots
            self._refresh()


# ===========================================================================
# Document reader
# ===========================================================================
class DocumentScreen(Screen):
    def __init__(self, doc, on_close, audio=None, read_before: bool = False) -> None:
        super().__init__(audio=audio, z=-0.72, name="document")
        a = self.aspect
        self.doc = doc
        self.on_close = on_close
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.86), z=0.0)
        pw = min(1.20, a - 0.32)
        ph = 0.86
        # Paper sheet with a thin shadow and fold accents.
        self.quad(0.012, -0.012, pw, ph, self.col("ink", 0.7), z=-0.005)
        self.quad(0, 0, pw, ph, self.col("paper", 0.985), z=-0.01)
        self.quad(-pw / 2 + 0.09, 0.0, 0.0015, ph - 0.12, self.col("ink_dark", 0.22), z=-0.02)
        left = -pw / 2 + 0.125
        right = pw / 2 - 0.09
        top = ph / 2 - 0.052

        self.mono(doc.category.upper() + ("   //   TRUTH RECORDED" if doc.truth else ""), left, top, size=0.0135, name="ink_dark", alpha=0.78, z=-0.04)
        if read_before:
            self.mono("PRIOR COPY READ", right, top, size=0.012, name="ink_dark", alpha=0.55, origin=(0.5, 0.5), z=-0.04)
        title = doc.title
        self.text(title, left, top - 0.032, size=0.043 if len(title) < 34 else 0.034, name="ink_dark", alpha=0.97, origin=(-0.5, 0.5), z=-0.04)
        self.line(left + (right - left) / 2, top - 0.088, right - left, "ink_dark", 0.5, h=0.0014, z=-0.03)
        body = wrap(doc.body, 82 if pw > 1.1 else 70)
        self.text(body, left, top - 0.108, size=0.0202, name="ink_dark", alpha=0.95, origin=(-0.5, 0.5), line_height=1.30, z=-0.04)
        self.mono("E / ESC - CLOSE", 0, -0.452, size=0.014, name="dim", origin=(0, 0), alpha=0.95)

    def close_document(self) -> None:
        if self.on_close is not None:
            self.on_close()


# ===========================================================================
# Inventory and archive
# ===========================================================================
class InventoryScreen(Screen):
    def __init__(self, inventory, callbacks: dict, audio=None) -> None:
        super().__init__(audio=audio, z=-0.74, name="inventory")
        a = self.aspect
        self.inventory = inventory
        self.callbacks = callbacks or {}
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.90), z=0.0)
        pw = min(1.58, a - 0.16)
        ph = 0.88
        self.quad(0, 0, pw, ph, self.col("ink2", 0.96), z=-0.006)
        self.quad(-pw / 2, 0, 0.003, ph, self.col("rust", 0.85), z=-0.01)
        self.left = -pw / 2 + 0.055
        self.right = pw / 2 - 0.055
        top = ph / 2 - 0.045
        self.mono("IRIS VALE // PERSONAL EFFECTS", self.left, top, size=0.0135, name="amber", alpha=0.95)
        self.text("INVENTORY & ARCHIVE", self.left - 0.003, top - 0.028, size=0.046, name="bone", origin=(-0.5, 0.5))
        self.mono(f"TRUTHS  {truth_count(inventory)}/5", self.right, top, size=0.014, name="rust", origin=(0.5, 0.5), alpha=0.95)
        self.line(0, top - 0.085, pw - 0.11, "faint", 0.5)

        # ---- left column: items --------------------------------------
        col_y = top - 0.125
        mid_x = 0.02
        self._content_y = col_y
        items = [i for i in ITEM_ORDER if inventory.has_item(i)]
        if not items:
            self.text("You are carrying nothing.", self.left, col_y, size=0.019, name="dim", origin=(-0.5, 0.5))
        for item_id in items:
            info = ITEMS.get(item_id)
            if info is None:
                continue
            y = self._content_y
            count = inventory.item_count(item_id)
            suffix = f" x{count}" if count > 1 else ""
            self.text(info.name + suffix, self.left, y, size=0.022, name="amber", origin=(-0.5, 0.5))
            desc = wrap(info.description, 43)
            self.text(desc, self.left, y - 0.030, size=0.0165, name="dim", origin=(-0.5, 0.5), line_height=1.28)
            self._content_y = y - 0.036 - (desc.count("\n") + 1) * 0.0215 - 0.014
        # Use-battery button pinned at the bottom-left.
        has_battery = inventory.has_item("battery")
        self.use_button = self.button("USE SPARE BATTERY", self.left + 0.125, -0.335, self._use_battery, w=0.25, h=0.044,
                                      text_size=0.72, font="VeraMono.ttf", disabled=not has_battery, name="amber")
        self.set_button_enabled(self.use_button, has_battery, "amber")
        self.mono("Consumable. Restores +45% flashlight charge.", self.left, -0.372, size=0.0125, name="faint")
        self.message = self.mono("", self.left, -0.405, size=0.0125, name="green", alpha=0.95)

        # ---- right column: archive ----------------------------------
        rx = mid_x + 0.035
        self.mono("ARCHIVE // RECOVERED DOCUMENTS", rx, col_y, size=0.0135, name="dim", alpha=0.95)
        self.line(rx + (self.right - rx) / 2, col_y - 0.024, self.right - rx, "faint", 0.4)
        docs = [d for d in DOCUMENT_ORDER if inventory.has_document(d)]
        if not docs:
            self.text("No documents recovered yet.", rx, col_y - 0.050, size=0.019, name="dim", origin=(-0.5, 0.5))
        else:
            y = col_y - 0.050
            step = 0.043 if len(docs) <= 8 else 0.035
            btn_w = self.right - rx
            for doc_id in docs:
                info = DOCUMENTS.get(doc_id)
                if info is None:
                    continue
                read = bool(inventory.documents.get(doc_id, False))
                mark = "READ" if read else "NEW"
                label = f"{'[+]' if read else '[!]'} {info.title}  //  {mark}"
                self.button(label, rx + btn_w / 2, y, lambda d=doc_id: self._open_doc(d), w=btn_w, h=step - 0.006,
                            text_size=0.68 if len(label) < 50 else 0.62, font="VeraMono.ttf",
                            name="dim" if read else "amber", align_left=True)
                y -= step
        self.mono("TAB / ESC  CLOSE     SELECT A DOCUMENT TO READ IT", self.right, -0.445, size=0.013, name="faint", origin=(0.5, 0.5))

    def _open_doc(self, doc_id: str) -> None:
        cb = self.callbacks.get("open_doc")
        if cb is not None:
            cb(doc_id)

    def _use_battery(self) -> None:
        cb = self.callbacks.get("use_battery")
        if cb is not None:
            cb()

    def set_message(self, text: str, okay: bool = True) -> None:
        try:
            self.message.text = text
            self.message.color = self.col("green" if okay else "rust", 0.95)
        except Exception:
            pass


# ===========================================================================
# Archive terminal with keypad
# ===========================================================================
class TerminalScreen(Screen):
    def __init__(self, callbacks: dict, audio=None) -> None:
        super().__init__(audio=audio, z=-0.78, name="archive_terminal")
        self.callbacks = callbacks or {}
        a = self.aspect
        pw = min(1.22, a - 0.26)
        ph = 0.86
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.88), z=0.0)
        self.quad(0, 0, pw, ph, self.col("ink2", 0.985), z=-0.006)
        self.quad(-pw / 2, 0, 0.003, ph, self.col("teal", 0.75), z=-0.01)
        self.left = -pw / 2 + 0.05
        self.right = pw / 2 - 0.05
        top = ph / 2 - 0.045
        self.mono("HALDEN INSTITUTE // ARCHIVE TERMINAL 02", self.left, top, size=0.0135, name="teal", alpha=0.95)
        self.status_label = self.mono("MAINS: OFFLINE", self.right, top, size=0.0125, name="faint", origin=(0.5, 0.5), alpha=0.95)
        self.line(0, top - 0.028, pw - 0.10, "teal", 0.25, h=0.0012)
        kx = self.right - 0.13
        text_width = 54 if pw > 1.0 else 44
        self.display = self.mono("", self.left, top - 0.055, size=0.0165, name="teal", alpha=0.95, line_height=1.34)
        self.display_wrap = text_width
        self.entry_label = self.mono("", self.left, -0.195, size=0.029, name="amber", alpha=0.98)
        self.feedback = self.mono("", self.left, -0.252, size=0.0145, name="rust", alpha=0.95)
        self.hint = self.mono("", self.left, -0.30, size=0.0125, name="faint", alpha=0.9)

        # Keypad group.
        from ursina import Entity
        self.pad = Entity(parent=self.root, position=(0, 0, 0.0))
        self._keys = {}
        rows = [("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), ("CLR", "0", "DEL")]
        y0 = 0.115
        for r, row in enumerate(rows):
            for c, key in enumerate(row):
                x = kx + (c - 1) * 0.072
                y = y0 - r * 0.060
                btn = self.button(key, x, y, lambda k=key: self._key(k), w=0.064, h=0.048, text_size=0.78,
                                  parent=self.pad, font="VeraMono.ttf", name="bone" if key.isdigit() else "amber")
                self._keys[key] = btn
        self.enter_button = self.button("ENTER", kx, y0 - 4 * 0.060, lambda: self._key("ENTER"), w=0.208, h=0.048,
                                        text_size=0.78, parent=self.pad, font="VeraMono.ttf", filled=True)
        self.close_button = self.button("CLOSE", self.right - 0.12, -0.375, self._close, w=0.22, h=0.046, text_size=0.76,
                                        parent=self.pad, font="VeraMono.ttf")
        self.set_state("offline", ARCHIVE_TERMINAL_TEXT["offline"])

    def _key(self, key: str) -> None:
        if key.isdigit():
            cb = self.callbacks.get("digit")
            if cb:
                cb(key)
        elif key == "CLR":
            cb = self.callbacks.get("clear")
            if cb:
                cb()
        elif key == "DEL":
            cb = self.callbacks.get("backspace")
            if cb:
                cb()
        elif key == "ENTER":
            cb = self.callbacks.get("enter")
            if cb:
                cb()

    def _close(self) -> None:
        cb = self.callbacks.get("close")
        if cb:
            cb()

    def set_state(self, status: str, text: str, entry: str = "", feedback: str = "", feedback_kind: str = "rust") -> None:
        """status: 'offline' | 'locked' | 'unlocked'."""
        self.status = status
        try:
            self.display.text = wrap(text, self.display_wrap)
            locked = status == "locked"
            self.pad.enabled = True
            for key, btn in self._keys.items():
                btn.enabled = locked
            self.enter_button.enabled = locked
            self.entry_label.enabled = locked
            if locked:
                shown = entry + "_" * max(0, 4 - len(entry))
                self.entry_label.text = "ENTER YEAR:  " + " ".join(shown)
                self.status_label.text = "MAINS: LIVE  //  LOCKED"
                self.status_label.color = self.col("amber", 0.95)
                self.display.color = self.col("teal", 0.95)
                self.hint.text = "FOUR DIGITS. PRESS ENTER TO SUBMIT."
            elif status == "unlocked":
                self.entry_label.enabled = False
                self.status_label.text = "MAINS: LIVE  //  ACCESS GRANTED"
                self.status_label.color = self.col("green", 0.95)
                self.display.color = self.col("green", 0.95)
                self.hint.text = ""
            else:
                self.entry_label.enabled = False
                self.status_label.text = "MAINS: OFFLINE"
                self.status_label.color = self.col("faint", 0.95)
                self.display.color = self.col("dim", 0.95)
                self.hint.text = ""
            self.feedback.text = feedback
            self.feedback.color = self.col(feedback_kind, 0.95)
        except Exception as exc:
            print(f"[terminal ui] {exc}")


# ===========================================================================
# Core terminal with final choices and confirmation step
# ===========================================================================
class CoreTerminalScreen(Screen):
    def __init__(self, inventory, on_choose, on_close, audio=None, truth_found: int = 0) -> None:
        super().__init__(audio=audio, z=-0.8, name="core_terminal")
        from ursina import Entity
        self.inventory = inventory
        self.on_choose = on_choose
        self.on_close = on_close
        self._choice = None
        self._locked = False
        a = self.aspect
        pw = min(1.42, a - 0.24)
        ph = 0.88
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.92), z=0.0)
        self.quad(0, 0, pw, ph, self.col("ink2", 0.985), z=-0.006)
        self.quad(-pw / 2, 0, 0.0035, ph, self.col("rust", 0.9), z=-0.01)
        self.left = -pw / 2 + 0.065
        self.right = pw / 2 - 0.065
        top = ph / 2 - 0.045
        self.mono("ECHO CORE // FINAL AUTHORITY", self.left, top, size=0.0135, name="rust", alpha=0.95)
        self.mono(f"TRUTHS RECOVERED  {truth_found}/5", self.right, top, size=0.013, name="dim", origin=(0.5, 0.5))
        self.text("WHAT BECOMES OF YOU?", self.left - 0.003, top - 0.030, size=0.048, name="bone", origin=(-0.5, 0.5))
        blurb = wrap(CORE_TERMINAL_TEXT.split("\n\n", 1)[1], 96)
        self.text(blurb, self.left, top - 0.090, size=0.018, name="dim", origin=(-0.5, 0.5), line_height=1.28)
        self.line(0, top - 0.155, pw - 0.13, "faint", 0.45)

        # Option blocks: button + description.
        available = set(self.on_choices())
        order = ["purge", "merge", "rewrite"]
        bw = min(1.02, pw - 0.15)
        self._option_buttons = []
        y = top - 0.205
        for choice in order:
            label, desc = ENDING_CHOICE_TEXT[choice]
            if choice in available:
                btn = self.button(label, self.left + bw / 2, y, lambda c=choice: self._ask(c), w=bw, h=0.050,
                                  text_size=0.80, name="bone", font="VeraMono.ttf")
                self._option_buttons.append(btn)
                y -= 0.034
                d = wrap(desc, 104)
                self.text(d, self.left + 0.022, y, size=0.0165, name="dim", origin=(-0.5, 0.5), line_height=1.25)
                y -= (d.count("\n") + 1) * 0.021 + 0.022
            else:
                self.mono("LOCKED  //  " + label, self.left + 0.005, y - 0.004, size=0.0155, name="faint", alpha=0.95)
                self.text("Read every truth record to unlock this choice. Incidents, cycles, the letter and the mercy protocol.",
                          self.left + 0.022, y - 0.028, size=0.016, name="faint", origin=(-0.5, 0.5))
                y -= 0.076
        self.mono("ESC - STEP AWAY", self.right, -0.405, size=0.013, name="faint", origin=(0.5, 0.5))

        # Confirmation overlay.
        self.confirm = Entity(parent=self.root, position=(0, 0, -0.06))
        self.confirm.enabled = False
        cw, ch = min(0.86, pw - 0.16), 0.44
        self.quad(0, 0, cw, ch, self.col("ink", 0.985), z=0.0, parent=self.confirm)
        self.quad(0, ch / 2, cw, 0.003, self.col("amber", 0.9), z=-0.01, parent=self.confirm)
        self.quad(0, -ch / 2, cw, 0.003, self.col("amber", 0.9), z=-0.01, parent=self.confirm)
        self.confirm_kicker = self.mono("CONFIRM YOUR CHOICE", 0, ch / 2 - 0.035, size=0.0135, name="amber", origin=(0, 0), parent=self.confirm, z=-0.04)
        self.confirm_title = self.text("", 0, ch / 2 - 0.070, size=0.033, name="bone", origin=(0, 0), parent=self.confirm, z=-0.04)
        self.confirm_text = self.text("", 0, ch / 2 - 0.115, size=0.018, name="dim", origin=(0, 1), parent=self.confirm, z=-0.04, line_height=1.28)
        self.confirm_yes = self.button("CONFIRM", 0, -ch / 2 + 0.040, self._confirm, w=0.30, h=0.046, filled=True,
                                       parent=self.confirm, font="VeraMono.ttf")
        self.confirm_no = self.button("GO BACK", 0.36, -ch / 2 + 0.040, self._cancel, w=0.24, h=0.046,
                                      parent=self.confirm, font="VeraMono.ttf")

    def on_choices(self) -> list[str]:
        try:
            from story.endings import available_choices
            return available_choices(self.inventory)
        except Exception:
            return ["purge", "merge"]

    def _ask(self, choice: str) -> None:
        if self._locked:
            return
        self._choice = choice
        label, desc = ENDING_CHOICE_TEXT.get(choice, (choice.upper(), ""))
        consequence = {
            "purge": "ECHO will be erased. The front doors will unlock. You must walk out through the lobby to finish.",
            "merge": "This ending resolves immediately. You will not return to the house.",
            "rewrite": "You will give ECHO the letter. The front doors will unlock. Walk out through the lobby to finish.",
        }.get(choice, "")
        try:
            self.confirm_title.text = label
            self.confirm_text.text = wrap(desc + "\n\n" + consequence, 68)
            self.confirm.enabled = True
            for btn in self._option_buttons:
                btn.disabled = True
        except Exception:
            pass

    def _cancel(self) -> None:
        if self._locked:
            return
        self._choice = None
        self.confirm.enabled = False
        for btn in self._option_buttons:
            btn.disabled = False

    def _confirm(self) -> None:
        if self._locked or self._choice is None:
            return
        self._locked = True
        choice = self._choice
        try:
            self.confirm.enabled = False
        except Exception:
            pass
        if self.on_choose is not None:
            self.on_choose(choice)

    def _close(self) -> None:
        if self._locked:
            return
        if self.on_close is not None:
            self.on_close()

    def cancel_or_close(self) -> None:
        """Escape handling: step back from the confirmation first, else leave the terminal."""
        try:
            if self.confirm.enabled:
                self._cancel()
                return
        except Exception:
            pass
        self._close()


# ===========================================================================
# Game over
# ===========================================================================
class GameOverScreen(Screen):
    def __init__(self, callbacks: dict, title: str, reason: str, quote: str, stats: dict, can_load: bool = True, audio=None) -> None:
        super().__init__(audio=audio, z=-0.86, name="game_over")
        a = self.aspect
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.95), z=0.0)
        self.quad(0, 0, a + 0.5, 0.50, self.col("rust", 0.16), z=0.004)
        self.mono("HALDEN HOUSE // CYCLE TERMINATED", 0, 0.355, size=0.014, name="rust", origin=(0, 0), alpha=0.95)
        self.text(title, 0, 0.26, size=0.105, name="bone", origin=(0, 0))
        self.text(reason, 0, 0.175, size=0.026, name="rust", origin=(0, 0))
        self.line(0, 0.135, 0.34, "rust", 0.6)
        self.text(wrap(quote, 74), 0, 0.105, size=0.0205, name="dim", origin=(0, 1), line_height=1.32)
        stats_text = "     ".join(f"{k}  {v}" for k, v in stats.items())
        self.mono(stats_text, 0, -0.015, size=0.0135, name="faint", origin=(0, 0))
        y = -0.105
        self.load_button = self.button("LOAD LAST SAVE", 0, y, callbacks.get("load", lambda: None), w=0.30, h=0.05,
                                       filled=True, disabled=not can_load)
        self.set_button_enabled(self.load_button, can_load)
        self.button("RETURN TO MAIN MENU", 0, y - 0.062, callbacks.get("main_menu", lambda: None), w=0.30, h=0.05)
        self.button("QUIT TO DESKTOP", 0, y - 0.124, callbacks.get("quit", lambda: None), w=0.30, h=0.05)


# ===========================================================================
# Ending
# ===========================================================================
class EndingScreen(Screen):
    def __init__(self, ending, stats: list[tuple[str, str]], pattern_phrase: str, callbacks: dict, audio=None) -> None:
        super().__init__(audio=audio, z=-0.86, name="ending")
        a = self.aspect
        self.ending = ending
        # Tone-tinted dark backdrop per ending.
        tone = {"daybreak": (0.16, 0.15, 0.13), "frozen mirror": (0.10, 0.14, 0.18), "quiet mercy": (0.18, 0.15, 0.11)}
        tint = tone.get(ending.tone, (0.12, 0.13, 0.15))
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.96), z=0.0)
        self.quad(0, 0.20, a + 0.5, 0.62, self._rgb(tint, 0.55), z=0.003)
        self.quad(0, -0.36, a + 0.5, 0.30, self.col("ink", 0.6), z=0.004)
        left = -a / 2 + 0.085
        right = a / 2 - 0.085
        top = 0.435
        self.mono("ENDING  //  " + ending.tone.upper(), left, top, size=0.0135, name="amber", alpha=0.95)
        title_size = 0.082 if len(ending.title) <= 9 else 0.066
        self.text(ending.title, left - 0.004, top - 0.036, size=title_size, name="bone", origin=(-0.5, 0.5))
        self.text(ending.subtitle, left, top - 0.125, size=0.024, name="amber", origin=(-0.5, 0.5))
        self.line(left + 0.22, top - 0.158, 0.44, "faint", 0.55)
        body_text = "\n\n".join(wrap(p, 60) for p in ending.paragraphs)
        self.text(body_text, left, top - 0.182, size=0.0202, name="bone", alpha=0.93, origin=(-0.5, 0.5), line_height=1.32)

        # Right column: cycle summary.
        col_right = right
        col_left = max(left + 0.70, right - 0.46)
        self.mono("CYCLE SUMMARY", col_left, top - 0.012, size=0.0135, name="amber", alpha=0.95)
        self.line(col_left + (col_right - col_left) / 2, top - 0.036, col_right - col_left, "faint", 0.45)
        y = top - 0.062
        for label, value in stats:
            self.mono(label, col_left, y, size=0.0128, name="dim", alpha=0.95)
            self.mono(str(value), col_right, y, size=0.0128, name="bone", alpha=0.95, origin=(0.5, 0.5))
            y -= 0.032
        y -= 0.016
        self.line(col_left + (col_right - col_left) / 2, y + 0.018, col_right - col_left, "faint", 0.3)
        y -= 0.006
        self.mono("WHAT ECHO LEARNED", col_left, y, size=0.0128, name="rust", alpha=0.95)
        y -= 0.025
        self.text(wrap(pattern_phrase, 42), col_left, y, size=0.0175, name="dim", origin=(-0.5, 0.5), line_height=1.28)
        self.mono(f"VERSION {VERSION}", col_right, -0.462, size=0.0115, name="faint", origin=(0.5, 0.5), alpha=0.9)

        # Buttons along the bottom-left.
        self.button("RETURN TO MAIN MENU", left + 0.17, -0.438, callbacks.get("main_menu", lambda: None), w=0.32, h=0.048,
                    filled=True, text_size=0.78)
        self.button("QUIT TO DESKTOP", left + 0.455, -0.438, callbacks.get("quit", lambda: None), w=0.24, h=0.048, text_size=0.78)

    def _rgb(self, rgb, alpha: float):
        from ursina import color
        return color.rgba(rgb[0], rgb[1], rgb[2], alpha)
