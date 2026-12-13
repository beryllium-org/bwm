"""BWM lock screen, backlight fade and raw keyboard chord decoding."""

import time


class Keys:
    """Incrementally decode console bytes into BWM's raw input events."""

    KEYS = {65: "up", 66: "down", 67: "right", 68: "left"}
    PARTIAL_WAIT = 0.15

    def __init__(self):
        self._pending = b""
        self._pending_t = 0.0

    def feed(self, data=b"", now=None, out=None):
        if now is None:
            now = time.monotonic()
        if out is None:
            out = []
        pending = self._pending
        if not pending and not data:
            return out
        if pending and now - self._pending_t > self.PARTIAL_WAIT:
            if pending == b"\x1b":
                out.append(("key", "escape"))
            elif pending == b"$":
                out.append(("key", "$"))
            pending = b""
            self._pending = b""
        buf = pending + bytes(data)
        i = 0
        while i < len(buf):
            byte = buf[i]
            if byte == 27:
                j = i + 1
                if j < len(buf) and buf[j] == 108:
                    out.append(("lock",))
                    i += 2
                    continue
                if j < len(buf) and buf[j] == 91:
                    j += 1
                    while j < len(buf) and 48 <= buf[j] <= 63:
                        j += 1
                elif j < len(buf) and buf[j] == 79:
                    j += 1
                elif j >= len(buf):
                    break
                else:
                    out.append(("key", "escape"))
                    i += 1
                    continue
                if j >= len(buf):
                    break
                i = j + 1
                key = self.KEYS.get(buf[j])
                if key:
                    out.append(("key", key))
                continue
            if byte == 36:
                if i + 1 >= len(buf):
                    break
                if buf[i + 1] == 32:
                    out.append(("lock",))
                    i += 2
                    continue
                out.append(("key", "$"))
                i += 1
                continue
            if byte == 16:
                out.append(("mode",))
            elif byte == 17:
                out.append(("quit",))
            elif byte == 3:
                out.append(("key", "ctrl_c"))
            elif byte == 10:
                out.append(("key", "return"))
            elif byte in (8, 127):
                out.append(("key", "backspace"))
            elif 32 <= byte < 127:
                out.append(("key", chr(byte)))
            i += 1
        self._pending = bytes(buf[i:])
        if self._pending:
            self._pending_t = now
        return out


class Lock:
    """Overview-only lock overlay with tdeckVT's 0.025 brightness steps."""

    LIT_POLLS = 15
    MARGIN = 6

    def __init__(self, rend):
        self.rend = rend
        self.active = False
        self._group = None
        self._visible = False
        self._lit = 0
        self._target = 0.99

    def accepts(self, event):
        return not self.active or event[0] == "lock"

    def enter(self):
        if self.active:
            return False
        self.active = True
        self._lit = 0
        display = self._display()
        if display is not None:
            try:
                self._target = min(max(float(display.brightness), 0.0), 0.99)
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                self._target = 0.99
        self.show()
        return True

    def exit(self):
        if not self.active:
            return False
        self._fade(self._target)
        self.active = False
        self.hide()
        return True

    def restore(self):
        if self.active:
            self.exit()

    def tick(self):
        if not self.active or self._lit >= self.LIT_POLLS:
            return
        self._lit += 1
        if self._lit == self.LIT_POLLS:
            self._fade(0.0)

    def wake(self):
        """Momentary brightness pulse on key activity; tick() re-fades later."""
        if not self.active:
            return False
        self._fade(self._target)
        self._lit = 0
        return True

    def show(self):
        if self._visible:
            return
        if self._group is None:
            try:
                from . import renderer, widgets

                font = widgets.tier_font()
                fh = widgets._font_height(font)
                title = "Locked"
                hint = "Ctrl+Space to unlock"
                w = max(
                    widgets._text_width(font, title),
                    widgets._text_width(font, hint),
                )
                canvas = widgets.Canvas(w, fh * 2 + 2)
                canvas.fill(renderer.DESKTOP)
                widgets.Label(canvas, 0, 0, title, dim=True, pad=renderer.DESKTOP)
                widgets.Label(
                    canvas,
                    0,
                    fh + 2,
                    hint,
                    dim=True,
                    pad=renderer.DESKTOP,
                )
                self._group = renderer.displayio.Group()
                self._group.append(
                    renderer.displayio.TileGrid(
                        canvas.bitmap,
                        pixel_shader=renderer.get_palette(),
                        x=self.MARGIN,
                        y=self.MARGIN,
                    )
                )
            except Exception:
                return
        try:
            self.rend.root.append(self._group)
            self._visible = True
        except Exception:
            pass

    def hide(self):
        if not self._visible:
            return
        try:
            root = self.rend.root
            root.pop(root.index(self._group))
        except Exception:
            pass
        self._visible = False

    def _display(self):
        try:
            return getattr(self.rend.console, "display", None)
        except Exception:
            return None

    def _fade(self, target):
        display = self._display()
        if display is None:
            return
        try:
            for _ in range(41):
                current = float(display.brightness)
                if current == target:
                    break
                time.sleep(0.01)
                if current < target:
                    value = min(current + 0.025, target)
                else:
                    value = max(current - 0.025, target)
                display.brightness = min(value, 0.99)
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            pass
