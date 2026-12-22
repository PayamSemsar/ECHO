"""Procedural audio: synthesized WAV library + pooling, panning and ambient mixing.

All sounds are generated locally with NumPy on first launch. No external audio
files are required. Playback degrades silently to a no-op when no audio device
or Ursina ShowBase is available (useful for tests and headless servers).
"""
from __future__ import annotations

import math
import random
import wave
from pathlib import Path
from typing import Any

import numpy as np

SAMPLE_RATE = 22050
AUDIO_CACHE_VERSION = 4

# Logical name -> physical variants.
SOUND_VARIANTS: dict[str, tuple[str, ...]] = {
    "footstep_walk": tuple(f"footstep_walk_{i}" for i in range(1, 5)),
    "footstep_run": tuple(f"footstep_run_{i}" for i in range(1, 4)),
    "footstep_crouch": tuple(f"footstep_crouch_{i}" for i in range(1, 3)),
    "footstep_land": ("footstep_land",),
    "distant_step": tuple(f"distant_step_{i}" for i in range(1, 4)),
    "door_open": ("door_open_1", "door_open_2"),
    "door_close": ("door_close",),
    "door_locked": ("door_locked",),
    "door_unlock": ("door_unlock",),
    "secret_open": ("secret_open",),
    "flashlight_click": ("flashlight_click",),
    "pickup": ("pickup",),
    "paper": ("paper",),
    "fuse_install": ("fuse_install",),
    "terminal_key": ("terminal_key",),
    "terminal_ok": ("terminal_ok",),
    "terminal_error": ("terminal_error",),
    "terminal_boot": ("terminal_boot",),
    "whisper": tuple(f"whisper_{i}" for i in range(1, 4)),
    "behind_whisper": ("behind_whisper",),
    "creak": tuple(f"creak_{i}" for i in range(1, 4)),
    "echo_ambient": ("echo_ambient",),
    "echo_hit": ("echo_hit",),
    "echo_swipe": ("echo_swipe",),
    "echo_retreat": ("echo_retreat",),
    "ui_move": ("ui_move",),
    "ui_select": ("ui_select",),
    "ui_back": ("ui_back",),
    "stinger_echo": ("stinger_echo",),
    "heartbeat_loop": ("heartbeat_loop",),
    "ambient_house_loop": ("ambient_house_loop",),
    "ambient_basement_loop": ("ambient_basement_loop",),
    "echo_presence_loop": ("echo_presence_loop",),
}

ALL_PHYSICAL: tuple[str, ...] = tuple(sorted({name for variants in SOUND_VARIANTS.values() for name in variants}))


# ---------------------------------------------------------------------------
# Synthesis helpers
# ---------------------------------------------------------------------------
def _rng(name: str) -> np.random.Generator:
    seed = (sum((i + 7) * ord(ch) for i, ch in enumerate(name)) + AUDIO_CACHE_VERSION * 101) % (2**32 - 1)
    return np.random.default_rng(seed)


def _t(duration: float) -> np.ndarray:
    return np.arange(int(duration * SAMPLE_RATE), dtype=np.float64) / SAMPLE_RATE


def _smooth(x: np.ndarray, window: int) -> np.ndarray:
    window = max(1, int(window))
    if window <= 1:
        return x
    kernel = np.ones(window, dtype=np.float64) / window
    return np.convolve(x, kernel, mode="same")


def _noise(rng: np.random.Generator, duration: float) -> np.ndarray:
    return rng.standard_normal(int(duration * SAMPLE_RATE))


def _lowpass(x: np.ndarray, cutoff_hz: float, passes: int = 1) -> np.ndarray:
    # Cheap one-pole approximation from a short exponential kernel.
    k = max(1, int(SAMPLE_RATE / max(20.0, cutoff_hz)))
    y = x
    for _ in range(max(1, passes)):
        y = _smooth(y, k)
    return y


def _highpass(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    return x - _lowpass(x, cutoff_hz, passes=1)


def _decay(n: int, tau: float, attack: float = 0.005) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    env = np.exp(-t / max(1e-4, tau))
    a = max(1, int(attack * SAMPLE_RATE))
    if a < n:
        env[:a] *= np.linspace(0.0, 1.0, a)
    return env


def _mix(length: int, *parts: tuple[np.ndarray, float]) -> np.ndarray:
    out = np.zeros(length, dtype=np.float64)
    for signal, gain in parts:
        n = min(length, len(signal))
        out[:n] += signal[:n] * gain
    return out


def _normalize(x: np.ndarray, peak: float = 0.85) -> np.ndarray:
    x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    if m > 1e-9:
        x = x / m * peak
    # Short edge fades prevent clicks at loop and file boundaries.
    fade = min(len(x) // 8, int(0.015 * SAMPLE_RATE))
    if fade > 1:
        x[:fade] *= np.linspace(0.0, 1.0, fade)
        x[-fade:] *= np.linspace(1.0, 0.0, fade)
    return np.clip(x, -1.0, 1.0)


def _thump(rng, duration: float, f_start: float, f_end: float, tau: float, noise_gain: float = 0.3, lp: float = 900.0) -> np.ndarray:
    t = _t(duration)
    freq = f_end + (f_start - f_end) * np.exp(-t / max(0.01, tau * 0.45))
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    tone = np.sin(phase) * np.exp(-t / tau)
    n = _noise(rng, duration)
    scuff = _lowpass(n, lp) * np.exp(-t / (tau * 0.35))
    return tone + scuff * noise_gain


def _creak(rng, duration: float, base_freq: float = 210.0) -> np.ndarray:
    t = _t(duration)
    n = _noise(rng, duration)
    # Wobbling resonant friction: a saw-like tone with a jittery pitch contour.
    jitter = _lowpass(n, 18.0) * 9.0
    freq = base_freq + 70.0 * np.sin(2 * np.pi * 0.55 * t) + jitter
    phase = 2 * np.pi * np.cumsum(np.maximum(40.0, freq)) / SAMPLE_RATE
    tone = np.sign(np.sin(phase)) * 0.35 + np.sin(phase * 2.02) * 0.22 + np.sin(phase * 3.07) * 0.12
    grit = _highpass(_lowpass(n, 1800.0), 500.0) * 0.5
    gate = np.clip(_lowpass(rng.standard_normal(len(t)), 11.0) * 2.2 + 0.55, 0.0, 1.2)
    env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.7
    return _normalize((tone + grit) * gate * env, 0.78)


def _whisper(rng, duration: float, close: bool = False) -> np.ndarray:
    n = _noise(rng, duration)
    # Breath-band noise with syllable-like amplitude modulation.
    syll = np.clip(_lowpass(rng.standard_normal(len(n)), 7.0) * 3.2 + 0.15, 0.0, 1.0) ** 1.4
    formant = _highpass(_lowpass(n, 2600.0 if close else 1900.0), 420.0)
    hiss = _highpass(n, 3800.0) * 0.22
    air = _lowpass(_noise(rng, duration), 120.0) * 0.4
    out = (formant + hiss) * syll + air * 0.6
    return _normalize(out, 0.72 if close else 0.6)


def _tone(t: np.ndarray, freq: float, harmonics: tuple[float, ...] = (1.0,), amp: float = 1.0) -> np.ndarray:
    out = np.zeros_like(t)
    for i, h in enumerate(harmonics, start=1):
        out += np.sin(2 * np.pi * freq * i * t + 0.2 * i) * h
    return out * amp


# ---------------------------------------------------------------------------
# Sound generators
# ---------------------------------------------------------------------------
def synthesize(name: str) -> np.ndarray:
    rng = _rng(name)
    if name == "ambient_house_loop":
        dur = 18.0
        t = _t(dur)
        drones = _tone(t, 55.0, (1.0, 0.35, 0.12)) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.062 * t))
        drones += _tone(t, 82.4, (1.0, 0.2)) * (0.42 + 0.3 * np.sin(2 * np.pi * 0.047 * t + 1.3))
        drones += _tone(t, 36.5, (1.0,)) * (0.55 + 0.25 * np.sin(2 * np.pi * 0.033 * t + 0.4))
        drones += _tone(t, 220.0, (1.0,)) * 0.035 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.09 * t))
        air = _lowpass(_noise(rng, dur), 60.0, passes=2) * 1.8
        air *= 0.55 + 0.35 * np.sin(2 * np.pi * 0.041 * t + 1.7)
        wind = _highpass(_lowpass(_noise(rng, dur), 420.0), 110.0) * 0.16 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.055 * t + 2.1))
        # Two very distant creaks baked into the ambience.
        crack = np.zeros_like(t)
        for at in (4.8, 12.6):
            c = _creak(rng, 1.1, 150.0 + rng.uniform(-20, 30)) * 0.16
            start = int(at * SAMPLE_RATE)
            crack[start:start + len(c)] += c[: len(crack) - start]
        out = drones * 0.6 + air + wind + crack
        # Seamless loop: crossfade the end into the start.
        f = int(1.5 * SAMPLE_RATE)
        env = np.linspace(0, 1, f)
        out[:f] = out[:f] * env + out[-f:][::-1] * 0.0
        out[-f:] *= np.linspace(1, 0, f)
        return _normalize(out, 0.6)

    if name == "ambient_basement_loop":
        dur = 16.0
        t = _t(dur)
        rumble = _tone(t, 41.0, (1.0, 0.3)) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.05 * t))
        rumble += _tone(t, 61.6, (1.0, 0.25)) * (0.5 + 0.3 * np.sin(2 * np.pi * 0.037 * t + 0.7))
        hum = _tone(t, 100.0, (1.0, 0.3, 0.12)) * 0.11 + _tone(t, 150.2, (1.0,)) * 0.06
        hum *= 0.7 + 0.3 * np.sin(2 * np.pi * 0.13 * t)
        air = _lowpass(_noise(rng, dur), 40.0, passes=2) * 2.1
        hiss = _highpass(_lowpass(_noise(rng, dur), 900.0), 300.0) * 0.04
        out = rumble * 0.62 + hum + air + hiss
        fade = int(0.8 * SAMPLE_RATE)
        out[:fade] *= np.linspace(0, 1, fade)
        out[-fade:] *= np.linspace(1, 0, fade)
        return _normalize(out, 0.58)

    if name == "heartbeat_loop":
        dur = 1.05
        n = int(dur * SAMPLE_RATE)
        out = np.zeros(n, dtype=np.float64)
        for at, f0, tau, gain in ((0.04, 72.0, 0.11, 1.0), (0.30, 60.0, 0.16, 0.78)):
            h = _thump(rng, 0.42, f0, 34.0, tau, noise_gain=0.12, lp=260.0)
            start = int(at * SAMPLE_RATE)
            out[start:start + len(h)] += h[: n - start] * gain
        return _normalize(out, 0.82)

    if name == "echo_presence_loop":
        dur = 6.0
        t = _t(dur)
        out = _tone(t, 98.0, (1.0, 0.4, 0.2)) * 0.28 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.17 * t))
        out += _tone(t, 103.8, (1.0, 0.25)) * 0.2 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.11 * t + 1.0))
        out += _tone(t, 196.0, (1.0,)) * 0.05 * np.sin(2 * np.pi * 0.29 * t)
        out += _lowpass(_noise(rng, dur), 90.0, passes=2) * 0.7
        out += _highpass(_lowpass(_noise(rng, dur), 1200.0), 380.0) * 0.05 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.21 * t + 0.4))
        fade = int(0.4 * SAMPLE_RATE)
        out[:fade] *= np.linspace(0, 1, fade)
        out[-fade:] *= np.linspace(1, 0, fade)
        return _normalize(out, 0.5)

    if name.startswith("footstep_walk_"):
        return _normalize(_thump(rng, 0.24, 112.0, 55.0, 0.055, noise_gain=0.55, lp=750.0), 0.62)
    if name.startswith("footstep_run_"):
        return _normalize(_thump(rng, 0.22, 128.0, 58.0, 0.06, noise_gain=0.9, lp=1150.0), 0.88)
    if name.startswith("footstep_crouch_"):
        return _normalize(_lowpass(_noise(rng, 0.2), 520.0) * _decay(int(0.2 * SAMPLE_RATE), 0.045) * 0.6, 0.3)
    if name == "footstep_land":
        return _normalize(_thump(rng, 0.34, 95.0, 42.0, 0.09, noise_gain=0.8, lp=700.0), 0.85)
    if name.startswith("distant_step_"):
        thud = _thump(rng, 0.5, 82.0, 44.0, 0.12, noise_gain=0.35, lp=380.0)
        echo = np.zeros_like(thud)
        delay = int(rng.uniform(0.09, 0.16) * SAMPLE_RATE)
        echo[delay:] = thud[:-delay] * 0.35
        delay2 = delay * 2
        echo[delay2:] += thud[:-delay2] * 0.16
        return _normalize(_lowpass(thud + echo, 520.0), 0.65)
    if name.startswith("door_open_"):
        return _creak(rng, 0.95, 190.0 + rng.uniform(-30, 35))
    if name == "door_close":
        dur = 0.38
        thud = _thump(rng, dur, 105.0, 48.0, 0.085, noise_gain=0.7, lp=1100.0)
        click = np.zeros_like(thud)
        c = _highpass(_noise(rng, 0.05), 1200.0) * _decay(int(0.05 * SAMPLE_RATE), 0.012)
        start = int(0.02 * SAMPLE_RATE)
        click[start:start + len(c)] += c * 0.4
        return _normalize(thud + click, 0.8)
    if name == "door_locked":
        dur = 0.46
        out = np.zeros(int(dur * SAMPLE_RATE))
        for at, gain in ((0.0, 0.8), (0.11, 1.0), (0.23, 0.55)):
            c = _highpass(_lowpass(_noise(rng, 0.09), 2600.0), 600.0) * _decay(int(0.09 * SAMPLE_RATE), 0.025)
            c += _thump(rng, 0.09, 190.0, 140.0, 0.03, noise_gain=0.1, lp=1200.0) * 0.45
            s = int(at * SAMPLE_RATE)
            out[s:s + len(c)] += c[: len(out) - s] * gain
        return _normalize(out, 0.68)
    if name == "door_unlock":
        dur = 0.36
        out = np.zeros(int(dur * SAMPLE_RATE))
        for at, f in ((0.0, 1300.0), (0.1, 880.0), (0.17, 1500.0)):
            c = _highpass(_noise(rng, 0.06), f) * _decay(int(0.06 * SAMPLE_RATE), 0.018)
            s = int(at * SAMPLE_RATE)
            out[s:s + len(c)] += c[: len(out) - s]
        out += _thump(rng, dur, 130.0, 70.0, 0.05, noise_gain=0.2, lp=900.0) * 0.5
        return _normalize(out, 0.72)
    if name == "secret_open":
        dur = 1.25
        t = _t(dur)
        scrape = _lowpass(_noise(rng, dur), 240.0, passes=2) * (0.55 + 0.45 * np.sin(2 * np.pi * 5.2 * t) ** 2)
        grind = np.sin(2 * np.pi * np.cumsum(58.0 + 18.0 * np.sin(2 * np.pi * 1.8 * t)) / SAMPLE_RATE) * 0.5
        thud = np.zeros_like(scrape)
        start = int(0.9 * SAMPLE_RATE)
        th = _thump(rng, 0.35, 88.0, 38.0, 0.1, noise_gain=0.6, lp=520.0)
        thud[start:start + len(th)] += th[: len(thud) - start]
        env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.5
        return _normalize((scrape + grind * 0.45) * env + thud, 0.8)
    if name == "flashlight_click":
        dur = 0.09
        out = np.zeros(int(dur * SAMPLE_RATE))
        for at in (0.0, 0.028):
            c = _highpass(_noise(rng, 0.025), 1600.0) * _decay(int(0.025 * SAMPLE_RATE), 0.006)
            s = int(at * SAMPLE_RATE)
            out[s:s + len(c)] += c[: len(out) - s]
        return _normalize(out, 0.6)
    if name == "pickup":
        dur = 0.3
        t = _t(dur)
        out = np.zeros_like(t)
        for at, f, g in ((0.0, 660.0, 0.7), (0.08, 990.0, 0.55)):
            tt = np.maximum(0.0, t - at)
            out += np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.045) * (t >= at) * g
        return _normalize(out, 0.42)
    if name == "paper":
        dur = 0.34
        t = _t(dur)
        n = _highpass(_noise(rng, dur), 1600.0)
        gate = np.clip(_lowpass(rng.standard_normal(len(t)), 24.0) * 5.0, 0.0, 1.0)
        return _normalize(n * gate * np.sin(np.pi * t / dur) ** 0.5, 0.48)
    if name == "fuse_install":
        dur = 0.72
        t = _t(dur)
        out = _thump(rng, dur, 160.0, 80.0, 0.035, noise_gain=0.6, lp=1500.0)
        for at, f, g in ((0.26, 110.0, 0.35), (0.36, 165.0, 0.22)):
            tt = np.maximum(0.0, t - at)
            out += np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.16) * (t >= at) * g * (1.0 + 0.2 * np.sin(2 * np.pi * 17 * tt))
        return _normalize(out, 0.75)
    if name == "terminal_key":
        t = _t(0.055)
        return _normalize(np.sin(2 * np.pi * 1180.0 * t) * np.exp(-t / 0.015), 0.3)
    if name in ("terminal_ok", "terminal_boot", "terminal_error"):
        if name == "terminal_ok":
            out = np.zeros(int(0.55 * SAMPLE_RATE))
            for at, f in ((0.0, 620.0), (0.14, 930.0)):
                tt = _t(0.3)
                s = int(at * SAMPLE_RATE)
                sig = (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(2 * np.pi * f * 2 * tt)) * np.exp(-tt / 0.11)
                out[s:s + len(sig)] += sig[: len(out) - s]
            return _normalize(out, 0.45)
        if name == "terminal_boot":
            out = np.zeros(int(0.85 * SAMPLE_RATE))
            for at, f in ((0.0, 220.0), (0.12, 330.0), (0.24, 440.0)):
                tt = _t(0.45)
                s = int(at * SAMPLE_RATE)
                sig = np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.18)
                out[s:s + len(sig)] += sig[: len(out) - s]
            return _normalize(_lowpass(out, 2400.0), 0.42)
        dur = 0.34
        t = _t(dur)
        buzz = np.sign(np.sin(2 * np.pi * 92.0 * t)) * 0.5 + np.sin(2 * np.pi * 138.0 * t) * 0.25
        gate = (np.sin(2 * np.pi * 13.0 * t) > -0.2).astype(np.float64)
        return _normalize(_lowpass(buzz * gate, 900.0), 0.55)
    if name.startswith("whisper_") or name == "behind_whisper":
        return _whisper(rng, 2.3 if name != "behind_whisper" else 1.7, close=(name == "behind_whisper"))
    if name.startswith("creak_"):
        return _creak(rng, 1.15, 170.0 + rng.uniform(-35, 45))
    if name == "echo_ambient":
        dur = 3.4
        t = _t(dur)
        out = np.zeros_like(t)
        for i, at in enumerate((0.0, 0.55, 1.25, 2.1)):
            w = _whisper(rng, 1.5, close=True) * (0.9 - i * 0.13)
            s = int(at * SAMPLE_RATE)
            out[s:s + len(w)] += w[: len(out) - s]
        growl = np.sin(2 * np.pi * np.cumsum(52.0 + 9.0 * np.sin(2 * np.pi * 0.8 * t)) / SAMPLE_RATE) * (0.5 + 0.5 * np.sin(2 * np.pi * 1.3 * t))
        out += _lowpass(growl, 400.0) * 0.55
        return _normalize(out, 0.72)
    if name == "echo_hit":
        dur = 0.8
        t = _t(dur)
        burst = _highpass(_lowpass(_noise(rng, dur), 3800.0), 500.0) * _decay(len(t), 0.13)
        growl = np.sin(2 * np.pi * np.cumsum(74.0 - 22.0 * t / dur) / SAMPLE_RATE) * _decay(len(t), 0.3)
        clang = (np.sin(2 * np.pi * 1174.0 * t) + 0.5 * np.sin(2 * np.pi * 1568.0 * t)) * _decay(len(t), 0.2) * 0.25
        return _normalize(burst * 0.8 + growl * 0.9 + clang, 0.92)
    if name == "echo_swipe":
        dur = 0.32
        t = _t(dur)
        n = _noise(rng, dur)
        env = np.sin(np.pi * t / dur) ** 2
        sweep = _highpass(_lowpass(n, 2600.0), 350.0) * env
        return _normalize(sweep, 0.7)
    if name == "echo_retreat":
        dur = 1.05
        t = _t(dur)
        n = _highpass(_lowpass(_noise(rng, dur), 2200.0), 280.0)
        env = np.minimum(1.0, t / 0.08) * np.exp(-t / 0.32)
        low = np.sin(2 * np.pi * np.cumsum(180.0 * np.exp(-t * 1.6) + 35.0) / SAMPLE_RATE) * env * 0.6
        return _normalize(n * env * 0.8 + low, 0.7)
    if name in ("ui_move", "ui_select", "ui_back"):
        if name == "ui_move":
            t = _t(0.045)
            return _normalize(np.sin(2 * np.pi * 880.0 * t) * np.exp(-t / 0.012), 0.18)
        if name == "ui_select":
            out = np.zeros(int(0.16 * SAMPLE_RATE))
            for at, f in ((0.0, 520.0), (0.055, 780.0)):
                tt = _t(0.09)
                s = int(at * SAMPLE_RATE)
                sig = np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.035)
                out[s:s + len(sig)] += sig[: len(out) - s]
            return _normalize(out, 0.3)
        t = _t(0.14)
        return _normalize(np.sin(2 * np.pi * np.cumsum(520.0 - 1400.0 * t) / SAMPLE_RATE) * np.exp(-t / 0.045), 0.24)
    if name == "stinger_echo":
        dur = 1.7
        t = _t(dur)
        n = _noise(rng, dur)
        hit = _highpass(_lowpass(n, 5000.0), 300.0) * _decay(len(t), 0.07) * 1.0
        cluster = sum(np.sin(2 * np.pi * f * t + i) for i, f in enumerate((311.0, 370.0, 466.0, 622.0, 740.0, 932.0)))
        cluster *= _decay(len(t), 0.55) * 0.08
        sub = np.sin(2 * np.pi * 44.0 * t) * _decay(len(t), 0.7) * 0.9
        return _normalize(hit + cluster + sub, 0.92)
    # Unknown name: short soft click so bugs are audible but not harsh.
    t = _t(0.04)
    return _normalize(np.sin(2 * np.pi * 760.0 * t) * np.exp(-t / 0.01), 0.2)


# ---------------------------------------------------------------------------
# WAV cache
# ---------------------------------------------------------------------------
def _write_wav(path: Path, samples: np.ndarray) -> None:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm.tobytes())


def _cache_marker(cache_dir: Path) -> Path:
    return cache_dir / f".echo_audio_v{AUDIO_CACHE_VERSION}"


def ensure_audio_library(cache_dir: str | Path, names: list[str] | None = None, force: bool = False, quiet: bool = False) -> list[str]:
    """Generate missing WAV files. Returns the names that were written."""
    directory = Path(cache_dir)
    directory.mkdir(parents=True, exist_ok=True)
    targets = list(names) if names is not None else list(ALL_PHYSICAL)
    written: list[str] = []
    for name in targets:
        path = directory / f"{name}.wav"
        if path.exists() and path.stat().st_size > 64 and not force:
            continue
        try:
            samples = synthesize(name)
            _write_wav(path, samples)
            written.append(name)
        except Exception as exc:
            if not quiet:
                print(f"[audio] could not synthesize {name}: {exc}")
    if names is None:
        try:
            _cache_marker(directory).write_text(str(AUDIO_CACHE_VERSION), encoding="utf-8")
        except Exception:
            pass
    return written


def wav_is_complete(cache_dir: str | Path) -> bool:
    directory = Path(cache_dir)
    if not (directory / f".echo_audio_v{AUDIO_CACHE_VERSION}").exists():
        return False
    return all((directory / f"{name}.wav").exists() for name in ALL_PHYSICAL)


def audio_backend_hint(error: str = "") -> str:
    """Plain-language reason and fix printed when audio cannot start."""
    text = ("Check that OpenAL is installed (Linux: sudo apt install libopenal1) "
            "and that a sound output device is connected and not muted.")
    if error:
        text += f" Backend detail: {error}"
    return text


def compute_spatial(listener_pos: tuple[float, float, float], listener_yaw: float,
                    source_pos: tuple[float, float, float] | None, max_distance: float = 18.0) -> tuple[float, float]:
    """Return (gain 0..1, balance -1..1) for a positional source. Pure function."""
    if source_pos is None:
        return 1.0, 0.0
    dx = float(source_pos[0]) - float(listener_pos[0])
    dz = float(source_pos[2]) - float(listener_pos[2])
    dist = math.sqrt(dx * dx + dz * dz + ((float(source_pos[1]) - float(listener_pos[1])) * 0.5) ** 2)
    if dist >= max_distance:
        return 0.0, 0.0
    gain = (1.0 - dist / max_distance) ** 1.5
    if dist < 0.001:
        return gain, 0.0
    # Right vector for yaw (forward = sin,cos): right = (cos, -sin).
    pan = (dx * math.cos(listener_yaw) - dz * math.sin(listener_yaw)) / dist
    return max(0.0, min(1.0, gain)), max(-1.0, min(1.0, pan * 0.72))


# ---------------------------------------------------------------------------
# Playback manager
# ---------------------------------------------------------------------------
class AudioManager:
    def __init__(self, settings, cache_dir: str | Path, base=None, enabled: bool = True, generate: bool = True) -> None:
        self.settings = settings
        self.cache_dir = Path(cache_dir)
        self.base = base
        self.enabled = bool(enabled)
        self.rng = random.Random(4711)
        self.available = False
        self.error = ""
        self._ursina_audio = None
        self.handles: dict[str, list[Any]] = {}
        self.pool_index: dict[str, int] = {}
        self.loops: dict[str, tuple[Any, str, float]] = {}  # key -> (handle, physical name, base volume)
        self.loop_targets: dict[str, float] = {}
        self.listener_pos = (0.0, 0.0, 0.0)
        self.listener_yaw = 0.0
        self._sfm = None
        self.files: dict[str, list[Path]] = {logical: [self.cache_dir / f"{v}.wav" for v in variants] for logical, variants in SOUND_VARIANTS.items()}
        if generate:
            try:
                if not wav_is_complete(self.cache_dir):
                    ensure_audio_library(self.cache_dir, quiet=True)
            except Exception as exc:
                self.error = str(exc)
        if self.enabled:
            # Ursina 8.3 plays its own AudioManager (ursina.audio._audio_manager),
            # not the one in ShowBase.sfxManagerList. Use it when it exists and
            # fall back to ShowBase.loader.loadSfx for older Ursina releases.
            try:
                from ursina.audio import _audio_manager as ursina_audio_manager
                self._ursina_audio = ursina_audio_manager
            except Exception:
                self._ursina_audio = None
            try:
                managers = getattr(getattr(base, "sfxManagerList", None), "__len__", lambda: 0)()
                if managers:
                    self._sfm = base.sfxManagerList[0]
                else:
                    self._sfm = getattr(base, "sfm", None) if base is not None else None
            except Exception as exc:
                self.error = str(exc)
                self._sfm = None
            self.available = bool(self._ursina_audio is not None or self._sfm is not None)
            if not self.available:
                self.error = self.error or "No Panda3D audio backend is available."

    # ---- listener and categories --------------------------------------
    def set_listener(self, pos: tuple[float, float, float], yaw: float) -> None:
        self.listener_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        self.listener_yaw = float(yaw)

    def refresh_settings(self, settings=None) -> None:
        if settings is not None:
            self.settings = settings
        for key in list(self.loops.keys()):
            handle, name, base_volume = self.loops[key]
            self._apply_loop_volume(key, base_volume)

    def category_volume(self, category: str) -> float:
        m = max(0.0, min(1.0, float(getattr(self.settings, "master_volume", 0.85))))
        if category == "ambient":
            return m * max(0.0, min(1.0, float(getattr(self.settings, "music_volume", 0.7))))
        if category == "ui":
            return m * max(0.0, min(1.0, float(getattr(self.settings, "sfx_volume", 0.9)))) * 0.85
        return m * max(0.0, min(1.0, float(getattr(self.settings, "sfx_volume", 0.9))))

    def _load_sound(self, path: Path):
        if not self.available or path is None:
            return None
        try:
            path = Path(path)
            if not path.exists():
                return None
            sound = None
            if self._ursina_audio is not None:
                from panda3d.core import Filename
                sound = self._ursina_audio.getSound(Filename.fromOsSpecific(str(path.resolve())))
            if sound is None and self.base is not None:
                sound = self.base.loader.loadSfx(str(path))
            return sound
        except Exception as exc:
            self.error = str(exc)
            return None

    def preload(self, logical: str, pool_size: int = 2) -> None:
        if not self.available or logical in self.handles:
            return
        handles = []
        for _ in range(max(1, pool_size)):
            for path in self.files.get(logical, []):
                snd = self._load_sound(path)
                if snd is not None:
                    handles.append(snd)
        self.handles[logical] = handles

    # ---- one-shots -----------------------------------------------------
    def play(self, name: str, position: tuple[float, float, float] | None = None, volume: float = 1.0, pitch: float = 1.0,
             max_distance: float = 18.0, category: str = "sfx", random_pitch: float = 0.04) -> None:
        if not self.available or not self.enabled:
            return
        if name not in self.files:
            return
        gain, balance = (1.0, 0.0)
        if position is not None:
            gain, balance = compute_spatial(self.listener_pos, self.listener_yaw, position, max_distance)
            if gain <= 0.01:
                return
        if name not in self.handles:
            self.preload(name, 2)
        handles = self.handles.get(name) or []
        if not handles:
            return
        idx = self.pool_index.get(name, 0)
        self.pool_index[name] = (idx + 1) % len(handles)
        handle = handles[idx]
        vol = max(0.0, min(1.0, float(volume) * gain * self.category_volume(category)))
        rate = max(0.3, min(3.0, float(pitch) * (1.0 + self.rng.uniform(-random_pitch, random_pitch))))
        try:
            handle.setVolume(vol)
            handle.setBalance(balance)
            handle.setPlayRate(rate)
            handle.play()
        except Exception:
            pass

    def play_ui(self, name: str, volume: float = 0.7) -> None:
        self.play(name, volume=volume, category="ui", random_pitch=0.0)

    # ---- loops ---------------------------------------------------------
    def start_loop(self, key: str, name: str, volume: float = 1.0) -> None:
        if not self.available or not self.enabled:
            self.loop_targets[key] = volume
            return
        existing = self.loops.get(key)
        if existing is not None and existing[1] == name:
            self.loops[key] = (existing[0], name, volume)
            self._apply_loop_volume(key, volume)
            return
        if existing is not None:
            self.stop_loop(key)
        path = self.files.get(name, [None])[0]
        snd = self._load_sound(path) if path else None
        if snd is None:
            self.loop_targets[key] = volume
            return
        try:
            snd.setLoop(True)
            snd.setVolume(max(0.0, min(1.0, volume * self.category_volume("ambient"))))
            snd.setBalance(0.0)
            snd.play()
        except Exception:
            return
        self.loops[key] = (snd, name, volume)
        self.loop_targets[key] = volume

    def _apply_loop_volume(self, key: str, volume: float) -> None:
        entry = self.loops.get(key)
        if entry is None:
            return
        handle, name, _ = entry
        self.loops[key] = (handle, name, volume)
        try:
            handle.setVolume(max(0.0, min(1.0, float(volume) * self.category_volume("ambient"))))
        except Exception:
            pass

    def set_loop_volume(self, key: str, volume: float) -> None:
        self.loop_targets[key] = max(0.0, min(1.5, float(volume)))
        self._apply_loop_volume(key, self.loop_targets[key])

    def set_loop_pitch(self, key: str, pitch: float) -> None:
        entry = self.loops.get(key)
        if entry is None:
            return
        try:
            entry[0].setPlayRate(max(0.4, min(2.0, float(pitch))))
        except Exception:
            pass

    def stop_loop(self, key: str) -> None:
        entry = self.loops.pop(key, None)
        self.loop_targets.pop(key, None)
        if entry is None:
            return
        try:
            entry[0].stop()
        except Exception:
            pass

    def stop_all(self) -> None:
        for key in list(self.loops.keys()):
            self.stop_loop(key)
        for handles in self.handles.values():
            for h in handles:
                try:
                    h.stop()
                except Exception:
                    pass

    # ---- common game helpers ------------------------------------------
    def footsteps(self, position: tuple[float, float, float], kind: str, volume: float = 1.0) -> None:
        if kind == "run":
            self.play("footstep_run", position, volume=volume, max_distance=14.0)
        elif kind == "crouch":
            self.play("footstep_crouch", position, volume=volume * 0.85, max_distance=5.0)
        elif kind == "land":
            self.play("footstep_land", position, volume=volume, max_distance=12.0)
        else:
            self.play("footstep_walk", position, volume=volume, max_distance=11.0)

    def start_ambient(self) -> None:
        self.start_loop("ambient_house", "ambient_house_loop", 0.95)
        self.start_loop("ambient_basement", "ambient_basement_loop", 0.0)
        self.start_loop("heartbeat", "heartbeat_loop", 0.0)
        self.start_loop("presence", "echo_presence_loop", 0.0)

    def shutdown(self) -> None:
        self.stop_all()
        self.available = False
