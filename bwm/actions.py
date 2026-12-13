"""Input schemes: raw input events become the logical actions an app requested.

Logical actions: UP DOWN LEFT RIGHT OK ALT BACK (app-level), plus the WM
chords MODE (Ctrl+P) and QUIT (Ctrl+Q) which the Pump extracts before any scheme
mapping. Physical sources are keyboard bytes, console.read_mouse() deltas
and touch gestures; every scheme maps each present source onto the logical
actions it makes sense for, so a selector app on a full board accepts the
trackball click, Enter and a tap all as OK.
"""

UP = "up"
DOWN = "down"
LEFT = "left"
RIGHT = "right"
OK = "ok"
ALT = "alt"
BACK = "back"
PGUP = "pgup"
PGDN = "pgdn"
MODE = "mode"
QUIT = "quit"


SCHEMES = {
    "none": (),
    "selector": (OK, ALT, BACK),
    "directional": (UP, DOWN, LEFT, RIGHT, BACK, PGUP, PGDN),
    "directional+ok": (UP, DOWN, LEFT, RIGHT, OK, BACK, PGUP, PGDN),
    "directional+precise": (UP, DOWN, LEFT, RIGHT, OK, BACK, PGUP, PGDN, "touch"),
    "directional+touch": (UP, DOWN, LEFT, RIGHT, OK, BACK, PGUP, PGDN, "touch"),
    "mouse": ("mouse",),
    "touch": ("touch",),
    "keyboard": ("key",),
    "full": ("key", "mouse", "touch"),
}

DEFAULT_SCHEME = "directional+ok"

_DIR_KEYS = {
    "up": UP, "down": DOWN, "left": LEFT, "right": RIGHT,
    "w": UP, "a": LEFT, "s": DOWN, "d": RIGHT,
    "k": UP, "j": DOWN, "h": LEFT, "l": RIGHT,
}

_PAGE_KEYS = {"q": PGUP, "e": PGDN}

_DIR_TOUCH = {
    "swipe_left": LEFT, "swipe_right": RIGHT,
    "swipe_up": UP, "swipe_down": DOWN,
}

_OK_KEYS = ("return", "enter", "space")
_ALT_KEYS = ("space", "backspace", "delete")


class SchemeError(ValueError):
    pass


def check(scheme):
    """Validate a scheme name; returns the canonical name."""
    s = str(scheme).strip().lower().replace(" ", "")
    if s not in SCHEMES:
        raise SchemeError("unknown input scheme: " + s)
    return s


class Broker:
    """Maps raw events to logical actions for one window's scheme.

    The broker holds no per-source state except the mouse carry, so scheme
    changes are free; the window drains the produced actions via poll().
    """

    STEP = 3.0
    CAP = 6
    CLICK_CAP = 3

    def __init__(self, scheme=DEFAULT_SCHEME):
        self.scheme = check(scheme)
        self.mx = 0.0
        self.my = 0.0

    def key(self, name):
        """Map one key name; raw key strings pass for keyboard/full."""
        if self.scheme in ("keyboard", "full"):
            return [str(name)]
        s = SCHEMES.get(self.scheme, ())
        n = str(name).lower()
        if "directional" in self.scheme:
            d = _DIR_KEYS.get(n)
            if d is not None and d in s:
                return [d]
            p = _PAGE_KEYS.get(n)
            if p is not None and p in s:
                return [p]
        if ALT in s and n in _ALT_KEYS:
            return [ALT]
        if OK in s and n in _OK_KEYS:
            return [OK]
        if BACK in s and n in ("escape", "backspace"):
            return [BACK]
        return []

    def mouse(self, dx, dy, clicks):
        """Map one read_mouse() sample; raw tuples pass for mouse/full."""
        if self.scheme in ("mouse", "full"):
            return [("mouse", int(dx), int(dy), int(clicks))]
        out = []
        s = SCHEMES.get(self.scheme, ())
        if "directional" in self.scheme:
            out.extend(self._steps(dx, dy, s))
        if OK in s and clicks > 0:
            n = clicks if clicks < self.CLICK_CAP else self.CLICK_CAP
            out.extend([OK] * n)
        return out

    def _steps(self, dx, dy, s):
        out = []
        mx = self.mx + dx
        my = self.my + dy
        n = 0
        while mx >= self.STEP and n < self.CAP:
            if RIGHT in s:
                out.append(RIGHT)
            mx -= self.STEP
            n += 1
        n = 0
        while mx <= -self.STEP and n < self.CAP:
            if LEFT in s:
                out.append(LEFT)
            mx += self.STEP
            n += 1
        n = 0
        while my >= self.STEP and n < self.CAP:
            if DOWN in s:
                out.append(DOWN)
            my -= self.STEP
            n += 1
        n = 0
        while my <= -self.STEP and n < self.CAP:
            if UP in s:
                out.append(UP)
            my += self.STEP
            n += 1
        self.mx, self.my = mx, my
        return out

    def touch(self, gesture, x=None, y=None):
        """Map one gesture; raw names pass for touch/full.

        `x`/`y` carry the tap position when the source provides one
        (tdeckVT/gtouch screen coordinates); only precise schemes use
        them, so plain directional apps keep their coordinate-free tap.
        """
        if self.scheme in ("touch", "full"):
            return [str(gesture)]
        s = SCHEMES.get(self.scheme, ())
        if self.scheme == "directional+touch":
            n = str(gesture).strip().lower().replace("-", "_").replace(" ", "_")
            if n in ("two_finger_tap", "two_finger", "2finger"):
                return [BACK] if BACK in s else []
            if n == "tap":
                return [("tap", x, y)] if x is not None else []
            if "directional" in self.scheme:
                d = _DIR_TOUCH.get(n)
                if d is not None and d in s:
                    return [d]
            return []
        n = str(gesture).strip().lower().replace("-", "_").replace(" ", "_")
        if "precise" in self.scheme:
            if n == "tap" and OK in s:
                return [OK] + ([("tap", x, y)] if x is not None else [])
            if n in ("two_finger_tap", "two_finger", "2finger") and BACK in s:
                return [BACK]
            return []
        if n in ("two_finger_tap", "two_finger", "2finger") and BACK in s:
            return [BACK]
        if n == "tap":
            if OK in s:
                return [OK]
            return []
        if "directional" in self.scheme:
            d = _DIR_TOUCH.get(n)
            if d is not None and d in s:
                return [d]
        return []
