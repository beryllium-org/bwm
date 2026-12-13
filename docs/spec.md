# BWM — single-surface bitmap window manager

BWM targets CircuitPython MCUs running Beryllium OS Micro. Apps retain their
own Beryllium processes and state; BWM owns display composition and input.

## Window model

- One `Window` corresponds to one app process, one title and one offscreen
  8-bit `displayio.Bitmap` exactly the monitor's width and height. App windows
  have no displayio Group and no screen position.
- Widgets draw into that bitmap through a clipped `Canvas`. Since the bitmap
  is the monitor surface, drawing cannot bleed into another app's content.
- All bitmaps use the renderer's shared 256-entry palette. Slots 0-5 are
  desktop, window background, foreground, accent, dim and bar respectively.
- Only the focused app is ticked by the WM loop, as before. Other app
  processes and surfaces remain alive but are not attached to the scene.

The WM has two modes:

- **Overview** (initial): the focused bitmap is nearest-neighbor downscaled
  into a cached preview centered above the bottom bar. The scale is 90% of
  the display: 320x240 becomes 288x216 at `(16, 7)`. Direction
  keys (arrows/wasd/hjkl), touch swipes and trackball flicks move backward
  or forward through the ordered app list. Enter, Space, click and tap
  accept the focused app.
- **Fullscreen**: the focused bitmap's TileGrid is displayed directly at 1:1,
  with no scaling or copying, and the bar is hidden.

`bitmaptools.rotozoom` performs the preview scale when available. A small
pure-Python nearest-neighbor fallback is retained for host tests and firmware
without it. Preview scaling runs only when focus first needs a preview or the
surface revision changes, not unconditionally per frame. Widgets update the
revision automatically; direct bitmap writers call `win.changed()`.

`Ctrl+P` (0x10) toggles modes. `Ctrl+Q` requests a
graceful quit and force-reaps after the existing grace period. `Ctrl+Space`
(the byte pair `0x24 0x20`) or `Alt+L` (the byte pair `0x1B 0x6C`; cardputer
only, the T-Deck cannot produce Alt) toggles locked mode. Locking hides app
surfaces,
leaves the desktop and overview bar visible, adds a dim gray `Locked` label
at the top-left, then fades brightness to zero in tdeckVT-style 0.025 steps
after 15 lit polls. Any keyboard key or arrow while locked briefly restores
the saved brightness and re-fades after the same lit window, without
unlocking (tdeckVT's locked wake). Unlocking restores the previous mode and
fades back to the saved brightness. All other input is discarded while
locked. Ctrl-C
(0x03) is delivered to the focused app as the raw key `ctrl_c`; it does not
exit BWM. The launcher is the only app spawned at boot and is primary:
quitting it reaps every child and exits BWM. App exceptions remain isolated
to their app.

## App protocol

A BWM app is a Beryllium OS Micro process exposing:

    setup(win)   # declare title/scheme and build controls
    tick(win)    # called for the focused app each WM loop (~30 ms)

The app-facing API is unchanged:

    win.title = "Files"
    win.scheme = "directional+ok"
    win.label(text, x=0, y=0, dim=False)
    win.menu(items, x=0, y=0, w=None, h=None,
             on_ok=None, on_alt=None, on_back=None)
    win.dispatch(on_event=None)
    win.events()
    win.clear()
    win.launch("name")
    win.close()

`Menu` callbacks receive the picked item; `on_back()` takes no arguments.
Labels support `set_text()`. Menus consume up/down/ok/alt/back before leftover
actions reach `on_event`. Input schemes and raw event forms are specified in
`docs/input-schemes.md`.

Surface access for custom apps:

    win.w, win.h            # monitor dimensions
    win.bitmap              # full-size Bitmap; 8-bit only (see mono below)
    win.content             # clipped Canvas used by the widget kit
    win.changed()           # invalidate the cached overview preview
    win.wallpaper()         # shared desktop wallpaper Canvas, or None
    win.wallpaper_changed() # invalidate the wallpaper after direct edits

Draw pixels and sprites through the Canvas API, not raw bitmap writes --
the API is the only path that is portable across color depths:

    canvas.px(x, y, color)         # one pixel from a palette index
    canvas.px_read(x, y)           # stored value at (x, y), or None off-canvas
    canvas.sprite(x, y, sprite, colors, bg=None, scale=None)
                                   # sprite = (w, h, bytes), 2 bits/pixel,
                                   # MSB-first rows; v==0 transparent (or bg),
                                   # v>=1 draws colors[v-1]; scale, when
                                   # given, is the destination edge for a
                                   # square source (nearest-neighbor)

Sprite data is static bytes in the app's own code, so games need no heap
sheet at all. In mono, `px_read` returns the stored 0/1 value, not the
logical index that was drawn -- enough for hit tests, not color identity.

## Mono mode (1bpp low-RAM rendering)

When the heap reports under 110 KB free at startup (`gc.mem_free()`), the
renderer runs in mono: one 2-entry palette (slate back, orange ink
-- the launcher accent as the panel renders it), 1-bit surfaces, and no
overview previews -- in overview the
focused app is not drawn at all; its name is shown centered instead, so
the mode switch is unmistakable. Every allocation stays under
~4.2 KB, which a fragmented low-RAM heap reliably provides. No kernel
state is consulted for the decision.

Apps stay unaware: the widget kit remaps every logical palette index on
write (background-ish slots to 0, everything else to 1). Apps that draw
through `win.label/menu/...`, the Canvas methods or `px/sprite` work in
both modes unchanged; raw `win.bitmap[x, y] = index` writes with indexes
above 1 are 8-bit only. `widgets.mono()` tells an app the mode when a
visual decision genuinely needs it. Selections invert: an accent-less
selected list row fills light with dark text, since mono has no dim
tone to mark it with.

The wallpaper is the desktop background: one displayio Bitmap the size of
the display minus the bar (320x230 on the T-Deck), owned by the renderer and
shown as the bottom layer in every mode (behind overview previews, the bar,
and the locked overlay). It defaults to flat desktop gray. An app repaints
it with the Canvas API (`fill`, `rect`, `pixel`) and calls
`win.wallpaper_changed()` afterwards, mirroring `win.changed()`.

Apps never touch the root Group, display object or palette. Filesystem listings
use `be.api.fs.listdir()` seven-field entries and `be.api.fs.isdir()` for type
decisions. See `docs/desktop-format.md` for launcher discovery.

## Widget kit

    Canvas(width, height)                         # .bitmap, .fill(), .rect()
    Label(canvas, x, y, text, tier=None, dim=False)
    ListView(canvas, x, y, w, h, items, tier=None)
    Button(canvas, x, y, w, h, label, filled=False)
    SoftkeyRow(canvas, x, y, w, keys)

The kit keeps the existing 3x5 / 5x7 / 8x13 font ladder. Glyph pixels, fills,
frames and selection carets are written directly to the target bitmap. Native
`bitmaptools.fill_region` accelerates clipped rectangles when available.

## Rendering and memory

The root scene contains a desktop TileGrid, a surface group holding exactly
one app/preview TileGrid, and a bar group. Switching focus replaces only that
one visible surface. There are no tiled app Groups. The desktop TileGrid is
the shared wallpaper surface (see the Window API above).

On a 320x240 display each app surface holds 76,800 pixel bytes and each
288x216 preview holds 62,208 pixel bytes, plus displayio object overhead. The
wallpaper holds 73,600 bytes (320x230) and the bar 3,200. This model targets
boards with PSRAM, such as the ESP32-S3 T-Deck.

The renderer disables `auto_refresh` while BWM owns the display and calls
`refresh()` once per WM loop. Shutdown restores the previous auto-refresh
state before leaving graphics mode.

## Display takeover

BWM requires a console with `mode(graphics)` and settable `gui_group`, plus
keyboard and/or `read_mouse()` input. `ttyDISPLAY0` is preferred when it
qualifies. Entry order is fixed: `enable()` when needed, install a new
`gui_group`, then `mode(True)`. `enable()` is optional on other consoles but
must precede graphics mode on tdeckVT because it opens the keyboard gate.

Shutdown restores auto-refresh, calls `mode(False)`, restores the previous
`gui_group`, and calls `disable()` only if BWM enabled the console. Failed
entry rolls back the same operations. There is no raw display fallback.
