"""Tabbed settings menu: audio, controls (with keyboard rebinding), graphics."""
from __future__ import annotations

from config import DEFAULT_KEYBINDINGS, GRAPHICS_QUALITY, KEYBIND_LABELS, RESOLUTIONS
from ui.theme import Screen


class SettingsMenu(Screen):
    TABS = (("audio", "AUDIO"), ("controls", "CONTROLS"), ("graphics", "GRAPHICS"))

    def __init__(self, settings, input_manager, audio, on_apply, on_back, start_tab: str = "audio") -> None:
        super().__init__(audio=audio, z=-0.7, name="settings_menu")
        self.settings = settings
        self.input_manager = input_manager
        self.on_apply = on_apply
        self.on_back = on_back
        self.tab = start_tab if start_tab in dict(self.TABS) else "audio"
        self.waiting_action: str | None = None
        self.status_message = ""
        self._status_ok = True
        self._content = None
        self._tab_buttons: dict[str, object] = {}
        self._action_buttons: dict[str, object] = {}
        self._value_labels: dict[str, object] = {}
        self._build_frame()
        self._build_content()

    # ------------------------------------------------------------------
    def _build_frame(self) -> None:
        a = self.aspect
        self.quad(0, 0, a + 0.5, 1.2, self.col("ink", 0.93), z=0.0)
        self.quad(0, 0, min(1.55, a - 0.24), 0.88, self.col("ink2", 0.96), z=-0.006)
        self.quad(-min(1.55, a - 0.24) / 2, 0.0, 0.003, 0.88, self.col("rust", 0.85), z=-0.01)
        left = -min(1.55, a - 0.24) / 2 + 0.055
        self.left = left
        self.right = min(1.55, a - 0.24) / 2 - 0.055
        self.mono("CONFIGURATION", left, 0.40, size=0.014, name="amber", alpha=0.95)
        self.text("SETTINGS", left - 0.003, 0.36, size=0.06, name="bone", origin=(-0.5, 0.5))
        self.mono("ECHO // IT REMEMBERS YOU", self.right, 0.40, size=0.013, name="faint", origin=(0.5, 0.5))
        self._tab_container = self._Entity(parent=self.root, position=(0, 0, -0.03))
        self._build_tabs()
        self.line(self.left + 0.27, 0.275, 0.54, "faint", 0.5)
        self._status = self.mono("", self.left, -0.405, size=0.0145, name="dim", alpha=0.95)
        self.back_button = self.button("BACK", self.right - 0.17, -0.405, self._back, w=0.28, h=0.046, filled=True)
        self.mono("ESC  BACK", self.right - 0.34, -0.405, size=0.013, name="faint", origin=(0.5, 0.5), alpha=0.9)

    def _build_tabs(self) -> None:
        try:
            from ursina import destroy
            destroy(self._tab_container)
        except Exception:
            pass
        self._tab_container = self._Entity(parent=self.root, position=(0, 0, -0.03))
        self._tab_buttons = {}
        for i, (key, label) in enumerate(self.TABS):
            x = self.left + 0.11 + i * 0.20
            btn = self.button(label, x, 0.31, lambda k=key: self.select_tab(k), w=0.175, h=0.04, text_size=0.74,
                              filled=(key == self.tab), parent=self._tab_container, font="VeraMono.ttf")
            self._tab_buttons[key] = btn

    def _clear_content(self) -> None:
        if self._content is not None:
            try:
                from ursina import destroy
                destroy(self._content)
            except Exception:
                pass
        self._content = self._Entity(parent=self.root, position=(0, 0, -0.035))
        self._action_buttons = {}
        self._value_labels = {}

    def select_tab(self, tab: str) -> None:
        if self.waiting_action is not None:
            self.waiting_action = None
        self.tab = tab
        self._build_tabs()
        self._build_content()

    def _apply(self) -> None:
        try:
            self.settings.normalize()
            self.on_apply(self.settings)
        except Exception as exc:
            print(f"[settings] apply failed: {exc}")

    def _set_status(self, message: str, okay: bool = True) -> None:
        self.status_message = message
        self._status_ok = okay
        try:
            self._status.text = message
            self._status.color = self.col("green" if okay else "rust", 0.95)
        except Exception:
            pass

    def _back(self) -> None:
        if self.waiting_action is not None:
            self.waiting_action = None
        self.settings.normalize()
        self.settings.save()
        self._apply()
        self.on_back()

    # ------------------------------------------------------------------
    # Widget helpers
    # ------------------------------------------------------------------
    def _row_label(self, y: float, label: str, note: str = "") -> None:
        self.mono(label, self.left, y + 0.012, size=0.0155, name="bone", alpha=0.95, parent=self._content)
        if note:
            self.text(note, self.left, y - 0.016, size=0.0145, name="faint", alpha=0.9, parent=self._content)

    def _slider(self, key: str, x: float, y: float, current: float, lo: float, hi: float, fmt: str = "{:.0%}") -> None:
        from ursina import Slider, Text
        holder = {"slider": None, "label": None}

        def changed():
            value = float(holder["slider"].value)
            if key == "fov":
                value = round(value)
            elif key in ("master_volume", "music_volume", "sfx_volume"):
                value = round(value, 2)
            setattr(self.settings, key, value)
            if holder["label"] is not None:
                holder["label"].text = fmt.format(value)
            self._apply()

        s = Slider(min=lo, max=hi, default=current, dynamic=True, position=(x, y, 0.0), parent=self._content,
                   height=0.028, text="", on_value_changed=changed)
        try:
            s.knob.text_entity.enabled = False
            s.label.enabled = False
        except Exception:
            pass
        holder["slider"] = s
        label = Text(parent=self._content, text=fmt.format(current), position=(x + 0.54, y, -0.035),
                     origin=(0.5, 0), size=0.017, color=self.col("amber", 0.95), font="VeraMono.ttf")
        holder["label"] = label
        self._value_labels[key] = label

    def _toggle(self, x: float, y: float, value: bool, on_change, w: float = 0.2, h: float = 0.044) -> None:
        state = {"value": bool(value)}
        btn = self.button("ON" if value else "OFF", x, y, lambda: None, w=w, h=h, text_size=0.76,
                          name=("green" if value else "rust"), parent=self._content, font="VeraMono.ttf")

        def clicked():
            state["value"] = not state["value"]
            self.set_button_text(btn, "ON" if state["value"] else "OFF", "green" if state["value"] else "rust")
            on_change(state["value"])
            self._apply()

        btn.on_click = clicked
        return btn

    # ------------------------------------------------------------------
    # Content builders
    # ------------------------------------------------------------------
    def _build_content(self) -> None:
        self._clear_content()
        if self.tab == "audio":
            self._build_audio()
        elif self.tab == "controls":
            self._build_controls()
        else:
            self._build_graphics()
        try:
            self._status.text = self.status_message
            self._status.color = self.col("green" if self._status_ok else "rust", 0.95)
        except Exception:
            pass

    def _build_audio(self) -> None:
        s = self.settings
        rows = [
            ("MASTER VOLUME", 0.205, "master_volume", "Overall loudness of the game.", "{:.0%}"),
            ("AMBIENCE VOLUME", 0.095, "music_volume", "Drone, wind, heartbeat and the presence of ECHO.", "{:.0%}"),
            ("EFFECTS VOLUME", -0.015, "sfx_volume", "Footsteps, doors, terminals, whispers and attacks.", "{:.0%}"),
        ]
        for label, y, key, note, fmt in rows:
            self._row_label(y, label, note)
            self._slider(key, self.left + 0.62, y - 0.004, float(getattr(s, key)), 0.0, 1.0, fmt)
        self.mono("Headphones recommended. Every sound is synthesized at first launch.", self.left, -0.235, size=0.014, name="dim", parent=self._content)
        self.text("Audio changes apply immediately.", self.left, -0.27, size=0.016, name="faint", parent=self._content)

    def _build_controls(self) -> None:
        actions = list(DEFAULT_KEYBINDINGS.keys())
        self.mono("CLICK A KEY, THEN PRESS THE NEW BINDING", self.left, 0.245, size=0.0135, name="dim", parent=self._content)
        columns = [actions[:6], actions[6:]]
        for cidx, column in enumerate(columns):
            lx = self.left + (0.0 if cidx == 0 else 0.44)
            bx = lx + 0.33
            for i, action in enumerate(column):
                y = 0.195 - i * 0.062
                self.mono(KEYBIND_LABELS.get(action, action).upper(), lx, y + 0.012, size=0.0145, name="bone", alpha=0.95, parent=self._content)
                key = self.input_manager.key_for(action) if self.input_manager is not None else self.settings.keybindings.get(action, "")
                btn = self.button(key.upper(), bx, y, lambda a=action: self.begin_capture(a), w=0.23, h=0.042, text_size=0.74,
                                  parent=self._content, font="VeraMono.ttf", name="amber")
                self._action_buttons[action] = btn
        self.button("RESET TO DEFAULTS", self.left + 0.19, -0.235, self._reset_bindings, w=0.34, h=0.044,
                    text_size=0.74, parent=self._content, font="VeraMono.ttf")
        self.text("Esc, Tab and F5 stay reserved for menus, inventory and saving.\nMouse sensitivity is set in the Graphics tab.",
                  self.left + 0.42, -0.225, size=0.0155, name="faint", parent=self._content, line_height=1.25)

    def _reset_bindings(self) -> None:
        self.waiting_action = None
        self.settings.keybindings = dict(DEFAULT_KEYBINDINGS)
        self.settings.normalize()
        if self.input_manager is not None:
            self.input_manager.apply_settings(self.settings)
        self._apply()
        self._set_status("Key bindings reset to defaults.", True)
        self._build_content()

    def _build_graphics(self) -> None:
        s = self.settings
        # Quality selector.
        self._row_label(0.215, "GRAPHICS QUALITY", "Lower quality reduces light count, fog distance, particles and render scale.")
        x0 = self.left + 0.40
        for i, key in enumerate(("low", "medium", "high")):
            label = GRAPHICS_QUALITY[key]["label"].upper()
            btn = self.button(label, x0 + i * 0.13, 0.204, lambda k=key: self._set_quality(k), w=0.12, h=0.042, text_size=0.72,
                              filled=(s.graphics_quality == key), parent=self._content, font="VeraMono.ttf")
        # FOV.
        y = 0.135
        self._row_label(y, "FIELD OF VIEW")
        self._slider("fov", self.left + 0.50, y - 0.004, float(s.fov), 55.0, 100.0, "{:.0f}°")
        # Mouse sensitivity.
        y = 0.065
        self._row_label(y, "MOUSE SENSITIVITY")
        self._slider("mouse_sensitivity", self.left + 0.50, y - 0.004, float(s.mouse_sensitivity), 10.0, 120.0, "{:.0f}")
        # Resolution.
        y = -0.005
        self._row_label(y, "RESOLUTION")
        self.res_button = self.button(self._res_label(), self.left + 0.62, y, self._cycle_resolution, w=0.30, h=0.042,
                                      text_size=0.74, parent=self._content, font="VeraMono.ttf")
        # Toggle rows, two columns to fit.
        toggles = [
            ("fullscreen", "FULLSCREEN", "On", "Off"),
            ("vsync", "VERTICAL SYNC", "On", "Off"),
            ("invert_y", "INVERT MOUSE Y", "On", "Off"),
            ("head_bob", "HEAD BOB", "On", "Off"),
            ("film_grain", "FILM GRAIN", "On", "Off"),
            ("subtitles", "SUBTITLES", "On", "Off"),
        ]
        for i, (key, label, _on, _off) in enumerate(toggles):
            col = i % 2
            row = i // 2
            lx = self.left + (0.0 if col == 0 else 0.44)
            y = -0.085 - row * 0.058
            self.mono(label, lx, y + 0.005, size=0.0145, name="bone", alpha=0.95, parent=self._content)
            btn = self.button("ON" if getattr(s, key) else "OFF", lx + 0.34, y, lambda: None, w=0.14, h=0.04,
                              text_size=0.72, name=("green" if getattr(s, key) else "rust"), parent=self._content, font="VeraMono.ttf")
            state = {"value": bool(getattr(s, key))}

            def clicked(k=key, b=btn, st=state):
                st["value"] = not st["value"]
                setattr(self.settings, k, st["value"])
                self.set_button_text(b, "ON" if st["value"] else "OFF", "green" if st["value"] else "rust")
                self._apply()

            btn.on_click = clicked
        self.mono("Quality changes apply immediately. Resolution, fullscreen and vsync apply after restarting the game.",
                  self.left, -0.285, size=0.0135, name="amber", alpha=0.88, parent=self._content)

    def _res_label(self) -> str:
        try:
            return f"{int(self.settings.resolution[0])} x {int(self.settings.resolution[1])}  >"
        except Exception:
            return "1280 x 720  >"

    def _set_quality(self, key: str) -> None:
        self.settings.graphics_quality = key
        self.settings.normalize()
        self.settings.save()
        self._apply()
        self._set_status(f"Graphics quality set to {GRAPHICS_QUALITY[key]['label']}.", True)
        self._build_content()

    def _cycle_resolution(self) -> None:
        try:
            current = (int(self.settings.resolution[0]), int(self.settings.resolution[1]))
        except Exception:
            current = (1280, 720)
        try:
            idx = RESOLUTIONS.index(current)
        except ValueError:
            idx = 1
        nxt = RESOLUTIONS[(idx + 1) % len(RESOLUTIONS)]
        self.settings.resolution = [nxt[0], nxt[1]]
        self._apply()
        self._set_status(f"Resolution set to {nxt[0]} × {nxt[1]} (applies after restart).", True)
        self._build_content()

    # ------------------------------------------------------------------
    # Key capture
    # ------------------------------------------------------------------
    def begin_capture(self, action: str) -> None:
        self.waiting_action = action
        self._set_status(f"Press a new key for {KEYBIND_LABELS.get(action, action)}... (Esc cancels)", True)
        btn = self._action_buttons.get(action)
        if btn is not None:
            self.set_button_text(btn, "PRESS A KEY...", "amber")

    def handle_key(self, key: str) -> bool:
        """Called by GameManager for every key while the settings screen is open.

        Returns True if the key belonged to key-capture mode and should be consumed.
        """
        if self.waiting_action is None:
            return False
        if key.endswith(" up") or key.endswith(" down") or "mouse" in key or "scroll" in key:
            return True
        action = self.waiting_action
        if key == "escape":
            self.waiting_action = None
            self._set_status("Rebinding cancelled.", True)
            self._build_content()
            return True
        ok, message = self.input_manager.try_rebind(self.settings, action, key) if self.input_manager is not None else (False, "Input manager unavailable.")
        if ok:
            self.waiting_action = None
            self._set_status(message, True)
            self._apply()
            self._build_content()
        else:
            self._set_status(message, False)
            btn = self._action_buttons.get(action)
            if btn is not None:
                self.set_button_text(btn, self.input_manager.key_for(action).upper() if self.input_manager is not None else "?", "amber")
            self.waiting_action = None
        return True
