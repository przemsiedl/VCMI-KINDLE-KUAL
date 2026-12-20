# VCMI for Kindle (KUAL) — V1.0.1

Run Heroes of Might and Magic III with **VCMI 1.7.5** on a Kindle Paperwhite 11 (PW5), natively on the Kindle host. The extension includes the ARM hard-float engine and a private runtime. It does not need a Debian image, chroot or SSH. Tested on firmware 5.19.2; other models or releases are not verified.

## Install on Windows

1. Extract the entire release ZIP. Do not start the installer from inside the ZIP.
2. Close the game on the Kindle and connect it by USB.
3. Double-click **Install-Vcmi-Kindle.exe**. Select the folder of your installed
   **Heroes III Complete** or **Shadow of Death** (not the 2015 HD Edition),
   then the Kindle's **extensions** folder, such as `D:\extensions`.
4. Click **Install**. The installer copies the engine, imports your own game
   data and generates the E Ink assets locally. No Python, Internet connection,
   image, or SSH access is needed to run it.
5. Safely eject the Kindle. In KUAL, open **VCMI for Kindle → Play (E Ink)** or
   **Play (E Ink: Slow Animations)**.

An existing VCMI for Kindle installation is updated only after you confirm.
The installer preserves its saves and settings and moves the previous
installation to **vcmi-kindle-backups** beside **extensions**. Other KUAL
extensions are not changed.

### Manual installation (Linux or Windows)

You can run the included offline preparation tool with Python 3 if you prefer
a manual install:

```sh
python3 tools/prepare-game-data.py "/path/to/Heroes III" --extension vcmi-kindle
```

On Windows use `py -3` in place of `python3`. In a Git checkout use
`--extension extension`. Copy the prepared folder to the Kindle's **extensions**
folder, then safely eject. The folder name is flexible, but there must be only
one extension in that directory with the V1 KUAL ID.

### Where the game data goes

The paths below are relative to the installed extension directory:

| Location | Contents |
| --- | --- |
| extension/profile/data/vcmi/Data/ | Original game data, including H3bitmap.lod and H3sprite.lod |
| extension/profile/data/vcmi/Maps/ | Original maps |
| extension/profile/data/vcmi/Mp3/ | Optional original music |
| extension/setup/eink/ | Generated animation ZIPs and tracked profile settings |
| extension/engine/Mods/eink-white-cursors/ | Generated high-contrast cursor mod |
| extension/engine/Mods/eink-map-flags/ | Generated static hero and ship flags |

Here **extension/** denotes the folder you copied, not a second directory to create inside **vcmi-kindle**. If you already copied the original directories manually, run the same tool with the VCMI data directory as source and **--mods-only**. The build tool expects known Complete/Shadow of Death sprite formats; variant game installations may differ.

## Play

- **Play (E Ink):** disables supported decorative animation and reduces movement and battle effects using the local graphics mod and VCMI settings.
- **Play (E Ink: Slow Animations):** uses the same base mod with slowed versions of five frequently animated map sprites.
- In both E Ink modes, Town Hall building status bars use different grayscale patterns: solid (built), double border (available), diagonal hatching (temporarily unavailable), checkerboard (forbidden).
- The mana and movement bars beside hero portraits use a bright fill on a dark track; the original steps and overflow indicators are preserved.
- On real Kindle hardware, both E Ink modes request GL16 Fast (less flashing, more ghosting); standard mode keeps the original refresh. The launcher falls back if the driver rejects GL16.
- E Ink modes use static map flags with eight grayscale ownership patterns. In battle, the active unit has a steady white outline and hovered targets have a darker outline.
- On the adventure map, **...** opens zoom and the fixed-camera toggle. Fixed camera keeps the map in place during your hero's normal movement.
- Tap on the board to click. Drag to fine-tune the cursor, then tap the confirmation ring where you lifted your finger. The ring accepts two taps on the adventure map (plan the route, then move) and one in battle. To pan the map, hold briefly before dragging.
- Hold **RMB** in the upper-right to keep the right mouse button down; releasing the finger also releases the button. The buttons are static and only the game cursor is drawn.
- To exit, press and release the Kindle power button **four times within two seconds**. If the launcher cannot observe the button, it displays **Return to Kindle** instead.

The launcher writes **vcmi.log** in the extension directory. The V1 menu does not expose debug or input recording; gesture tracing and periodic memory diagnostics are off in the release launcher. If the display goes dark, close the Debian desktop extension if it is running, and check this log. Internally VCMI stays windowed on its own 24-bit Xvfb server; the launcher scales and rotates the result to fill the Kindle's grayscale display. Do not force full-screen in VCMI's own settings. The game runs offline; the shipped network shim restricts its bundled single-player server to loopback.

## Repository layout

- **extension/bin/**: KUAL launcher, renderer and runtime executables.
- **extension/engine/**: VCMI 1.7.5 engine, open-source project data, AI and configuration.
- **extension/lib/**, **python/** and **share/**: private ARM runtime, fonts and keyboard data.
- **tools/**: local asset preparation, cursor generator, animation frame recipes and loopback shim source.
- **docs/**: licensing and build provenance. The game assets are not included; their rights remain with their respective owners.

## Build and package

The repo includes tested ARMv7 hard-float binaries and a private runtime. Normal
installation does not require WSL, Docker, an IMG, or a compiler. The launcher
and VCMI interface default to English; text stored in your original Heroes III
data or custom maps may still be in the original language.

To rebuild the engine on Debian 12 or WSL with Docker:

```sh
git submodule update --init vendor/vcmi
git -C vendor/vcmi submodule update --init AI/FuzzyLite dependencies
docker build -t vcmi-kindle-armhf build-scripts
docker run --rm --cpus=1 --user "$(id -u):$(id -g)" -v "$PWD:/work" vcmi-kindle-armhf
```

The build pins the upstream commit, exports a clean source tree, applies the
patches and stages the ARM install under `build/armhf/job.*/install/usr`. It
never overwrites the known-good binaries in `extension/`. On an existing Debian
cross-build environment, run `bash build-scripts/build-vcmi.sh` directly. Use
`--prepare-only` to validate the upstream checkout and patch stack without a
compiler. `JOBS` defaults to 1.

Run `python3 tools/test-hero-input.py` and `python3 tools/check-menu.py` for the
launcher checks (the latter requires POSIX `sh`). Run
`python3 build-scripts/package-kual.py` from the committed repository to create
`dist/VCMI-Kindle-KUAL-v1.0.1.zip` from the Git index. The ZIP includes the standalone Windows installer, extension,
English instructions, license notices, and the manual preparation tools.
The package
excludes the installed profile, saved games, and generated assets derived from
commercial game data; run the local data preparation step after extraction.

On Windows, rebuild the installer using a Python development environment with
PyInstaller 6.22.3:

```powershell
.\build-scripts\build-windows-installer.ps1 -Python python
```

The packaged installer runs on 64-bit Windows. The included Kindle engine is
a separate 32-bit ARM hard-float binary.

## Engine patches

Apply the patches in patches/vcmi-1.7.5 to VCMI 1.7.5 in this order: static-creature-previews, fixed-hero-camera, patterned-building-flags, steady-battle-outlines. The last patch uses the E Ink profile helper introduced by patterned-building-flags.
