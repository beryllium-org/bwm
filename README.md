# BWM — Beryllium Window Manager

BWM is a process-per-app window manager for Beryllium OS Micro. Each app owns
an offscreen, monitor-sized 8-bit `displayio.Bitmap`. Only the focused app's
surface is ever attached to the display scene, so app content cannot spill
into another window or onto the desktop.

- **Overview:** the focused surface is nearest-neighbor scaled to a centered
  preview (288x216 on a 320x240 display), with the desktop and bottom app bar
  visible. Direction keys, touch swipes and trackball flicks move through the
  ordered app list (up = previous, down = next). Enter, Space, click or tap
  accepts the focused app.
- **Fullscreen:** the focused surface is displayed directly at 1:1 and the bar
  is hidden.
- **Chords:** `Ctrl+P` toggles modes, `Ctrl+Q` closes the focused app in
  any mode (no overview detour needed), and
  `Ctrl+Space` locks/unlocks the display, as does `Alt+L` (cardputer only,
  the T-Deck cannot produce Alt). While locked, any key briefly wakes
  the backlight (tdeckVT-style) without unlocking. Ctrl-C is forwarded to the
  focused app. On the T-Deck, which has no Ctrl key, the chords are produced
  with the tdeckVT `$` compose prefix (`$`+`P`, `$`+`Q`, `$`+`Space`); on
  other boards press the literal Ctrl combinations.
  The launcher is the primary app; quitting it exits BWM.

## Wallpaper

The desktop gray is a shared surface any app can repaint:

    canvas = win.wallpaper()          # display minus the bar (320x230), or None
    canvas.fill(color); canvas.rect(...)  # draw with the widget-kit Canvas API
    win.wallpaper_changed()           # invalidate after direct bitmap edits

The default is flat desktop gray, so nothing changes until an app draws. The
wallpaper is the bottom layer: behind overview previews and the bar, and it
stays visible in locked mode.

BWM needs a virtual console exposing the tdeckVT `mode`/`gui_group` contract
plus keyboard or `read_mouse()` input. There is no raw display fallback.

## Layout

    bwm/            core window API, input actions, bitmap widgets, renderer
    apps/           launcher, files, system status, snake and help apps
    tests/          host-run test harness (CPython, no hardware)
    docs/           binding protocol and input specifications
    files/          package payload: bwm.py, bwm.lja, bwm.txt
    scripts/        package generators
    submodules/jz   vendored packer used by generate_package.py

## Build

    make modules
    make package       # stages apps/library and packs bwm.jpk
    make clean

Installing the package creates `/bin/bwm.lja`, `/bin/bwm/bwm.py`, the apps in
`/bin/bwm/bwm_*.py`, and the library in `/bin/bwm/bwm/`. Generated installer,
uninstaller and strap files must not be edited directly.

## Adding an app

Create `apps/my_app.py` with the unchanged app protocol:

    def setup(win):    # title, input scheme and controls
    def tick(win):     # called for the focused app each WM loop

Use `win.label(...)`, `win.menu(...)`, `win.dispatch(...)`, `win.events()`,
`win.launch(...)` and `win.close()`. The full API is in `docs/spec.md`; input
schemes are in `docs/input-schemes.md`. Apps may also draw directly into
`win.bitmap`, then call `win.changed()` to invalidate the overview preview.

Follow `docs/standards.md`: use `vr()` state and `be.api.fs.open`, never
builtin `open()` on-device. Add a `.desktop` entry under
`/etc/share/applications/` and a `package_files.txt` install line:

    file my_app.py /bin/bwm/my_app.py

`make package` stages apps from `apps/` and library modules from `bwm/`; do
not run it merely to test host changes. The host suites run directly:

    python3 tests/test_core.py
    python3 tests/test_actions.py
    python3 tests/test_renderer_takeover.py
    python3 tests/test_launcher.py
    python3 tests/test_pump.py
