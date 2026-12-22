# Known limitations

This file lists what ECHO does not do, what is intentionally simple, and what could
not be verified in the build environment.

## Not verified on real hardware

The source was built and tested in a headless Linux VM (no display, no GPU, no audio
device, no Ursina installed). The following are code-checked only:

- Opening the real Ursina window and on-screen layout at each resolution.
- Compiling the custom GLSL lighting shader on real GPU drivers. If it fails, the
  game prints a `[graphics]` message and falls back to the unlit shader.
- Audible sound output and volume balance.
- Frame rate, memory use over long sessions, and mouse/keyboard feel.
- A full manual playthrough from main menu to each ending.

## Environment requirements

- Python 3.10 or newer and a 64-bit OS.
- An OpenGL 3.2+ capable driver and an X11/Wayland (Linux) or desktop (Windows) session.
  There is no software renderer bundled and no console mode.
- Linux sound needs OpenAL (`libopenal1`). Without it, or without an audio device, the
  game runs silently and prints one `[audio]` hint in the terminal.
- NumPy is pinned below 2.4 so older x86-64 CPUs (before SSE4.2/POPCNT) can run it.

## Graphics and UI

- Every asset is built from boxes/cylinders in code. There are no external textures,
  normal maps, shadow maps or post-processing effects.
- The interface is laid out once from the window aspect ratio at launch. Resizing the
  window to a very different size during play does not reflow the HUD; restart the
  game after changing resolution, fullscreen or vsync.
- Quality presets change light slots (2/4/5), fog distances, flashlight range/power,
  ambient brightness and a few values, applied live. They do not change the number of
  polygons or texture resolution (there are none).
- Lighting is computed per material with a fixed five point-light slots. Distant
  lamps beyond that are simply unlit; there is no baked global illumination.

## Audio

- All sounds are short synthesised WAV files. There is no music track and no voice
  acting; ECHO "speaks" through subtitles and whisper-like synth sounds.
- Spatialisation is manual stereo panning and distance attenuation, not true HRTF
  surround. The sound pool reuses a small number of handles per sound.
- `--safe`, `--mute` and `--no-audio` disable sound by design.

## Gameplay

- The hiding mechanic is "crouch, stay still, flashlight off". The wardrobe and
  similar props are decorative; there is no enter-a-hiding-spot animation.
- ECHO's chapter behaviour is fixed: chapter 1 dormant, chapter 2 observes and stalks
  only and retreats from the flashlight, chapter 3 hunts and attacks, chapter 4 hunts
  aggressively and is no longer repelled by light. This is intentional, not a bug.
- There is one house, one save slot per type (auto and manual) and no difficulty
  presets or cross-run memory yet. Those are outlined in
  `docs/superpowers/plans/2026-12-16-echo-roadmap.md` and not implemented.
- Doors open toward the larger adjacent room; a door does not have a per-side swing
  choice.
- Spare batteries and flashlight charge are limited; there is no way to replenish
  batteries beyond the pickups placed in the house.

## Saving

- Save slots are validated with a checksum. Hand-edited saves are rejected as corrupt
  and ignored, on purpose.
- The save format is version 3; saves from a newer version are refused with a clear
  message.
- If the data folder is read-only or the disk is full, saving fails with a HUD notice
  and a `[save] failed:` terminal line; the previous save stays untouched.

## Not built (on purpose, out of scope)

- Accounts, online features, cloud saves, achievements, mods or custom houses.
- A packaged standalone executable; the game runs from source with Python.
- Additional languages. The interface and story text are English.
- Automated GUI checks in CI; the GUI smoke test is opt-in with `--gui`.
