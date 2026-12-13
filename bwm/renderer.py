"""Single-surface bitmap compositor, palette and console takeover for BWM."""

import sys

try:
    import displayio
except ImportError:
    displayio = None

try:
    import bitmaptools
except ImportError:
    bitmaptools = None

_be = sys.modules.get("be")  # peek the running kernel; never import be

DESKTOP = 0
WINBG = 1
FG = 2
ACCENT = 3
DIM = 4
BAR = 5

_COLORS = (0x22262E, 0x000000, 0xE9EDF2, 0x3D8BFD, 0x707479, 0x3A3F46)
_BAR_H = 10
_CONSOLE = "ttyDISPLAY0"
_PREVIEW_NUMERATOR = 90
_PREVIEW_DENOMINATOR = 100  # 10% zoom-out
_palette = None
_mono = None  # None = undecided until first palette build
_wallpaper = None
_wallpaper_revision = 0


def mono():
    """The mono mode decision, made lazily and cached.

    A fragmented low-RAM heap cannot host 8-bit surfaces: below the
    threshold the WM runs 1-bit, where every allocation stays under
    ~4.2 KB. No kernel state is consulted.
    """
    global _mono
    if _mono is None:
        import gc

        try:
            free = gc.mem_free()
        except AttributeError:
            free = 1 << 30  # host runs without a real heap: 8-bit
        _mono = free < 110_000
        kit = _kit()
        if kit is not None:
            kit.set_mono(_mono)
    return _mono


def set_mono(on):
    """Force mono off/on before the first palette build (host/tests)."""
    global _mono, _palette
    _mono = bool(on)
    _palette = None
    kit = _kit()
    if kit is not None:
        kit.set_mono(_mono)


def _set_wallpaper(canvas):
    """Publish (or clear, on shutdown) the shared wallpaper Canvas."""
    global _wallpaper, _wallpaper_revision
    _wallpaper = canvas
    _wallpaper_revision += 1


def wallpaper():
    """The shared desktop wallpaper Canvas (display minus the bar), or None."""
    return _wallpaper


def wallpaper_changed():
    """Invalidate after direct drawing into the wallpaper bitmap.

    Mirrors win.changed(): the revision bump is what app-visible state
    tracks; the display scene itself picks bitmap edits up on the next
    renderer flush.
    """
    global _wallpaper_revision
    _wallpaper_revision += 1


def _mode_console(con):
    return hasattr(con, "mode") and hasattr(con, "gui_group")


def find_console():
    """Return the preferred mode/gui_group virtual console, or None."""
    if _be is None:
        return None
    try:
        consoles = _be.pv[0]["consoles"]
    except Exception:
        return None
    first = consoles.get(_CONSOLE)
    if first is not None and _mode_console(first):
        return first
    for name in consoles:
        if _mode_console(consoles[name]):
            return consoles[name]
    return None


class _FallbackPalette:
    """A minimal list-backed palette for host runs without displayio."""

    def __init__(self, size):
        self._colors = [0] * int(size)

    def __len__(self):
        return len(self._colors)

    def __getitem__(self, index):
        return self._colors[index]

    def __setitem__(self, index, value):
        self._colors[index] = value


def get_palette():
    """The shared palette; slots 0-5 are BWM's colors.

    Mono mode builds a 2-entry palette instead (dark background, light
    foreground) -- combined with the kit's color remap this is what makes
    1-bit rendering transparent to apps.
    """
    global _palette
    mono()
    if _palette is None:
        pal = None
        if displayio is not None:
            try:
                if _mono:
                    pal = displayio.Palette(2)
                    pal[0] = _COLORS[DESKTOP]  # the slate back, as before
                    # the tdeck's BGR panel renders _COLORS[ACCENT] as this
                    # orange; the cardputer's RGB panel would show it blue
                    pal[1] = 0xFD8B3D
                else:
                    pal = displayio.Palette(256)
                    for i in range(256):
                        pal[i] = 0
                    for i in range(len(_COLORS)):
                        pal[i] = _COLORS[i]
            except (AttributeError, TypeError, ValueError):
                pal = None
        if pal is None:
            pal = _FallbackPalette(2 if _mono else 256)
            if _mono:
                pal[0] = _COLORS[DESKTOP]  # the slate back, as before
                pal[1] = 0xFD8B3D  # the launcher accent's orange
            else:
                for i in range(len(_COLORS)):
                    pal[i] = _COLORS[i]
        _palette = pal
    return _palette


def _kit():
    try:
        from . import widgets
    except ImportError:
        try:
            import widgets
        except ImportError:
            return None
    return widgets


def preview_geometry(width, height):
    """Centered preview rectangle in the desktop area above the bar."""
    pw = max(1, width * _PREVIEW_NUMERATOR // _PREVIEW_DENOMINATOR)
    ph = max(1, height * _PREVIEW_NUMERATOR // _PREVIEW_DENOMINATOR)
    available = max(1, height - _BAR_H)
    if ph > available:
        ph = available
        pw = max(1, width * ph // height)
    return ((width - pw) // 2, (available - ph) // 2, pw, ph)


def _downscale_python(src, dst):
    xs = [(x * src.width) // dst.width for x in range(dst.width)]
    for y in range(dst.height):
        sy = (y * src.height) // dst.height
        for x in range(dst.width):
            dst[x, y] = src[xs[x], sy]


def downscale(src, dst):
    """Nearest-neighbor scale into dst, using native rotozoom when present."""
    scale = min(dst.width / src.width, dst.height / src.height)
    if bitmaptools is not None:
        try:
            dst.fill(WINBG)
            bitmaptools.rotozoom(
                dst,
                src,
                ox=0,
                oy=0,
                px=0,
                py=0,
                angle=0.0,
                scale=scale,
            )
            return
        except (AttributeError, TypeError, ValueError):
            pass
    _downscale_python(src, dst)


class Renderer:
    """Own the desktop, one visible app TileGrid and the overview bar."""

    def __init__(self, width=None, height=None):
        self.width = width
        self.height = height
        self.root = None
        self.desktop = None
        self.surface_group = None
        self.titlegroup = None
        self.surface = None
        self._label_canvas = None
        self._label_tile = None
        self._label_key = None
        self.bargroup = None
        self.palette = None
        self._bar_canvas = None
        self._bar_state = None
        self._surface_key = None
        self._surface_window = None
        self._con = None
        self._mode = False
        self._prev_group = None
        self._did_enable = False
        self._built = False
        self._auto_prev = None
        self._auto_off = False

    def connect(self):
        if self._built:
            return True
        if displayio is None or not self._takeover():
            return False
        self._build()
        self._built = True
        return True

    def _build(self):
        self.palette = get_palette()
        if self.root is None:
            self.root = displayio.Group()
        self.desktop = displayio.Group()
        self.surface_group = displayio.Group()
        self.titlegroup = displayio.Group()
        self.bargroup = displayio.Group()
        self.root.append(self.desktop)
        self.root.append(self.surface_group)
        self.root.append(self.titlegroup)
        self.root.append(self.bargroup)
        if self.width and self.height:
            h = max(1, self.height - _BAR_H)
            kit = _kit()
            if kit is not None:
                canvas = kit.Canvas(self.width, h)
                canvas.fill(DESKTOP)
                bmp = canvas.bitmap
                _set_wallpaper(canvas)
            else:
                import gc

                gc.collect()
                bmp = displayio.Bitmap(self.width, h, 2 if _mono else 256)
                bmp.fill(DESKTOP)
            self.desktop.append(
                displayio.TileGrid(bmp, pixel_shader=self.palette, x=0, y=0)
            )

    def _takeover(self):
        if _be is None:
            return False
        con = find_console()
        return self._takeover_mode(con) if con is not None else False

    def _takeover_mode(self, con):
        """Enter with enable() -> gui_group -> mode(True), in that order."""
        try:
            prev_group = con.gui_group
        except Exception:
            prev_group = None
        try:
            was = bool(getattr(con, "enabled", False))
        except Exception:
            was = False
        did_enable = False
        attempted = False
        try:
            if not was and hasattr(con, "enable"):
                con.enable()
                did_enable = True
            con.gui_group = displayio.Group()
            attempted = True
            con.mode(True)
        except Exception:
            if attempted:
                try:
                    con.mode(False)
                except Exception:
                    pass
            if prev_group is not None:
                try:
                    con.gui_group = prev_group
                except Exception:
                    pass
            if did_enable:
                try:
                    con.disable()
                except Exception:
                    pass
            return False
        self.root = con.gui_group
        display = getattr(con, "display", None)
        if self.width is None and display is not None:
            self.width = getattr(display, "width", None)
        if display is not None and hasattr(display, "auto_refresh"):
            try:
                self._auto_prev = display.auto_refresh
                display.auto_refresh = False
                self._auto_off = True
            except Exception:
                self._auto_prev = None
                self._auto_off = False
        if self.height is None and display is not None:
            self.height = getattr(display, "height", None)
        self._con = con
        self._mode = True
        self._prev_group = prev_group
        self._did_enable = did_enable
        return True

    @property
    def console(self):
        return self._con

    def flush(self):
        if not self._auto_off or self._con is None:
            return
        display = getattr(self._con, "display", None)
        if display is not None:
            try:
                display.refresh()
            except Exception:
                pass

    def shutdown(self):
        """Restore auto_refresh, text mode, previous group and enable state."""
        _set_wallpaper(None)
        con = self._con
        if con is None:
            return
        self._con = None
        self._mode = False
        if self._auto_off:
            self._auto_off = False
            display = getattr(con, "display", None)
            if display is not None and hasattr(display, "auto_refresh"):
                try:
                    display.auto_refresh = self._auto_prev
                except Exception:
                    pass
            self._auto_prev = None
        try:
            con.mode(False)
        except Exception:
            pass
        if self._prev_group is not None:
            try:
                con.gui_group = self._prev_group
            except Exception:
                pass
        self._prev_group = None
        if self._did_enable:
            self._did_enable = False
            try:
                con.disable()
            except Exception:
                pass
        self.root = None
        self.desktop = None
        self.surface_group = None
        self.titlegroup = None
        self.surface = None
        self.bargroup = None
        self._label_canvas = None
        self._label_tile = None
        self._label_key = None
        _set_wallpaper(None)
        self._bar_canvas = None
        self._surface_key = None
        self._surface_window = None
        self._built = False

    def add_window(self, window):
        """Allocate one monitor-sized offscreen surface for an app."""
        kit = _kit()
        if not self._built or kit is None or not self.width or not self.height:
            return None
        content = kit.Canvas(self.width, self.height)
        window.content = content
        window.bitmap = content.bitmap
        window.w = self.width
        window.h = self.height
        window._preview = None
        window._preview_revision = -1
        return content

    def drop_window(self, window):
        if window is None:
            return
        if self._surface_window is window:
            self._clear_surface()
        window.bitmap = None
        window.content = None
        window._preview = None
        window._preview_revision = -1

    def _clear_surface(self):
        if self.surface_group is not None:
            while len(self.surface_group):
                self.surface_group.pop()
        self.surface = None
        self._surface_key = None
        self._surface_window = None

    def _set_surface(self, window, key, bitmap, x, y):
        if key == self._surface_key:
            return
        while len(self.surface_group):
            self.surface_group.pop()
        self.surface = displayio.TileGrid(
            bitmap, pixel_shader=self.palette, x=int(x), y=int(y)
        )
        self.surface_group.append(self.surface)
        self._surface_key = key
        self._surface_window = window

    def _show_label(self, title, y=None):
        """Overview: the app name centered on a small cached strip.

        y None centers the strip in the desktop area above the bar.
        """
        kit = _kit()
        if kit is None or not self.width:
            return
        text = str(title or "")
        if not text:
            self._hide_label()
            return
        font = kit.tier_font(0)
        lh = kit._font_height(font) + 2
        key = (text, self.width, lh)
        if self._label_key != key:
            import gc

            if (
                self._label_canvas is None
                or self._label_canvas.width != self.width
                or self._label_canvas.height != lh
            ):
                gc.collect()
                self._label_canvas = kit.Canvas(self.width, lh)
            canvas = self._label_canvas
            canvas.fill(kit.PAL_BG)
            tw = kit._text_width(font, text)
            kit._draw_text(
                canvas,
                max(0, (self.width - tw) // 2),
                1,
                font,
                text,
                kit.PAL_FG,
                kit.PAL_BG,
                self.width,
            )
            self._label_key = key
            self._hide_label()  # force a tile rebuild on the new bitmap
        if self.titlegroup is None:
            return
        if y is None:
            y = (self.height - _BAR_H - lh) // 2
        if self._label_tile is None:
            self._label_tile = displayio.TileGrid(
                self._label_canvas.bitmap, pixel_shader=self.palette, x=0, y=int(y)
            )
            self.titlegroup.append(self._label_tile)
        else:
            self._label_tile.x = 0
            self._label_tile.y = int(y)

    def _hide_label(self):
        if self._label_tile is not None and self.titlegroup is not None:
            while len(self.titlegroup):
                self.titlegroup.pop()
            self._label_tile = None

    def present(self, window, overview):
        """Show only window's bitmap, directly or as its cached preview.

        Mono mode has no previews: overview shows the app's name alone,
        so the heap never sees a second fat bitmap. The 8-bit overview
        shows no title at all -- the preview is its own identity there;
        the mono title strip is the only one.
        """
        if not self._built:
            return
        if window is None or window.bitmap is None:
            self._clear_surface()
            self._hide_label()
            return
        if not overview:
            self._hide_label()
            self._set_surface(window, (window, False), window.bitmap, 0, 0)
            return
        if _mono:
            self._clear_surface()
            self._show_label(window.title)
            return
        x, y, w, h = preview_geometry(self.width, self.height)
        import gc

        preview = window._preview
        if preview is None or (preview.width, preview.height) != (w, h):
            gc.collect()
            preview = displayio.Bitmap(w, h, 256)
            window._preview = preview
            window._preview_revision = -1
        revision = window.content.revision
        if window._preview_revision != revision:
            downscale(window.bitmap, preview)
            window._preview_revision = revision
        self._set_surface(window, (window, True, id(preview)), preview, x, y)

    def bar(self, titles, focus, show=True, battery=None):
        """Draw the bottom app strip only when its state changes.

        battery: a valid 0..100 int (bools excluded) draws the percentage
        right-aligned in the micro font; anything else draws nothing.
        """
        if not self._built:
            return
        state = (tuple(titles), focus, show, self.width, self.height, battery)
        if state == self._bar_state:
            return
        self._bar_state = state
        while len(self.bargroup):
            self.bargroup.pop()
        if not show or not self.width or not self.height:
            return
        kit = _kit()
        if kit is None:
            return
        kit.set_palette(self.palette)
        kit.set_screen(self.width, self.height)
        if self._bar_canvas is None or self._bar_canvas.width != self.width:
            self._bar_canvas = kit.Canvas(self.width, _BAR_H)
        canvas = self._bar_canvas
        canvas.fill(kit.PAL_BAR)
        for k in range(len(titles)):
            x = k * 10
            if x + 8 > self.width:
                break
            text = str(titles[k])[:2]
            if k == focus:
                kit.Button(canvas, x, 0, 8, _BAR_H, text, filled=True)
            else:
                kit.Label(canvas, x, 2, text, tier="micro", dim=True, pad=kit.PAL_BAR)
        if type(battery) is int and 0 <= battery <= 100:
            text = str(battery) + "%"
            tx = self.width - 2 - 4 * len(text)
            kit.Label(canvas, tx, 2, text, tier="micro", dim=True, pad=kit.PAL_BAR)
        self.bargroup.append(
            displayio.TileGrid(
                canvas.bitmap,
                pixel_shader=self.palette,
                x=0,
                y=self.height - _BAR_H,
            )
        )
