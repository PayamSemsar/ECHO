"""Shared UI theme, palette and screen base class. All UI is generated in code."""
from __future__ import annotations

import textwrap

PALETTE: dict[str, tuple[float, float, float]] = {
    "ink": (0.018, 0.022, 0.028),
    "ink2": (0.035, 0.040, 0.050),
    "panel": (0.055, 0.062, 0.075),
    "bone": (0.84, 0.82, 0.76),
    "dim": (0.50, 0.51, 0.50),
    "faint": (0.29, 0.31, 0.32),
    "rust": (0.68, 0.25, 0.20),
    "amber": (0.76, 0.58, 0.31),
    "teal": (0.42, 0.64, 0.68),
    "green": (0.38, 0.72, 0.48),
    "paper": (0.80, 0.77, 0.67),
    "paper_dark": (0.62, 0.59, 0.50),
    "ink_dark": (0.105, 0.095, 0.085),
    "blue": (0.36, 0.52, 0.66),
}


MONO_REPLACEMENTS = {
    "—": "-", "–": "-", "·": "/", "•": "*", "…": "...", "×": "x", "▸": ">", "°": "deg",
    "’": "'", "‘": "'", "“": '"', "”": '"',
}


def mono_text(value) -> str:
    """The bundled monospace font has a limited glyph set; reduce fancy punctuation to ASCII."""
    text = str(value)
    for old, new in MONO_REPLACEMENTS.items():
        if old in text:
            text = text.replace(old, new)
    return text


def wrap(text: str, width: int = 72) -> str:
    """Wrap each paragraph on word boundaries, preserving blank lines."""
    out: list[str] = []
    for para in str(text).split("\n"):
        if not para.strip():
            out.append("")
            continue
        out.extend(textwrap.wrap(para, width=width, break_long_words=False, break_on_hyphens=False) or [""])
    return "\n".join(out)


class Screen:
    """A UI screen rooted in camera.ui. Subclasses build their layout in __init__."""

    def __init__(self, audio=None, z: float = -0.45, name: str = "screen") -> None:
        from ursina import Entity, camera, window
        self._Entity = Entity
        self._camera = camera
        self._window = window
        self.audio = audio
        self.aspect = float(getattr(window, "aspect_ratio", 16 / 9))
        self.root = Entity(parent=camera.ui, position=(0, 0, z), name=name)
        self.root.eternal = False
        self._closed = False

    # ---- palette -------------------------------------------------------
    def col(self, name: str, alpha: float = 1.0):
        from ursina import color
        rgb = PALETTE.get(name, PALETTE["bone"])
        return color.rgba(rgb[0], rgb[1], rgb[2], alpha)

    def color_alpha(self, existing, alpha: float):
        from ursina import color
        try:
            return color.rgba(existing.r, existing.g, existing.b, alpha)
        except Exception:
            r, g, b = existing[0], existing[1], existing[2]
            return color.rgba(r, g, b, alpha)

    # ---- primitives ----------------------------------------------------
    def quad(self, x: float, y: float, w: float, h: float, rgba, z: float = 0.0, parent=None, model: str = "quad"):
        return self._Entity(parent=parent or self.root, model=model, position=(x, y, z), scale=(w, h), color=rgba)

    def line(self, x: float, y: float, w: float, name: str = "faint", alpha: float = 0.6, h: float = 0.0016, z: float = -0.02):
        return self.quad(x, y, w, h, self.col(name, alpha), z=z)

    def text(self, text: str, x: float, y: float, size: float = 0.024, name: str = "bone", alpha: float = 1.0,
             font: str | None = None, origin: tuple[float, float] = (-0.5, 0.5), z: float = -0.035, parent=None, **kwargs):
        from ursina import Text
        kw = dict(parent=parent or self.root, text=str(text), position=(x, y, z), origin=origin, size=size,
                  color=self.col(name, alpha))
        if font:
            kw["font"] = font
        kw.update(kwargs)
        return Text(**kw)

    def mono(self, text: str, x: float, y: float, size: float = 0.017, name: str = "dim", alpha: float = 1.0,
             origin: tuple[float, float] = (-0.5, 0.5), z: float = -0.035, parent=None, **kwargs):
        return self.text(mono_text(text), x, y, size=size, name=name, alpha=alpha, font="VeraMono.ttf", origin=origin, z=z, parent=parent, **kwargs)

    def button(self, text: str, x: float, y: float, on_click, w: float = 0.34, h: float = 0.05, name: str = "bone",
               filled: bool = False, text_size: float = 0.82, font: str | None = None, disabled: bool = False, z: float = -0.04,
               align_left: bool = False, parent=None):
        from ursina import Button
        bg = self.col("bone" if filled else "panel", 0.96 if filled else 0.82)
        if disabled:
            bg = self.col("panel", 0.38)
        text_col = self.col("ink" if filled else name, 1.0 if not disabled else 0.35)
        high = self.col("amber" if filled else "bone", 0.92 if filled else 0.22)
        if disabled:
            high = bg

        def click():
            if disabled:
                return
            if self.audio is not None:
                self.audio.play_ui("ui_select")
            on_click()

        if font == "VeraMono.ttf":
            text = mono_text(text)
        kw = dict(parent=parent or self.root, text=text, position=(x, y, z), scale=(w, h), color=bg, highlight_color=high,
                  pressed_color=self.col("amber", 0.85), text_color=text_col, on_click=click, text_size=text_size,
                  radius=0.012, disabled=disabled, origin=(0, 0), text_origin=(-0.43 if align_left else 0, 0))
        btn = Button(**kw)
        try:
            if font and btn.text_entity is not None:
                btn.text_entity.font = font
            if not disabled:
                btn.on_mouse_enter = lambda: self.audio.play_ui("ui_move", volume=0.35) if self.audio is not None else None
        except Exception:
            pass
        return btn

    def set_button_text(self, button, text: str, name: str | None = None, alpha: float = 1.0):
        try:
            button.text = text
            if name is not None and getattr(button, "text_entity", None) is not None:
                button.text_entity.color = self.col(name, alpha)
        except Exception:
            pass

    def set_button_enabled(self, button, enabled: bool, name: str = "bone"):
        try:
            button.disabled = not enabled
            if enabled:
                button.color = self.col("panel", 0.82)
                button.highlight_color = self.col("bone", 0.22)
                if button.text_entity is not None:
                    button.text_entity.color = self.col(name, 1.0)
            else:
                button.color = self.col("panel", 0.38)
                button.highlight_color = self.col("panel", 0.38)
                if button.text_entity is not None:
                    button.text_entity.color = self.col(name, 0.35)
        except Exception:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            from ursina import destroy
            destroy(self.root)
        except Exception:
            try:
                self.root.enabled = False
            except Exception:
                pass

    def set_visible(self, value: bool) -> None:
        try:
            self.root.enabled = bool(value)
        except Exception:
            pass
