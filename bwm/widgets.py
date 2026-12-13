"""Bitmap canvas and widget kit for BWM's shared palette.

In mono mode (renderer.set_mono(True)) the kit's bitmaps are 1-bit and
every color index is remapped through _MONO_ZERO: dark background-ish
slots collapse to palette value 0, everything else to 1. Apps keep
speaking the normal palette-index dialect; the remap happens here.
"""

PAL_DESKTOP = 0
PAL_BG = 1
PAL_FG = 2
PAL_ACCENT = 3
PAL_DIM = 4
PAL_BAR = 5

_mono = False
_MONO_ZERO = (PAL_DESKTOP, PAL_BG, PAL_BAR)

try:
    import bitmaptools
except ImportError:
    bitmaptools = None

_palette = None
_fonts = {}
_screen = None
_DEFAULT_TIER = 1


def _mod(name):
    mod = globals().get(name)
    if mod is None:
        mod = __import__(name)
        globals()[name] = mod
    return mod


def mono():
    """True when the kit renders 1-bit (mono mode)."""
    return _mono


def set_mono(on):
    """Switch the kit between 8-bit (False) and 1-bit mono (True).

    Must be called before any Canvas is created; existing bitmaps keep
    their depth. The shared palette must be rebuilt afterwards.
    """
    global _mono, _palette
    _mono = bool(on)
    _palette = None


def _remap(color):
    """Map a logical palette index onto the live bitmap's color values."""
    if _mono:
        return 0 if color in _MONO_ZERO else 1
    return color


def get_palette():
    global _palette
    if _palette is None:
        try:
            from . import renderer
        except ImportError:
            import renderer
        set_palette(renderer.get_palette())
    return _palette


def set_palette(pal):
    global _palette
    _palette = pal


def set_screen(width, height):
    global _screen
    _screen = (int(width), int(height))


class Canvas:
    """A clipped drawing target backed by one displayio Bitmap.

    8-bit (256 palette indexes) normally; 1-bit in mono mode, where every
    color is remapped on write. Apps should draw through these methods
    (plus px/sprite) rather than poking self.bitmap directly: raw index
    writes are only valid in 8-bit mode.
    """

    def __init__(self, width, height):
        import gc

        self.width = int(width)
        self.height = int(height)
        gc.collect()
        self.bitmap = _mod("displayio").Bitmap(
            self.width, self.height, 2 if _mono else 256
        )
        self.revision = 0
        self._clip = None
        self.fill()

    def set_clip(self, x, y, w, h):
        """Limit every later rect/text draw to this box until clear_clip()."""
        self._clip = (int(x), int(y), int(x) + int(w), int(y) + int(h))

    def clear_clip(self):
        self._clip = None

    def changed(self):
        self.revision += 1

    def fill(self, color=PAL_BG):
        self.bitmap.fill(_remap(color))
        self.changed()

    def rect(self, x, y, w, h, color):
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.width, int(x) + int(w))
        y1 = min(self.height, int(y) + int(h))
        if self._clip is not None:
            cx0, cy0, cx1, cy1 = self._clip
            x0 = max(x0, cx0)
            y0 = max(y0, cy0)
            x1 = min(x1, cx1)
            y1 = min(y1, cy1)
        if x0 >= x1 or y0 >= y1:
            return
        color = _remap(color)
        if bitmaptools is not None:
            try:
                bitmaptools.fill_region(self.bitmap, x0, y0, x1, y1, color)
                self.changed()
                return
            except (AttributeError, TypeError, ValueError):
                pass
        bmp = self.bitmap
        for py in range(y0, y1):
            for px in range(x0, x1):
                bmp[px, py] = color
        self.changed()

    def pixel(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.bitmap[x, y] = _remap(color)
            self.changed()


    def px(self, x, y, color):
        """Set one pixel from a logical palette index (mode-safe poke)."""
        self.pixel(x, y, color)

    def px_read(self, x, y):
        """The stored value at (x, y), or None when off-canvas.

        In mono the stored values are 0/1, not the logical indexes that
        were drawn -- enough for hit tests, not for color identity.
        """
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.bitmap[x, y]
        return None

    def sprite(self, x, y, sprite, colors, bg=None, scale=None):
        """Blit a packed sprite; 2 bits per pixel, MSB-first rows.

        sprite is (width, height, bytes). Each pixel is a 2-bit value v:
        v == 0 leaves the destination pixel unchanged (transparent),
        v >= 1 draws colors[v - 1]. colors is a tuple of logical palette
        indexes; bg, when given, is painted for v == 0 instead (opaque
        blit). All color values remap like every other canvas draw.

        scale, when given, is the destination edge for a square source:
        each destination pixel samples the source at
        (i * w // scale, j * h // scale) -- nearest-neighbor, so scale
        equal to the source edge is the identity, smaller shrinks and
        larger grows.
        """
        try:
            w, h, data = sprite
        except (TypeError, ValueError, KeyError):
            return
        w = int(w)
        h = int(h)
        if w <= 0 or h <= 0 or len(data) * 4 < w * h:
            return
        row_bytes = (w + 3) // 4
        if scale is not None:
            scale = int(scale)
            if scale <= 0 or scale > 64:
                return
            dw = dh = scale
        else:
            dw, dh = w, h
        bmp = self.bitmap
        clip = self._clip
        changed = False
        for row in range(dh):
            py = int(y) + row
            if not 0 <= py < self.height:
                continue
            src_row = row * h // dh
            base = src_row * row_bytes
            for col in range(dw):
                pxc = int(x) + col
                if not 0 <= pxc < self.width:
                    continue
                if clip is not None and not (
                    clip[0] <= pxc < clip[2] and clip[1] <= py < clip[3]
                ):
                    continue
                src_col = col * w // dw
                bit = base * 8 + src_col * 2
                v = (data[bit >> 3] >> (6 - (bit & 7))) & 3
                if v == 0:
                    if bg is None:
                        continue
                    color = _remap(bg)
                else:
                    try:
                        color = _remap(colors[v - 1])
                    except IndexError:
                        continue
                bmp[pxc, py] = color
                changed = True
        if changed:
            self.changed()


def _screen_max_tier():
    if _screen is None:
        return 2
    small = min(_screen)
    if small < 64:
        return 0
    if small < 240:
        return 1
    return 2


_TIER_NAMES = {"micro": 0, "small": 1, "large": 2, "3x5": 0, "5x7": 1, "8x13": 2}


def _norm_tier(tier):
    if tier is None:
        t = _screen_max_tier() if _screen is not None else _DEFAULT_TIER
    elif isinstance(tier, str):
        t = _TIER_NAMES.get(tier, _DEFAULT_TIER)
    else:
        try:
            t = int(tier)
        except (TypeError, ValueError):
            t = _DEFAULT_TIER
    return max(0, min(2, min(t, _screen_max_tier())))


def tier_font(tier=None):
    """Font tier: micro=3x5, small=5x7, large=8x13 when available."""
    t = _norm_tier(tier)
    font = _fonts.get(t)
    if font is None:
        font = _load_font(t)
        _fonts[t] = font
    return font


def _load_font(tier):
    if tier <= 0:
        return MicroFont()
    try:
        return _mod("terminalio").FONT
    except (ImportError, AttributeError):
        return MicroFont()


def _font_height(font):
    try:
        return font.get_bounding_box()[1]
    except (AttributeError, TypeError, IndexError):
        return 5


def _tier_font(tier, max_h=None):
    t = _norm_tier(tier)
    while t > 0 and max_h is not None and _font_height(tier_font(t)) > max_h:
        t -= 1
    return t, tier_font(t)


class _Glyph:
    def __init__(self, bitmap, tile_index, width, height, dx, dy, shift_x, shift_y):
        self.bitmap = bitmap
        self.tile_index = tile_index
        self.width = width
        self.height = height
        self.dx = dx
        self.dy = dy
        self.shift_x = shift_x
        self.shift_y = shift_y


def _glyph_class():
    try:
        return _mod("fontio").Glyph
    except (ImportError, AttributeError):
        return _Glyph


_GLYPHS = {
    " ": "000/000/000/000/000",
    "0": "111/101/101/101/111",
    "1": "001/011/001/001/111",
    "2": "111/001/111/100/111",
    "3": "111/001/111/001/111",
    "4": "101/101/111/001/001",
    "5": "111/100/111/001/111",
    "6": "111/100/111/101/111",
    "7": "111/001/001/001/001",
    "8": "111/101/111/101/111",
    "9": "111/101/111/001/111",
    "A": "111/101/111/101/101",
    "B": "110/101/110/101/110",
    "C": "111/100/100/100/111",
    "D": "110/101/101/101/110",
    "E": "111/100/111/100/111",
    "F": "111/100/111/100/100",
    "G": "111/100/100/101/111",
    "H": "101/101/111/101/101",
    "I": "111/010/010/010/111",
    "J": "001/001/001/101/111",
    "K": "100/101/110/110/101",
    "L": "100/100/100/100/111",
    "M": "111/111/101/101/101",
    "N": "101/111/111/101/101",
    "O": "111/101/101/101/111",
    "P": "111/101/111/100/100",
    "Q": "111/101/101/111/001",
    "R": "111/101/111/110/101",
    "S": "111/100/111/001/111",
    "T": "111/010/010/010/010",
    "U": "101/101/101/101/111",
    "V": "101/101/101/101/010",
    "W": "101/101/101/111/111",
    "X": "101/101/010/101/101",
    "Y": "101/101/010/010/010",
    "Z": "111/001/010/100/111",
    "a": "000/111/001/101/111",
    "b": "100/111/101/101/111",
    "c": "000/111/100/100/111",
    "d": "001/111/101/101/111",
    "e": "000/111/111/100/111",
    "f": "011/111/010/010/010",
    "g": "000/111/101/111/110",
    "h": "100/111/101/101/101",
    "i": "010/000/010/010/010",
    "j": "001/000/001/001/011",
    "k": "100/101/110/110/101",
    "l": "010/010/010/010/010",
    "m": "000/111/111/101/101",
    "n": "000/111/101/101/101",
    "o": "000/111/101/101/111",
    "p": "000/111/101/111/100",
    "q": "000/111/101/111/001",
    "r": "000/111/110/100/100",
    "s": "000/111/100/001/111",
    "t": "010/111/010/010/010",
    "u": "000/101/101/101/111",
    "v": "000/101/101/101/010",
    "w": "000/101/101/111/111",
    "x": "000/101/010/010/101",
    "y": "000/101/101/111/010",
    "z": "000/111/010/100/111",
    ".": "000/000/000/000/010",
    ",": "000/000/000/010/110",
    ":": "000/000/010/000/010",
    "-": "000/000/111/000/000",
    "/": "001/001/010/100/100",
    ">": "100/010/001/010/100",
    "%": "010/001/010/100/010",
}


class MicroFont:
    def __init__(self):
        self._bitmap = None
        self._glyphs = {}
        self._ready = False

    def get_bounding_box(self):
        return (3, 5)

    @property
    def bitmap(self):
        self._materialize()
        return self._bitmap

    def get_glyph(self, codepoint):
        if not self._ready:
            self._materialize()
        return self._glyphs.get(codepoint)

    def _materialize(self):
        if self._ready:
            return
        chars = list(_GLYPHS)
        bmp = None
        try:
            bmp = _mod("displayio").Bitmap(3 * len(chars), 5, 2)
            for i in range(len(chars)):
                rows = _GLYPHS[chars[i]].split("/")
                for row in range(5):
                    for col in range(3):
                        if rows[row][col] == "1":
                            bmp[i * 3 + col, row] = 1
        except (ImportError, AttributeError, TypeError, ValueError):
            bmp = None
        glyph_cls = _glyph_class()
        for i in range(len(chars)):
            self._glyphs[ord(chars[i])] = glyph_cls(bmp, i, 3, 5, 0, 0, 4, 0)
        self._bitmap = bmp
        self._ready = True


def _text_width(font, text):
    width = 0
    space = font.get_glyph(32)
    for ch in str(text):
        glyph = font.get_glyph(ord(ch)) or space
        if glyph is not None:
            width += glyph.shift_x
    return width


def _text_layout(font, text, max_w):
    if text is None:
        return [], 0, 0
    text = str(text)
    if not text or (max_w is not None and max_w < 1):
        return [], 0, 0
    glyphs = []
    width = 0
    space = font.get_glyph(32)
    for ch in text:
        glyph = font.get_glyph(ord(ch)) or space
        if glyph is None or min(glyph.width, glyph.height, glyph.shift_x) <= 0:
            continue
        if max_w is not None and glyphs and width + glyph.shift_x > max_w:
            break
        glyphs.append((glyph, width))
        width += glyph.shift_x
    if not glyphs:
        return [], 0, 0
    if max_w is not None:
        width = min(width, max_w)
    return glyphs, width, _font_height(font)


def _copy_text(canvas, glyphs, height, width, ink, x, y):
    """Copy set glyph pixels into the canvas, clipped to its bitmap."""
    bmp = canvas.bitmap
    clip = getattr(canvas, "_clip", None)
    for glyph, gx in glyphs:
        src = glyph.bitmap
        if src is None:
            continue
        cols = max(1, src.width // glyph.width)
        sx = (glyph.tile_index % cols) * glyph.width
        sy = (glyph.tile_index // cols) * glyph.height
        gy = y + height - glyph.height - (glyph.dy or 0)
        for row in range(glyph.height):
            py = gy + row
            if py < 0 or py >= canvas.height or sy + row >= src.height:
                continue
            for col in range(glyph.width):
                px = x + gx + (glyph.dx or 0) + col
                if (
                    0 <= px < x + width
                    and 0 <= px < canvas.width
                    and sx + col < src.width
                    and (
                        clip is None
                        or (clip[0] <= px < clip[2] and clip[1] <= py < clip[3])
                    )
                ):
                    if src[sx + col, sy + row]:
                        bmp[px, py] = _remap(ink)
    canvas.changed()


def _draw_text(canvas, x, y, font, text, ink, pad, max_w=None):
    if canvas is None:
        return (0, 0)
    glyphs, width, height = _text_layout(font, text, max_w)
    if not glyphs:
        return (0, 0)
    if pad is not None:
        canvas.rect(x, y, width, height, pad)
    _copy_text(canvas, glyphs, height, width, ink, int(x), int(y))
    return (width, height)


def _frame(canvas, x, y, w, h, color, t=1):
    canvas.rect(x, y, w, t, color)
    canvas.rect(x, y + h - t, w, t, color)
    canvas.rect(x, y + t, t, h - 2 * t, color)
    canvas.rect(x + w - t, y + t, t, h - 2 * t, color)


class _Widget:
    def __init__(self, canvas, x, y):
        if canvas is None:
            raise ImportError("widgets need a bitmap canvas")
        self._canvas = canvas
        self.x = int(x)
        self.y = int(y)

    def release(self):
        self._canvas = None


class Label(_Widget):
    def __init__(self, canvas, x, y, text, tier=None, dim=False, pad=PAL_BG):
        _Widget.__init__(self, canvas, x, y)
        self.text = text
        self.dim = bool(dim)
        self.tier, self._font = _tier_font(tier)
        self._ink = PAL_DIM if self.dim else PAL_FG
        self._pad = pad
        self._box = (0, 0)
        self._box = _draw_text(canvas, self.x, self.y, self._font, text, self._ink, pad)

    def set_text(self, text):
        if text == self.text or self._canvas is None:
            return
        self._canvas.rect(self.x, self.y, self._box[0], self._box[1], self._pad)
        self.text = text
        self._box = _draw_text(
            self._canvas, self.x, self.y, self._font, text, self._ink, self._pad
        )


class ListView(_Widget):
    def __init__(
        self, canvas, x, y, w, h, items, tier=None, stripe=False, accent=False
    ):
        _Widget.__init__(self, canvas, x, y)
        self.w = int(w)
        self.h = int(h)
        self.items = list(items) if items else []
        self.stripe = bool(stripe)
        self.accent = bool(accent)
        self._sel = 0
        self._top = 0
        self.tier, font = _tier_font(tier, self.h - 2)
        self.row_h = _font_height(font) + 2
        self._visible = max(1, self.h // self.row_h)
        if self.items:
            self._sel = min(self._sel, len(self.items) - 1)
        self._draw()

    @property
    def selected(self):
        return self._sel if self.items else -1

    @property
    def top(self):
        return self._top

    @property
    def visible(self):
        return self._visible

    @selected.setter
    def selected(self, index):
        if not self.items:
            self._sel = 0
            return
        selected = max(0, min(len(self.items) - 1, int(index)))
        if selected == self._sel:
            return
        old = self._sel
        self._sel = selected
        if self._scroll_to_show():
            self._draw()
        else:
            self._draw_row(old)
            self._draw_row(selected)

    def row_at(self, y):
        """The item index under canvas row y, or None when outside.

        The view may be scrolled: the returned index is absolute. Apps
        hit-testing taps use this instead of recomputing row heights.
        """
        if y < self.y or y >= self.y + self.h:
            return None
        row = self._top + (int(y) - self.y) // self.row_h
        if self._top <= row < min(self._top + self._visible, len(self.items)):
            return row
        return None

    def _scroll_to_show(self):
        top = self._top
        if self._sel < self._top:
            self._top = self._sel
        if self._sel >= self._top + self._visible:
            self._top = self._sel - self._visible + 1
        self._top = max(0, self._top)
        return self._top != top

    def _row_base(self, row, selected):
        if selected and self.accent:
            return PAL_ACCENT
        if self.stripe and row & 1:
            return PAL_DESKTOP
        return PAL_BG

    def _draw_row(self, row):
        canvas = self._canvas
        if canvas is None or not 0 <= row < len(self.items):
            return
        if row < self._top or row >= self._top + self._visible:
            return
        canvas.set_clip(self.x, self.y, self.w, self.h)
        try:
            selected = row == self._sel
            base = self._row_base(row, selected)
            ry = self.y + (row - self._top) * self.row_h
            lit = selected and self.accent
            if selected and not self.accent and mono():
                lit = True
                base = PAL_FG
            canvas.rect(self.x, ry, self.w, self.row_h, base)
            font = tier_font(self.tier)
            text, meta = self._parts(self.items[row])
            pad = PAL_DIM if (selected and not self.accent) else base
            ink = PAL_BG if lit else PAL_FG
            meta_ink = PAL_BG if lit else PAL_DIM
            tx = 3 if self.accent else (5 if selected else 0)
            avail = self.w - tx
            meta_w = 0
            if meta:
                meta_w = _text_width(font, meta)
                if meta_w + 2 < avail:
                    avail -= meta_w + 2
            _draw_text(canvas, self.x + tx, ry + 1, font, text, ink, pad, avail)
            if meta:
                _draw_text(
                    canvas,
                    self.x + self.w - meta_w,
                    ry + 1,
                    font,
                    meta,
                    meta_ink,
                    pad,
                    meta_w,
                )
            if selected and not self.accent:
                self._caret(self.x + 1, ry + (self.row_h - 6) // 2)
        finally:
            canvas.clear_clip()

    def _parts(self, item):
        if isinstance(item, str):
            return item, None
        try:
            text = str(item[0])
        except (TypeError, IndexError, KeyError):
            return str(item), None
        try:
            meta = str(item[1]) if len(item) > 1 and item[1] is not None else None
        except TypeError:
            meta = None
        return text, meta

    def _caret(self, x, y):
        canvas = self._canvas
        for px, py in ((0, 1), (1, 2), (2, 3), (1, 4), (0, 5)):
            if 0 <= x + px < canvas.width and 0 <= y + py < canvas.height:
                canvas.bitmap[x + px, y + py] = _remap(PAL_BG)
        canvas.changed()

    def _draw(self):
        canvas = self._canvas
        if canvas is None:
            return
        canvas.rect(self.x, self.y, self.w, self.h, PAL_BG)
        last = min(self._top + self._visible, len(self.items))
        for row in range(self._top, last):
            self._draw_row(row)


class Button(_Widget):
    def __init__(self, canvas, x, y, w, h, label, filled=False):
        _Widget.__init__(self, canvas, x, y)
        self.label = label
        self.filled = bool(filled)
        self.tier, font = _tier_font(None, h)
        text = str(label) if label is not None else ""
        if self.filled:
            canvas.rect(self.x, self.y, w, h, PAL_ACCENT)
        else:
            _frame(canvas, self.x, self.y, w, h, PAL_FG)
        tx = self.x + max(0, (w - _text_width(font, text)) // 2)
        ty = self.y + max(0, (h - _font_height(font)) // 2)
        _draw_text(
            canvas,
            tx,
            ty,
            font,
            text,
            PAL_BG if self.filled else PAL_FG,
            PAL_ACCENT if self.filled else PAL_BG,
            w,
        )


class SoftkeyRow(_Widget):
    def __init__(self, canvas, x, y, w, keys, focus=-1):
        _Widget.__init__(self, canvas, x, y)
        self.keys = list(keys) if keys else []
        self.tier, font = _tier_font(None)
        self.h = _font_height(font) + 4
        widths = [max(1, int(key[1])) for key in self.keys]
        sum_w = sum(widths)
        gaps = 2 * max(0, len(widths) - 1)
        if sum_w + gaps > w and sum_w > 0:
            budget = max(len(widths), w - gaps)
            widths = [max(1, width * budget // sum_w) for width in widths]
        cx = self.x
        ty = self.y + (self.h - _font_height(font)) // 2
        for i, key in enumerate(self.keys):
            kw = widths[i]
            if cx >= self.x + w:
                break
            text = str(key[0])
            if i == focus:
                canvas.rect(cx, self.y, kw, self.h, PAL_ACCENT)
            _draw_text(
                canvas,
                cx + max(0, (kw - _text_width(font, text)) // 2),
                ty,
                font,
                text,
                PAL_BG if i == focus else PAL_FG,
                PAL_ACCENT if i == focus else PAL_BG,
                kw,
            )
            cx += kw + 2


class Header(_Widget):
    """Titled bar with an accent underline and a right-aligned note."""

    def __init__(self, canvas, x, y, w, title, note=None, tier=None):
        _Widget.__init__(self, canvas, x, y)
        self.tier, font = _tier_font(tier)
        fh = _font_height(font)
        self.h = fh + 6
        canvas.rect(self.x, self.y, w, self.h - 2, PAL_BAR)
        canvas.rect(self.x, self.y + self.h - 2, w, 2, PAL_ACCENT)
        _draw_text(canvas, self.x + 3, self.y + 3, font, title, PAL_FG, PAL_BAR)
        if note:
            nx = self.x + w - 3 - _text_width(font, note)
            _draw_text(canvas, nx, self.y + 3, font, note, PAL_DIM, PAL_BAR)


class Scrollbar(_Widget):
    """Track + accent thumb; update() only redraws when the view moved."""

    def __init__(self, canvas, x, y, w, h):
        _Widget.__init__(self, canvas, x, y)
        self.w = int(w)
        self.h = int(h)
        self._state = None
        self.update(0, 1, 0)

    def update(self, total, visible, top):
        state = (int(total), int(visible), int(top))
        canvas = self._canvas
        if canvas is None or state == self._state:
            return
        self._state = state
        canvas.rect(self.x, self.y, self.w, self.h, PAL_BAR)
        if mono():
            _frame(canvas, self.x, self.y, self.w, self.h, PAL_FG)
        total, visible, top = state
        if total > 0 and visible > 0 and visible < total:
            thumb = max(2, self.h * visible // total)
            off = (self.h - thumb) * top // max(1, total - visible)
            canvas.rect(self.x, self.y + off, self.w, thumb, PAL_ACCENT)
