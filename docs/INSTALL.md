# Install and run ECHO

ECHO runs on Linux and Windows with Python 3.10 or newer, Ursina (which brings
Panda3D) and NumPy. No models, textures or audio files are shipped; everything is
generated in code on first run.

## Linux

```bash
cd ECHO
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python main.py
```

- The game needs a graphical session (X11, or Wayland with XWayland) and an OpenGL
  3.2+ driver. Test with `glxinfo | grep "OpenGL version"` if unsure.
- For sound, Panda3D uses OpenAL. Install it once: `sudo apt install libopenal1`
  (Fedora: `sudo dnf install openal-soft`; Arch: `sudo pacman -S openal`).
- On a CPU older than about 2009 (no SSE4.2/POPCNT), NumPy 2.4+ fails with
  `X86_V2`. `requirements.txt` pins `numpy<2.4` so this does not happen. If `.venv`
  already has a newer NumPy, run `./.venv/bin/pip install -r requirements.txt` again.

## Windows

Open PowerShell or Command Prompt in the project folder:

```bat
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

- Use the 64-bit Python 3.10–3.12 installer from python.org. The Microsoft Store
  Python also works when the `py` launcher is available.
- A recent graphics driver is required (Intel, AMD or NVIDIA). Update it from the
  vendor if the window stays black or closes at once.
- Windows ships its own sound backend for Panda3D; no OpenAL package is normally
  needed. If audio is silent, check the Windows volume mixer and the default output
  device.
- If `py` is not found, use `python` or `python3` instead.

## First run and options

```bash
./.venv/bin/python main.py            # normal start
./.venv/bin/python main.py --safe     # low graphics, 1024x576, no audio, no vsync
```

| Option | Effect |
| --- | --- |
| `--safe` | Low graphics, 1024x576 window, no audio, no vsync. Best first try when something fails. |
| `--windowed` / `--fullscreen` | Override the saved display mode for this run only. |
| `--mute` | Keep audio enabled in settings but play nothing this run. |
| `--no-audio` | Skip audio setup and sound generation entirely. |
| `--chapter {1,2,3,4}` | Debug shortcut: a New Game starts at that chapter. |

On Windows use `.venv\Scripts\python main.py` with the same options.

## Where data is stored

| Platform | Folder |
| --- | --- |
| Linux | `$XDG_DATA_HOME/echo_it_remembers_you/` or `~/.local/share/echo_it_remembers_you/` |
| Windows | `%LOCALAPPDATA%\echo_it_remembers_you\` (falls back to `%APPDATA%`) |
| Any | Set `ECHO_DATA_DIR` to a folder path to override |

Inside are `settings.json`, `saves/auto.json`, `saves/manual.json` and the generated
`audio_cache/*.wav` files. To reset the game, close it and delete that folder.

## Troubleshooting

### The game does not start

- **`ECHO needs Panda3D (installed with Ursina). Import failed: ...`**
  The virtual environment is missing dependencies. Run the `pip install -r requirements.txt`
  step with the `.venv` copy of pip, then start with the `.venv` copy of python.
- **`ECHO could not open a window. This needs a graphical session with OpenGL support.`**
  You are in a terminal without a display (SSH, TTY, Windows service session) or the
  OpenGL driver is missing. Log into the desktop session, update the graphics driver,
  or install Mesa software rendering on Linux (`sudo apt install libgl1-mesa-dri`).
- **NumPy `X86_V2` error**
  The CPU is older than x86-64-v2. Run `./.venv/bin/pip install -r requirements.txt`
  to get the pinned NumPy 1.26–2.3 wheel, then start with `--safe`.
- **The window closes immediately or stays black**
  Run with `--safe` and read the terminal output. Lines starting with `[graphics]`,
  `[menu backdrop]` or `[game]` name the failing part. On Linux, a missing `libopenal1`
  only affects sound, not the window.

### No sound

1. Make sure you did not start with `--safe`, `--mute` or `--no-audio`. `--safe`
   silently disables audio on purpose.
2. Read the first `[audio]` line in the terminal. The game prints
   `[audio] No sound will play this run. Check that OpenAL is installed ...` when the
   backend is missing.
3. Linux: install OpenAL (`sudo apt install libopenal1`) and check that another
   program can play sound through the same output device. If you use PipeWire or
   PulseAudio, make sure the default sink is set.
4. Check the in-game volume: **Settings → Audio** has Master, Ambience and Effects
   sliders. Master at 0 mutes everything.
5. The first launch synthesises 46 small WAV files into `audio_cache/` (about 1 second).
   If the folder is not writable, the game still runs, silently.

### Graphics problems or low frame rate

1. Start with `--safe` (Low quality, 1024x576, no vsync).
2. In **Settings → Graphics**, switch quality between Low, Medium and High. Point
   light count, fog distance, flashlight range/power and ambient brightness change
   immediately; resolution, fullscreen and vsync apply after a restart.
3. The game uses one small custom GLSL shader with no shadow maps. If the driver
   cannot compile it, the terminal shows
   `[graphics] The custom lighting shader could not be built ...` and the game falls
   back to the unlit shader, so it still starts. Update your GPU driver to restore
   proper lighting.
4. If the picture is blurry on a small or very large window, try another resolution
   in the settings and restart. The interface is laid out for the resolution active
   at launch.

### Doors, prompts or subtitles

- Doors open toward the larger adjacent room and the collision box turns off once the
  door is more than half open.
- If a subtitle box appears empty, check **Settings → Graphics → SUBTITLES** and that
  the terminal has no font errors. The bundled font is Ursina's `VeraMono.ttf`.
- If a key does not respond, check **Settings → Controls** for a conflicting or reset
  binding.

### Saves and settings

- Saves and settings are checksummed JSON. A corrupt or hand-edited file is ignored
  (the main menu reports it) and defaults are used instead of crashing.
- If saving fails, the HUD shows `SAVE FAILED - CHECK DATA FOLDER` and the terminal
  prints the reason (`[save] failed: ...`). Check free disk space and folder
  permissions for the data folder above.

### Reporting a bug

Include OS, Python/Ursina/NumPy versions, the command you ran, and the full terminal
output. See `CONTRIBUTING.md`.
