"""Custom lightweight lighting: one fog+6-light (or fewer) shader, no shadow maps.

All lighting is computed from world-space uniforms on the CPU side. This avoids
Panda3D's fixed light limit, keeps the shader cheap for old integrated GPUs, and
lets the flashlight, flickering fixtures and blackouts be fully deterministic.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

from world import building_layout as L

_SHADER_CACHE: dict[int, Any] = {}


# Number of point-light slots the shader always accepts. Quality presets fill
# fewer or more of these slots, so the shader never has to be rebuilt at runtime.
LIGHT_SLOTS = 5


def _make_shader():
    from ursina import Vec2, Vec3, Vec4, color
    from ursina.shader import Shader

    # Simple GLSL 130/140 shader with plain scalar uniforms. No uniform arrays:
    # arrays of vectors are handled differently by Panda3D and GPU drivers and
    # were the source of missing or broken lighting on some machines.
    vertex = """#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec4 p3d_Color;
out vec4 vertex_color;
out vec3 world_position;
out vec3 world_normal;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    world_position = (p3d_ModelMatrix * vec4(p3d_Vertex.xyz, 1.0)).xyz;
    vec3 n = mat3(p3d_ModelMatrix) * p3d_Normal;
    float nlen = length(n);
    world_normal = nlen > 0.0001 ? n / nlen : vec3(0.0, 1.0, 0.0);
    vertex_color = p3d_Color;
}
"""
    light_uniforms = []
    light_calls = []
    for i in range(LIGHT_SLOTS):
        light_uniforms.append(f"uniform vec4 lp{i}_pos_range;")
        light_uniforms.append(f"uniform vec4 lp{i}_color;")
        light_calls.append(f"    total += point_light(N, world_position, lp{i}_pos_range, lp{i}_color);")
    fragment = """#version 140
uniform vec4 p3d_ColorScale;
uniform vec4 ambient_color;
uniform vec4 fog_color;
uniform float fog_start;
uniform float fog_end;
uniform vec3 camera_world_position;
uniform vec4 fl_pos;      // xyz = world position, w = range
uniform vec4 fl_color;    // rgb = colour, a = power
uniform vec3 fl_dir;
uniform vec2 fl_cone;     // x = cos(outer), y = cos(inner)
%s

in vec4 vertex_color;
in vec3 world_position;
in vec3 world_normal;
out vec4 fragment_color;

vec3 point_light(vec3 N, vec3 P, vec4 pos_range, vec4 color) {
    if (pos_range.w <= 0.001 || color.a <= 0.001) return vec3(0.0);
    vec3 toLight = pos_range.xyz - P;
    float dist = length(toLight);
    if (dist > pos_range.w) return vec3(0.0);
    vec3 L = toLight / max(dist, 0.0001);
    float ndl = max(dot(N, L), 0.0);
    float diffuse = 0.16 + 0.84 * ndl;
    float att = 1.0 - dist / pos_range.w;
    att = (att * att) / (1.0 + 0.12 * dist);
    return color.rgb * color.a * diffuse * att;
}

void main() {
    vec4 base = p3d_ColorScale * vertex_color;
    vec3 N = normalize(world_normal);
    vec3 total = ambient_color.rgb;
%s
    if (fl_pos.w > 0.001 && fl_color.a > 0.001) {
        vec3 toLight = fl_pos.xyz - world_position;
        float dist = length(toLight);
        if (dist <= fl_pos.w) {
            vec3 L = toLight / max(dist, 0.0001);
            float ndl = max(dot(N, L), 0.0);
            float diffuse = 0.16 + 0.84 * ndl;
            float att = 1.0 - dist / fl_pos.w;
            att = (att * att) / (1.0 + 0.25 * dist);
            float cone = smoothstep(fl_cone.x, fl_cone.y, dot(-L, normalize(fl_dir)));
            total += fl_color.rgb * fl_color.a * diffuse * att * cone;
        }
    }
    vec3 lit = base.rgb * total;
    lit = lit / (1.0 + lit * 0.22);
    float distCam = distance(world_position, camera_world_position);
    float fogT = clamp((distCam - fog_start) / max(fog_end - fog_start, 0.001), 0.0, 1.0);
    vec3 finalColor = mix(lit, fog_color.rgb, fogT * fog_color.a);
    fragment_color = vec4(clamp(finalColor, 0.0, 1.0), base.a);
}
""" % ("\n".join(light_uniforms), "\n".join(light_calls))
    defaults = {
        "fl_pos": Vec4(0, 0, 0, 0),
        "fl_color": Vec4(0, 0, 0, 0),
        "fl_dir": Vec3(0, 0, 1),
        "fl_cone": Vec2(0.78, 0.965),
        "ambient_color": Vec4(0.09, 0.10, 0.12, 1),
        "fog_color": color.rgba(0.035, 0.042, 0.052, 0.82),
        "fog_start": 3.0,
        "fog_end": 22.0,
        "camera_world_position": Vec3(0, 0, 0),
    }
    for i in range(LIGHT_SLOTS):
        defaults[f"lp{i}_pos_range"] = Vec4(0, 0, 0, 0)
        defaults[f"lp{i}_color"] = Vec4(0, 0, 0, 0)
    shader = Shader(
        name="echo_lit",
        language=Shader.GLSL,
        vertex=vertex,
        fragment=fragment,
        default_input=defaults,
    )
    return shader


def get_unlit_shader():
    """Return Ursina's unlit fog shader as a Shader object across Ursina versions.

    Ursina 8.3 removed unlit_with_fog_shader from the ursina.shaders package
    exports, so `from ursina.shaders import unlit_with_fog_shader` gives the
    module instead of the Shader. Older Ursina keeps everything in one module.
    """
    from types import ModuleType

    candidates = []
    for loader in (
        lambda: _import_attr("ursina.shaders", "unlit_with_fog_shader"),
        lambda: _import_attr("ursina.shaders.unlit_with_fog_shader", "unlit_with_fog_shader"),
        lambda: _import_attr("ursina.shaders.unlit_shader", "unlit_shader"),
    ):
        try:
            value = loader()
        except Exception:
            continue
        if value is not None and not isinstance(value, ModuleType):
            return value
    raise ImportError("Ursina has no unlit shader available")


def _import_attr(module_name: str, attr: str):
    import importlib

    module = importlib.import_module(module_name)
    return getattr(module, attr, None)


def get_lit_shader(max_lights: int | None = None):
    """Build the custom lighting shader once. Fall back to the unlit shader if it fails."""
    if 0 in _SHADER_CACHE:
        return _SHADER_CACHE[0]
    try:
        _SHADER_CACHE[0] = _make_shader()
    except Exception as exc:
        print(f"[graphics] The custom lighting shader could not be built ({exc}). "
              "Using the simple unlit shader instead; lights and the flashlight will be flat.")
        try:
            _SHADER_CACHE[0] = get_unlit_shader()
        except Exception as fallback_exc:
            print(f"[graphics] No usable shader is available ({fallback_exc}).")
            raise
    return _SHADER_CACHE[0]


def clear_shader_cache() -> None:
    """Forget the cached shader. Tests use this after stubbing Ursina."""
    _SHADER_CACHE.clear()


@dataclass
class LightRuntime:
    spec: L.LightSpec
    seed: float = 0.0
    level: float = 1.0
    on: bool = True

    def to_dict(self) -> dict:
        return {"level": self.level, "on": self.on}

    @classmethod
    def from_dict(cls, spec: L.LightSpec, data: dict | None) -> "LightRuntime":
        seed = (sum(ord(c) for c in spec.id) % 97) * 0.13
        rt = cls(spec=spec, seed=seed)
        if isinstance(data, dict):
            rt.level = max(0.0, min(3.0, float(data.get("level", 1.0))))
            rt.on = bool(data.get("on", True))
        return rt


class LightingModel:
    """Pure light state and flicker logic (tested without Ursina)."""

    def __init__(self, runtime, seed: int = 2009) -> None:
        self.runtime = runtime
        self.lights: dict[str, LightRuntime] = {spec.id: LightRuntime.from_dict(spec, None) for spec in L.LIGHT_LIST}
        self.rng = random.Random(seed)
        self.room_blackout: dict[str, float] = {}
        self.room_flicker: dict[str, float] = {}
        self.now = 0.0

    def set_time(self, now: float) -> None:
        self.now = float(now)

    def blackout_room(self, room_id: str, duration: float) -> None:
        self.room_blackout[room_id] = max(self.room_blackout.get(room_id, 0.0), self.now + max(0.5, float(duration)))

    def flicker_room(self, room_id: str, duration: float) -> None:
        self.room_flicker[room_id] = max(self.room_flicker.get(room_id, 0.0), self.now + max(0.5, float(duration)))

    def is_on_for_power(self, spec: L.LightSpec) -> bool:
        if spec.requires_power and not self.runtime.power_restored:
            return False
        if not spec.base_on:
            return False
        return True

    def flicker_multiplier(self, light: LightRuntime, now: float | None = None) -> float:
        t = self.now if now is None else now
        spec = light.spec
        burst = self.room_flicker.get(spec.room_id, -1.0) > t
        flick = spec.flicker
        if flick <= 0.0 and not burst:
            return 1.0
        seed = light.seed
        # Smooth organic flicker: a slow swell plus a jagged buzz and occasional dropout.
        slow = 0.86 + 0.14 * math.sin(t * 2.3 + seed)
        buzz = 0.5 + 0.5 * math.sin(t * (19.0 + seed * 0.7) + 2.1 * math.sin(t * 5.7 + seed))
        drop_wave = math.sin(t * (1.7 + flick * 3.1) + seed * 2.7) * math.sin(t * 0.61 + seed)
        threshold = -0.78 + flick * 0.55
        level = slow * (1.0 - flick * 0.35 * buzz)
        if drop_wave < threshold:
            level *= 0.18 + 0.25 * (0.5 + 0.5 * math.sin(t * 47.0 + seed))
        if burst:
            level = 1.0 if math.sin(t * 43.0 + seed * 3.0) > -0.15 else 0.08
        return max(0.0, min(1.15, level))

    def evaluate(self, now: float | None = None) -> dict[str, LightRuntime]:
        t = self.now if now is None else now
        # Expire overrides.
        self.room_blackout = {k: v for k, v in self.room_blackout.items() if v > t}
        self.room_flicker = {k: v for k, v in self.room_flicker.items() if v > t}
        for light in self.lights.values():
            spec = light.spec
            on = self.is_on_for_power(spec)
            if spec.room_id in self.room_blackout:
                on = False
            light.on = on
            light.level = self.flicker_multiplier(light, t) if on else 0.0
        return self.lights

    def point_lights(self) -> list[str]:
        return [spec.id for spec in L.LIGHT_LIST if spec.fixture]


class LightingManager:
    """Ursina-facing light assembly. Computes uniforms and pushes them to lit entities."""

    def __init__(self, runtime, settings, principles=None) -> None:
        from ursina import Vec2, Vec3, Vec4, color
        self.Vec2, self.Vec3, self.Vec4, self.color = Vec2, Vec3, Vec4, color
        self.settings = settings
        self.runtime = runtime
        self.model = LightingModel(runtime)
        self.max_lights = LIGHT_SLOTS
        self.point_slots = max(1, min(LIGHT_SLOTS, int(settings.quality.get("point_lights", 4))))
        self.lit_shader = get_lit_shader()
        self.lit_entities: list[Any] = []
        self.fixture_entities: dict[str, Any] = {}
        self.unlit_shader = None
        self.fog_color = (0.030, 0.038, 0.050, 0.86)
        self.fog_start = float(settings.quality.get("fog_start", 3.0))
        self.fog_end = float(settings.quality.get("fog_end", 22.0))
        self.ambient = [0.10, 0.11, 0.13]
        self._ambient_target = [0.10, 0.11, 0.13]
        self._selected: list[dict[str, Any]] = []
        self._flashlight: dict[str, Any] | None = None
        self._last_pool_time = -999.0
        self._force_refresh = True
        self._fog_dirty = True
        self.camera_pos = (0.0, 0.0, 0.0)
        self.camera_forward = (0.0, 0.0, 1.0)
        self.flashlight_factor = 1.0
        self._last_was_flashlight_on = False

    def register_entity(self, entity) -> None:
        if entity is not None and entity not in self.lit_entities:
            self.lit_entities.append(entity)

    def unregister_entity(self, entity) -> None:
        try:
            self.lit_entities.remove(entity)
        except ValueError:
            pass

    def register_fixture(self, light_id: str, entity) -> None:
        self.fixture_entities[light_id] = entity

    def unregister_fixture(self, light_id: str) -> None:
        self.fixture_entities.pop(light_id, None)

    def clear_fixtures(self) -> None:
        self.fixture_entities.clear()

    def set_fog(self, rgb: tuple[float, float, float], alpha: float, start: float, end: float) -> None:
        self.fog_color = (rgb[0], rgb[1], rgb[2], alpha)
        self.fog_start, self.fog_end = float(start), float(end)
        self._fog_dirty = True

    def apply_settings(self, settings) -> None:
        """Apply a graphics-quality change without restarting the game."""
        self.settings = settings
        quality = settings.quality
        self.point_slots = max(1, min(LIGHT_SLOTS, int(quality.get("point_lights", 4))))
        self.fog_start = float(quality.get("fog_start", 3.0))
        self.fog_end = float(quality.get("fog_end", 22.0))
        self._force_refresh = True

    # ---- anomaly hooks -------------------------------------------------
    def trigger_flicker(self, room_id: str, duration: float = 3.0, now: float | None = None) -> None:
        if now is not None:
            self.model.set_time(now)
        self.model.flicker_room(room_id, duration)

    def blackout_room(self, room_id: str, duration: float = 2.5, now: float | None = None) -> None:
        if now is not None:
            self.model.set_time(now)
        self.model.blackout_room(room_id, duration)

    # ---- per-frame lighting assembly -----------------------------------
    def _chapter_ambient(self, chapter: int, layer: int) -> list[float]:
        base = {
            1: (0.115, 0.12, 0.145),
            2: (0.085, 0.094, 0.115),
            3: (0.062, 0.074, 0.092),
            4: (0.078, 0.060, 0.060),
        }.get(int(chapter), (0.08, 0.09, 0.11))
        factor = 0.68 if layer == 1 else 1.0
        if self.settings.graphics_quality == "low":
            factor *= 1.22
        elif self.settings.graphics_quality == "high":
            factor *= 0.94
        return [base[0] * factor, base[1] * factor, base[2] * factor]

    def update(self, dt: float, now: float, camera_pos: tuple[float, float, float], camera_forward: tuple[float, float, float],
               player, chapter: int, layer: int) -> None:
        self.camera_pos = (float(camera_pos[0]), float(camera_pos[1]), float(camera_pos[2]))
        self.camera_forward = (float(camera_forward[0]), float(camera_forward[1]), float(camera_forward[2]))
        self.model.set_time(now)
        lights = self.model.evaluate(now)

        # Ambient colour eases toward the chapter/layer target.
        target = self._chapter_ambient(chapter, layer)
        k = min(1.0, dt * 1.5) if dt > 0 else 1.0
        for i in range(3):
            self.ambient[i] += (target[i] - self.ambient[i]) * k

        # Fixture glow colours follow each light's level.
        for light_id, entity in list(self.fixture_entities.items()):
            light = lights.get(light_id)
            if light is None:
                continue
            spec = light.spec
            lvl = light.level if light.on else 0.0
            # Fixture glow is a little brighter than the actual light level so it reads as a source.
            r = spec.color[0] * (0.06 + 0.94 * lvl)
            g = spec.color[1] * (0.06 + 0.94 * lvl)
            b = spec.color[2] * (0.06 + 0.94 * lvl)
            try:
                entity.color = self.color.rgba(min(1.0, r * 1.15), min(1.0, g * 1.15), min(1.0, b * 1.15), 1.0)
            except Exception:
                pass

        # Flashlight.
        flashlight_on = bool(player is not None and player.flashlight_on and player.inventory.has_item("flashlight"))
        quality = self.settings.quality
        if flashlight_on:
            battery = max(0.0, min(1.0, player.flashlight_battery / 45.0))
            battery_factor = 0.62 + 0.38 * battery
            instability = player.flashlight_instability(now) if hasattr(player, "flashlight_instability") else 0.0
            jitter = 1.0 - instability * (0.55 + 0.35 * math.sin(now * 31.0))
            power = float(quality.get("flashlight_power", 2.8)) * battery_factor * jitter
            rng = float(quality.get("flashlight_range", 16.0))
            # Slight downward tilt so the beam finds the floor.
            fwd = self.camera_forward
            self._flashlight = {
                "pos": self.camera_pos,
                "color": (0.98, 0.92, 0.80),
                "power": power,
                "dir": fwd,
                "range": rng,
                "cone": (0.78, 0.965),
            }
            self.flashlight_factor = jitter
        else:
            self._flashlight = None
            self.flashlight_factor = 0.0
        if flashlight_on != self._last_was_flashlight_on:
            self._last_was_flashlight_on = flashlight_on
            self._force_refresh = True

        # Choose the nearest useful point lights; repool a few times per second.
        if now - self._last_pool_time >= 0.14 or self._force_refresh:
            self._last_pool_time = now
            self._force_refresh = False
            cx, cy, cz = self.camera_pos
            candidates = []
            for light in lights.values():
                spec = light.spec
                if not (spec.fixture and light.on and light.level > 0.02):
                    continue
                ly = (L.BASEMENT_Y if spec.layer == 1 else 0.0) + L.LIGHT_HEIGHT
                dist = math.sqrt((spec.x - cx) ** 2 + (spec.z - cz) ** 2 + ((ly - cy) * 1.6) ** 2)
                if dist > spec.radius * 1.75 + 2.0:
                    continue
                # Prefer lights that actually illuminate the camera neighbourhood.
                score = dist - spec.power * 0.8 - spec.radius * 0.15
                candidates.append((score, spec, light, ly))
            candidates.sort(key=lambda item: item[0])
            slots = self.point_slots
            self._selected = [
                {"spec": spec, "level": light.level, "ly": ly}
                for _score, spec, light, ly in candidates[:slots]
            ]

        arrays = self._build_arrays(now)
        self._push(arrays)

    def _build_arrays(self, now: float) -> dict[str, Any]:
        Vec2, Vec3, Vec4 = self.Vec2, self.Vec3, self.Vec4
        inputs: dict[str, Any] = {}
        if self._flashlight is not None:
            fl = self._flashlight
            pos = fl["pos"]
            col = fl["color"]
            inputs["fl_pos"] = Vec4(pos[0], pos[1], pos[2], fl["range"])
            inputs["fl_color"] = Vec4(col[0], col[1], col[2], fl["power"])
            inputs["fl_dir"] = Vec3(*fl["dir"])
            inputs["fl_cone"] = Vec2(*fl["cone"])
        else:
            inputs["fl_pos"] = Vec4(0, 0, 0, 0)
            inputs["fl_color"] = Vec4(0, 0, 0, 0)
            inputs["fl_dir"] = Vec3(0, 0, 1)
            inputs["fl_cone"] = Vec2(0.78, 0.965)
        for i in range(LIGHT_SLOTS):
            if i < len(self._selected):
                entry = self._selected[i]
                spec = entry["spec"]
                level = entry["level"]
                # Emergency lights breathe slightly to feel alive.
                if spec.emergency:
                    level *= 0.86 + 0.14 * math.sin(now * 1.9 + spec.x)
                inputs[f"lp{i}_pos_range"] = Vec4(spec.x, entry["ly"], spec.z, spec.radius)
                inputs[f"lp{i}_color"] = Vec4(
                    spec.color[0] * spec.power * level,
                    spec.color[1] * spec.power * level,
                    spec.color[2] * spec.power * level,
                    1.0,
                )
            else:
                inputs[f"lp{i}_pos_range"] = Vec4(0, 0, 0, 0)
                inputs[f"lp{i}_color"] = Vec4(0, 0, 0, 0)
        return inputs

    def _push(self, inputs: dict[str, Any]) -> None:
        Vec3, Vec4 = self.Vec3, self.Vec4
        cam = Vec3(*self.camera_pos)
        fog = Vec4(*self.fog_color)
        amb = Vec4(self.ambient[0], self.ambient[1], self.ambient[2], 1.0)
        for entity in list(self.lit_entities):
            try:
                if not entity or not entity.enabled:
                    continue
                for name, value in inputs.items():
                    entity.set_shader_input(name, value)
                entity.set_shader_input("ambient_color", amb)
                entity.set_shader_input("fog_color", fog)
                entity.set_shader_input("fog_start", self.fog_start)
                entity.set_shader_input("fog_end", self.fog_end)
                entity.set_shader_input("camera_world_position", cam)
            except Exception:
                continue

    def lit_amount_at(self, x: float, y: float, z: float) -> float:
        """Approximate incident light at a point (for stealth/composure logic)."""
        amount = max(self.ambient) * 1.3
        lights = self.model.lights
        for light in lights.values():
            spec = light.spec
            if not (light.on and light.level > 0.05):
                continue
            ly = (L.BASEMENT_Y if spec.layer == 1 else 0.0) + L.LIGHT_HEIGHT
            dy = ly - y
            dist = math.sqrt((spec.x - x) ** 2 + (spec.z - z) ** 2 + dy * dy)
            if dist > spec.radius:
                continue
            att = 1.0 - dist / spec.radius
            amount += spec.power * light.level * att * att * 0.65
        if self._flashlight is not None:
            amount += 0.45
        return amount

    def reset_overrides(self) -> None:
        """Clear short-lived blackouts and flickers (not saved between sessions)."""
        self.model.room_blackout.clear()
        self.model.room_flicker.clear()
        self._force_refresh = True
