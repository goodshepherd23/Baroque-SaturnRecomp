# Baroque (Sega Saturn) on SaturnRecomp

Play Sting's **Baroque** (Sega Saturn, 1998) natively on Windows, using
[SaturnRecomp](https://github.com/sonsegajp/SaturnRecomp) by sonsegajp, an
experimental clean-room Sega Saturn runtime. The English fan translation is
supported.

SaturnRecomp runs the game's original SH-2 code through a fast interpreter on
real Saturn firmware. Despite the project's name it is **not** a finished static
recompilation (see its README). This kit adds the fixes Baroque needs, a
launcher, and settings that make it pleasant to play on a laptop.

> **You need your own game and BIOS.** This kit contains no Sega BIOS, no game
> data, and no SaturnRecomp code. On first launch it downloads SaturnRecomp's
> public source from the author's GitHub and builds it on your PC.

## What works

- Boots through the real Saturn BIOS into the opening movie, title, menus and
  full gameplay in the dungeon. Tested by the author through the opening area,
  not a full playthrough.
- **Full speed (60 fps)** on a 15 W Intel i7-1355U laptop when plugged in, at internal resolutions up to 3x. Battery
  play benefits from the power-mode switch below, but hasn't been measured in
  gameplay.
- **Saves**: Saturn internal backup RAM is kept in `game\backup.bin` in your
  [data folder](#where-your-files-live), outside the app folder.
- **Widescreen**: Baroque's own 16:9 mode, displayed correctly (see below).
- **Action Replay / GameShark codes** (see below).
- Keyboard and SDL-compatible controllers.

## What you need

- Windows 10 or 11, 64-bit, with a Vulkan-capable GPU (any recent Intel, AMD or NVIDIA).
- **Baroque (Japan), product T-33901G**, as a CUE/BIN disc image or a `.chd`,
  dumped from your own disc. The original Japanese release and the English fan translation
  (tested: v1.0.1) both identify as T-33901G.
- **A Sega Saturn BIOS** dumped from your own console (512 KB). A Japanese BIOS is
  recommended for this Japanese disc. The kit author used JP v1.01.
- About **2 GB** of free space and an internet connection for the first launch.

## Install

**Quiver Launcher:** add Baroque from the catalog and press Play.

**By hand:** extract the release zip anywhere and run `Baroque.exe`.

On first launch a setup window opens:

1. It asks for your Saturn BIOS, then your Baroque `.cue` (or `.chd`) file, and checks both.
   It reads the disc's header to confirm it is Baroque, T-33901G.
2. It downloads a portable copy of MSYS2 (the GCC compiler, about 1 GB, kept in
   `tools\` in the data folder). The download is verified by checksum.
3. It downloads SaturnRecomp at a fixed commit (`26c9715`), applies this kit's
   patches, and builds the runtime. That takes about 5 to 10 minutes. It also
   fetches libchdr (about 1 MB, checked file by file) so a `.chd` can be read directly.
4. It makes the cleaned-up movies (see below): it installs ffmpeg into the build
   tools and converts the disc's 13 movies, a couple of minutes. If this fails the
   game still starts and shows its own movies.
5. The game starts. Later launches start straight away.

To choose a different disc or BIOS, run `Baroque.exe --setup`. To rebuild the
runtime, run `Baroque.exe --rebuild`.

Setup skips the disc question when it finds a `.cue` or `.chd` in a `disc` folder
(next to `Baroque.exe` or in the data folder) or right next to `Baroque.exe`.

**Linux (Proton or Wine):** since v0.1.13 there is a Linux download,
`Baroque-SaturnRecomp-v<version>-linux-x64.tar.gz`. Its setup builds the same game
runtime on your PC without PowerShell or Windows. It needs an x86-64 PC, a distro
from 2022 or newer (glibc 2.34), Python 3.8 or newer, and about 1.5 GB of space. It
needs no root and installs no packages.

- **RecompLauncher:** install the Linux build and run its setup. If you already have the
  Windows build, updates keep you on it: use **Change Build…** in the game's settings
  and pick the Linux one. `Baroque.exe` then runs through Proton.
- **By hand:** unpack it, then run

  ```
  ./prepare-linux.sh --disc /path/to/Baroque.cue --bios /path/to/saturn-bios.bin
  wine Baroque.exe
  ```

  Everything stays in that folder. To update, unpack the new version over it and run
  `prepare-linux.sh` again. Add `--rebuild` to build the runtime again at any time.

The Windows download cannot set itself up on Linux: Wine and Proton only have a
placeholder for PowerShell that does nothing. A folder already set up on Windows in
portable mode (see below), with the disc in its `disc` folder, can be copied over and
started. The author tests the Linux setup on Ubuntu with Wine, not with Proton.

## Controls

| Saturn | Keyboard | Xbox-style controller |
| --- | --- | --- |
| D-pad | Arrow keys or WASD | D-pad or left stick; right stick for left and right |
| Start | Enter | Start |
| A / B / C | Z / X / C | A / B / RB |
| X / Y / Z | R / T / Y | X / Y / LB |
| L / R | Q / E | LT / RT |

**F1** opens the runtime's settings (resolution, fullscreen, filtering, volume, cheats).
**Esc** quits. The game starts fullscreen. Turn that off in F1 or with
`Fullscreen=0` in `settings.ini`.

In the dungeon, D-pad left and right turn the view, and L and R sidestep. So the right
stick turns the view too.

**Changing the controls.** Add a `[Controls]` section to `settings.ini` in your data folder
(see [Where your files live](#where-your-files-live)) with a line for each Saturn button you
want to change, then restart the game. For example, to sidestep with the left stick and turn
only with the right one:

```ini
[Controls]
Left  = Left, A, Pad Left, Right Stick Left
Right = Right, D, Pad Right, Right Stick Right
L     = Q, Pad LT, Left Stick Left
R     = E, Pad RT, Left Stick Right
```

- The Saturn buttons are `Up`, `Down`, `Left`, `Right`, `Start`, `A`, `B`, `C`, `X`, `Y`,
  `Z`, `L` and `R`. A line replaces everything that button had; buttons without a line
  keep the table above. Up to eight inputs per button.
- Keys: letters and digits, `Up`, `Return`, `Tab`, `Left Shift`, `Left Ctrl`, `Keypad 4`
  and so on (SDL's key names). Esc, F1, F2, Space and F keep their own jobs in the game window.
- Controller: `Pad A`, `Pad B`, `Pad X`, `Pad Y`, `Pad LB`, `Pad RB`, `Pad LT`, `Pad RT`,
  `Pad L3`, `Pad R3`, `Pad Start`, `Pad Back`, `Pad Up`, `Pad Down`, `Pad Left`,
  `Pad Right`, and `Left Stick` or `Right Stick` followed by `Up`, `Down`, `Left` or `Right`.
- `None` leaves a button without any input. A name the game doesn't know is skipped and
  noted in `game\runtime.log`.

## Higher resolution

**F1 > Graphics > Internal resolution** renders the game at up to **8x** the
Saturn's resolution. Plain SaturnRecomp stops at 4x. **6x** draws Baroque at
2112 x 1344, about 1440p, with much sharper walls and polygon edges. The 2D
HUD keeps its original artwork. You can also set `InternalScale=6` in
`settings.ini`. **Texture filtering** and **FXAA** in the same menu only take
effect above 1x.

Before v0.1.4, these settings did nothing in the dungeon itself, only in the
BIOS logo and menus. The dungeon was always drawn at the native 352 x 224.
v0.1.4 fixes that, so higher scales now really cost GPU time during play.

How high to go depends on your graphics. On a 15 W laptop with Intel Iris Xe
graphics, **3x** (1056 x 672) stayed at full speed in the dungeon, with 0.7%
of frames late, the same as 1x. 4x had 15% late frames and 5x had 29%. A
dedicated graphics card should manage 6x or more. If the dungeon stutters,
lower the scale.

## Frame interpolation

Baroque draws a new 3D picture every third display field, about 20 fps, like
the Saturn original. **F1 > Motion > Frame interpolation** (or **F2**) draws the frames in
between, so walking and turning look smooth at 60 Hz or more. Menus, text and
the HUD still update at the game's own rate.

Before v0.1.6 this setting did almost nothing in the dungeon: it repeated each
game frame, which only made camera motion look blurrier. Before v0.1.7 turning
still froze between the four compass directions; turning is now interpolated
too. Before v0.1.20 one polygon that could not be paired up held everything
connected to it still, often half the room, so the picture seemed to stutter and
jump. Now such a polygon moves along with the surface around it.

**Jitter.** The Saturn draws polygons with whole-pixel corners, and Baroque rounds
every corner on its own each frame, so distant blocks shake slightly and their
seams open and close. It is in the original game, but higher internal resolutions
and interpolation make it easier to see. While you turn or walk, the runtime
works out how each flat wall, floor and ceiling surface is moving and moves its
corners along smooth sub-pixel paths that stay within a pixel of the game's own
corners (since v0.1.8 for turning, v0.1.9 for walking). On recorded turns and
walks this cut the shaking of blocks against their neighbours to between a third
and a half. Standing still keeps the original game's slight wobble.

## Widescreen

Baroque has a built-in anamorphic widescreen mode for 16:9 TVs. To use it:

1. In the game, go to **Settings > TV Type** and choose **Wide**. The game keeps this in your save.
2. In `settings.ini` (in the data folder), set `Widescreen=1`.

The dungeon then shows a wider view at correct proportions. Menus and movies
look stretched in this mode, exactly as they did on a widescreen TV.

## Longer view distance

Baroque stops drawing the dungeon five map tiles ahead and darkens it on the way there.
To see further, set **View distance** to **Longer** in RecompLauncher, or `ViewDistance=1`
under `[Video]` in `settings.ini`, and restart the game. It then draws seven tiles ahead
and the darkness sets in later. That also makes nearby walls a little brighter and some
effects, such as fire, paler, so it is off by default. The game keeps its own speed.

## Cleaned-up movies

Baroque's movies are Cinepak at 352x224, which shows blocks and banding. Setup
decodes each movie from your disc with ffmpeg, smooths the blocks and banding,
doubles the size and keeps the result as MPEG-1 (704x448, about 200 MB in
`movies\` in the data folder). While a movie plays, the runtime recognises the
frame the game is showing and draws the cleaned copy of that same frame instead,
so timing, sound and the burned-in subtitles stay the game's own.

To see the original movies, set **Movies** to **Original** in RecompLauncher, or
`Movies=0` under `[Video]` in `settings.ini`. Movies are made from a `.cue` or
`.iso` image; with a `.chd` the game shows its own. On Linux the step uses your
system's `ffmpeg` if it is installed and is skipped otherwise.

## Audio buffer

`Baroque.exe` keeps 2048 frames (about 46 ms) of sound queued, twice
SaturnRecomp's default. In testing, that cut audio dropouts during the Sega
Saturn boot logo from 12 to 1. To change it, set `AudioBuffer=` under `[Audio]`
in `settings.ini`. Lower values (down to 256) reduce latency, and higher values
(up to 8192) help a slower PC.

## Cheats

Press **F1** and open the **Cheats** tab. All are off by default. They can be switched in the
Outer World only, not in the tower; those that are on keep working inside. The same switches
are on the game's page in RecompLauncher.

- Infinite HP, Infinite VT (checked against the game's memory)
- Faster level ups / max EXP, Max status (from almarsguides.com)
- Faster camera turning (2x). Baroque turns in 90-degree steps; this doubles how
  fast each step plays, and the view still stops square to the corridors.

Your save keeps what the HP, EXP and status cheats changed, so turning them off does not undo it.

`game\cheats.txt` in the data folder still works, anywhere in the game. Change the `-` in front of
a cheat's name to `+` to turn it on; the file is re-read while the game runs. You can paste in other Saturn Action Replay codes. Types `1` (16-bit write),
`3` (8-bit write) and `D` (16-bit compare) are supported. Master codes (`F`/`B`)
are not needed and are skipped.

## Performance and your power settings

Saturn emulation leans on one CPU core, so `Baroque.exe`:

- keeps the game on your fastest CPU cores at high priority, and
- **while the game runs**, switches Windows' power mode (Settings > System >
  Power) to **Best performance** for the power source in use, then **puts your
  original setting back when you quit**.

If you plug in or unplug mid-game, the other source is restored the next time
you switch to it. A pending restore is kept in `power-restore.txt` until it's
done.

## What this kit changes in SaturnRecomp

All of these are general fixes and features, not Baroque-specific hacks. They
are in `kit\patches`. Those from before v0.1.12 were offered back to the author in
[sonsegajp/SaturnRecomp#1](https://github.com/sonsegajp/SaturnRecomp/issues/1).

- **CD block `GetSectorInfo` (0x54) was missing.** Baroque re-read its sound
  driver forever and never left the BIOS.
- **The master SH-2's on-chip DMA interrupt was starved.** Baroque waits for it
  when entering the dungeon, which gave a black screen. (The slave CPU had
  already been fixed the same way upstream.)
- **Backup RAM was never saved.** In-game saves were lost on exit.
- **Keyboard focus** when the game is started from a launcher.
- **A `Widescreen` setting** for 16:9 presentation.
- **Internal resolution up to 8x** (was 4x).
- **Upscaling in the dungeon.** Baroque clears the screen there with a full-screen
  polygon instead of the VDP1 erase, so upscaling, texture filtering and FXAA
  fell back to the native picture. A full-screen opaque polygon now counts as a clear.
- **Frame interpolation in the dungeon.** Polygons were only paired between frames
  when their colour-table address matched, but Baroque swaps lighting tables every
  frame, and an edge shared by three faces froze the whole room. Both are fixed
  (`0004-dungeon-interpolation.patch`).
- **Frame interpolation while turning.** A turn moves the view about one wall-tile
  width per game frame, so identical tiles were paired with their neighbours and new
  faces at the screen edge froze the room. The camera shift is now detected from the
  whole picture and used to pair faces, and new faces get a history from their
  neighbours (`0005-turn-interpolation.patch`).
- **Less jitter while turning.** Corners are rounded to whole pixels independently,
  so neighbouring blocks shake against each other. During a turn one perspective
  mapping explains the whole picture to within that rounding; it now drives smooth
  sub-pixel corner paths (`0007-turn-stabilisation.patch`).
- **Less jitter while walking.** Near and far surfaces move differently, so each
  face is now predicted from the flat patch of faces around it; corners shared by
  several faces keep one value (`0008-walk-stabilisation.patch`).
- **No more frozen or stretched parts in between frames** (`0013-smoother-interpolation.patch`).
  Every corner that polygons share gets one path, unpaired polygons follow their neighbours, and
  only a polygon with no usable path holds still. On a recorded walk, polygons kept moving went
  from 59% to 99.7%. Triangles with sub-pixel corners no longer spill over the area around them.
- **`.chd` disc images** (`0003-chd-disc-support.patch`). The disc layer reads a MAME CD
  `.chd` through [libchdr](https://github.com/rtissera/libchdr) (BSD-3-Clause, pinned in
  `kit\libchdr.sha256`) as if it were one BIN, so `.cue`/`.bin` and `.iso` behave exactly as
  before. Only raw 2352-byte CD images are supported, which is what Saturn CHDs are.
- **More kinds of `.cue` sheet** (`0009-cue-sheet-compat.patch`). Unquoted file names, lowercase
  keywords, UTF-8 with a byte-order mark, UTF-16, and file or folder names outside the PC's own
  language (Japanese, say) used to fail in setup, or pass setup and then not open in the game.
- **Interpolation on Intel Arc cards** (`0010-gpu-local-buffers.patch`). The picture buffers now
  go in the graphics card's own memory when the CPU can reach it. On an Arc Pro B50 at 120 Hz that
  took the game from about 31 fps with constant sound dropouts to 59. An RTX 4060 was already fine
  and did not change.
- **Cleaned-up movies** (`0011-cleaned-movies.patch`, `kit\movies.py`). See
  [Cleaned-up movies](#cleaned-up-movies). The runtime decodes them with
  [pl_mpeg](https://github.com/phoboslab/pl_mpeg) (MIT, one header, fetched at a fixed
  commit and checked by SHA-256); [FFmpeg](https://ffmpeg.org) makes them at setup.
- **Controls you can change** (`0012-controls.patch`), and turning with the right stick.
- **Longer view distance**, off by default (`0014-view-distance.patch`). The runtime changes
  the limits in the game's own code while it is in memory; the disc image is not touched.
  Seven tiles stay within the 255 models the game can put in one picture; ten did not.
- **Faster frame interpolation** (`0015-faster-interpolation.patch`). Pairing up the polygons of
  two pictures compared every group of candidate motions with every other one and read each
  texture byte by byte. It now looks only at neighbouring groups and compares textures
  directly, with the same result in about a third of the time.
- **Action Replay code support** (`cheats.txt`), and a Cheats tab in F1 (`0016-cheats-page.patch`).
- Two small diagnostics improvements.

The runtime is built with a performance profile (PGO) recorded while playing
Baroque. If your compiler version can't use it, setup builds the standard
version instead, which is a little slower.

## Where your files live

Since v0.1.2, your saves, settings and the build cache are kept **outside the
app folder**, in a per-user data folder:

```
%LOCALAPPDATA%\Baroque-SaturnRecomp
```

Paste that into File Explorer's address bar to open it. A launcher update
(Quiver replaces the whole app folder) therefore no longer touches your saves,
and the runtime doesn't have to be rebuilt from a fresh 1 GB download.

```
App folder (replaced by updates)
  Baroque.exe          launcher (run this)
  kit\                 setup script, patches, profile, templates
  portable.txt         optional, see below

Data folder (%LOCALAPPDATA%\Baroque-SaturnRecomp)
  game\backup.bin      your saves
  game\cheats.txt      Action Replay codes
  game\game.toml       which disc to play (written by setup)
  game\console.bin     Saturn clock/language settings
  game\runtime.log     log of the last game session
  settings.ini         runtime settings (F1 menu)
  bios\saturn.bin      a copy of your BIOS
  runtime\             the built runtime
  movies\              cleaned-up movies, about 200 MB (made again by setup if deleted)
  tools\, build\       build tools and SaturnRecomp source, about 1 GB (can be
                       deleted; they are downloaded again if a rebuild is needed)
  setup.log            log of the last setup
  launcher.log         what the launcher moved, and errors
  power-restore.txt    only while a power-mode restore is pending
```

Started from RecompLauncher, on Windows and on Linux, the data folder is `recompdata` inside the
game's folder, your saves too, so RecompLauncher can carry them between a Windows PC and a Linux
one. When you run `prepare-linux.sh` by hand, everything is in the app folder.

**Backing up:** copy `game\backup.bin` from the data folder. To restore, quit
the game and put it back in the same place.

**Updating from v0.1.1 or older:** the first launch of v0.1.2 moves your files
from the app folder to the data folder: saves, cheats, settings, BIOS copy and
the build tools. Anything already in the data folder is never overwritten; the
old copy is then left where it was and `launcher.log` says so. If an update
already replaced the app folder and you saved `backup.bin` by hand, put it in
the data folder's `game\` folder (create it if needed), or in the new app
folder's `game\` folder before the first launch.

**Portable mode:** create an empty file named `portable.txt` next to
`Baroque.exe` to keep everything in the app folder instead, as v0.1.1 did.
Updates that replace the app folder then delete your saves, so back them up.

The disc image is never copied. Keep it outside the app folder too, or setup
will ask for it again after an update.

## Troubleshooting

- **Linux: the game closes with exit code 5 when you change any setting:** v0.1.13's Linux
  setup built the runtime in a way that crashed there. Update to v0.1.14 or newer and run
  setup again; it rebuilds the runtime once. Windows was not affected.
- **Setup failed:** `setup.log` in the data folder has the details. Run
  `Baroque.exe` again to retry; finished steps are skipped.
- **"Not Baroque (T-33901G)":** choose the `.cue` (or `.chd`) of the Japanese disc, and keep
  every `.bin` a `.cue` lists next to it.
- **"That CHD is not a Sega Saturn disc image":** the `.chd` is not a raw Saturn CD
  (a DVD or PS2 image, say). Use a CD `.chd` or the `.cue`.
- **Setup works but the game closes straight away:** before v0.1.12 some `.cue` sheets did this (see
  [#14](https://github.com/goodshepherd23/Baroque-SaturnRecomp/issues/14)). Update, then run `Baroque.exe --setup`.
- **The game stopped with an error:** see `game\runtime.log` in the data folder.
- **Slowdown:** lower the internal resolution in F1 (3x is smooth on Intel Iris Xe), close other heavy programs, and on a laptop, plug in.

## RecompLauncher

`recomplauncher.json` and `prepare-baroque.cmd` let RecompLauncher ask for the disc (`.cue`,
`.chd` or `.iso`) and the BIOS on its setup screen, run setup without windows, and start
the game. They call the same `kit\setup.ps1` as `Baroque.exe`. The Linux download has
`prepare-linux.sh` and `kit/setup_linux.py` instead.

The launcher's game page also shows the options from `settings.ini`: window mode, internal
resolution (1x to 8x), texture filtering, FXAA, model smoothing, widescreen, view distance, frame interpolation,
volume, mute, the audio buffer and the cheats. It edits the same file F1 does, in the data folder, so both
always agree.

Started from RecompLauncher, the data folder is the game's own `recompdata` folder inside its
install folder (the launcher passes it as `RECOMPLAUNCHER_DATA`), even with `portable.txt`. The
launcher moves, backs up and uninstalls it along with the game. Nothing is moved there from
`%LOCALAPPDATA%\Baroque-SaturnRecomp` or the app folder, and those are left as they are: if you
played from RecompLauncher before, quit the game and copy your files (at least `game\backup.bin`
and `settings.ini`) from `%LOCALAPPDATA%\Baroque-SaturnRecomp` into `recompdata` by hand, or
restore your saves from the launcher's backups. On Linux, v0.1.13 to v0.1.15 kept the saves in the Proton
prefix, at `AppData/Local/Baroque-SaturnRecomp/game/backup.bin`: copy that file to
`recompdata/game/backup.bin`, or restore it the same way. Started without RecompLauncher, nothing changes.

## Antivirus warnings

`Baroque.exe` is a small, unsigned launcher, and some antivirus engines flag programs that do what it does:

- It runs `kit\setup.ps1` in PowerShell for setup. Before that it runs PowerShell once, hidden, to check that it
  works (Wine and Proton only have a placeholder).
- It starts the game, `runtime\saturnwin.exe`, which setup built on your PC.
- It runs Windows' `powercfg.exe`, hidden, to switch the power mode while you play and to put it back.
- If you plugged in or unplugged while playing, it leaves a hidden copy of itself running
  (`Baroque.exe --restore-power`) that puts the other power source's setting back once you switch to it, then
  exits. It gives up after a week.

From v0.1.16, releases are built by GitHub Actions from this repository's source
(`.github/workflows/release.yml`). To check that your download is one of those builds:

`gh attestation verify Baroque-SaturnRecomp-v0.1.22-windows-x64.zip --repo goodshepherd23/Baroque-SaturnRecomp`

## Legal

This project is not affiliated with or endorsed by Sega, Sting or the
SaturnRecomp author. Baroque is a trademark of its owners. No BIOS, game data or
SaturnRecomp code is distributed here. SaturnRecomp has no license at the time
of writing, so it is built from the author's public source on your PC, and this
repository contains only patches. Dump your own disc and BIOS.

This kit (launcher, setup, patches, configuration) is MIT licensed; see
`LICENSE`. It was developed with AI assistance (Claude).
