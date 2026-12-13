"""Single-surface window model and app-facing API for BWM.

Each Window owns one monitor-sized bitmap. The Window is also the app API:
declare an input scheme, draw labels/menus, drain input, launch and close.
"""

OVERVIEW = "overview"
FULLSCREEN = "fullscreen"


class Menu:
    """Selectable list control; handles up/down itself, reports picks.

    on_ok(item) / on_alt(item) / on_back() are plain callbacks receiving
    the picked item string; assign them after creation. handle() consumes
    up/down/ok/alt/back and returns False for anything else.

    With `softkeys` (a count) plus on_softkey(which), left/right walk a
    softkey row (menu.soft is the focused index, -1 when none) and ok
    fires the focused key instead of the list; without them left/right
    page the list.
    """

    def __init__(
        self,
        items=None,
        on_ok=None,
        on_alt=None,
        on_back=None,
        softkeys=None,
        on_softkey=None,
    ):
        self.items = list(items) if items else []
        self.selected = 0
        self.on_ok = on_ok
        self.on_alt = on_alt
        self.on_back = on_back
        self.softkeys = softkeys
        self.on_softkey = on_softkey
        self.soft = 0 if softkeys else -1  # start on the first key
        self._widget = None

    def up(self):
        if self.selected > 0:
            self.selected -= 1
        self._sync()

    def down(self):
        if self.selected < len(self.items) - 1:
            self.selected += 1
        self._sync()

    def jump(self, index):
        """Move to a raw index (paging / home / end); clamped, returns it."""
        if self.items:
            self.selected = max(0, min(len(self.items) - 1, int(index)))
        self._sync()
        return self.selected

    def set(self, items):
        self.items = list(items)
        if self.selected >= len(items):
            self.selected = len(items) - 1
        if self.selected < 0:
            self.selected = 0
        self._sync()

    def handle(self, action):
        """Consume one logical action; True when handled."""
        if action == "up":
            self.up()
        elif action == "down":
            self.down()
        elif action == "pgup":
            self.jump(self.selected - self._page_size())
        elif action == "pgdn":
            self.jump(self.selected + self._page_size())
        elif action in ("left", "right"):
            if self.softkeys:
                n = self.softkeys
                if action == "right":
                    self.soft = 0 if self.soft < 0 else (self.soft + 1) % n
                else:
                    self.soft = n - 1 if self.soft < 0 else (self.soft - 1) % n
            elif action == "left":
                self.jump(self.selected - self._page_size())
            else:
                self.jump(self.selected + self._page_size())
        elif action == "ok":
            if self.softkeys and 0 <= self.soft < self.softkeys:
                if self.on_softkey is not None:
                    self.on_softkey(self.soft)
            elif self.on_ok is not None and 0 <= self.selected < len(self.items):
                self.on_ok(self.items[self.selected])
        elif action == "alt":
            if self.on_alt is not None and 0 <= self.selected < len(self.items):
                self.on_alt(self.items[self.selected])
        elif action == "back":
            if self.on_back is not None:
                self.on_back()
        else:
            return False
        return True

    def _page_size(self):
        """Rows per page: the attached widget's visible count, else all."""
        try:
            v = int(self._widget.visible)
            if v > 0:
                return v
        except Exception:
            pass
        return max(1, len(self.items))

    def _sync(self):
        if self._widget is not None:
            try:
                self._widget.selected = self.selected
            except Exception:
                self._widget = None  # dead widget: stop syncing into it


class Window:
    """One app's title, input scheme, full-screen surface and event queue."""

    def __init__(self, title="", app=None):
        self.title = title
        self.app = app
        self.scheme = "directional+ok"
        self._bitmap = None
        self.content = None
        self.w = 0
        self.h = 0
        self._events = []
        self.requests = []
        self.quit = False
        self.controls = []
        self.widgets = []
        self.broker = None
        self.primary = False
        self._preview = None
        self._preview_revision = -1

    @property
    def bitmap(self):
        """App drawing access materializes the lazy Canvas backing store."""
        if self._bitmap is None and self.content is not None:
            self._bitmap = self.content.bitmap
        return self._bitmap

    @bitmap.setter
    def bitmap(self, value):
        self._bitmap = value


    def events(self):
        """Drain queued logical actions (FIFO); a quitting app gets none."""
        if self.quit:
            del self._events[:]
            return self._events
        if not self._events:
            return self._events  # idle 30 ms polls reuse the queue itself
        out = self._events
        self._events = []
        return out

    def dispatch(self, on_event=None):
        """Drain input through every control; leftovers go to on_event(action).

        This is the one call apps need in tick(): menus scroll and fire
        their callbacks, anything no control wanted reaches on_event.
        """
        if self.quit:
            self._events = []
            return
        for action in self.events():
            for control in self.controls:
                if control.handle(action):
                    break
            else:
                if on_event is not None:
                    on_event(action)

    def close(self):
        """Ask the WM to close this window and discard all pending input."""
        self.quit = True
        self._events = []

    def changed(self):
        """Invalidate the overview preview after direct bitmap drawing."""
        if self.content is not None:
            self.content.changed()

    def release(self):
        """Drop buffers and app-facing references without drawing or reallocating."""
        for widget in self.widgets:
            widget.release()
        self.controls = []
        self.widgets = []
        self.requests = []
        self._events = []
        self.broker = None
        content = self.content
        self.content = None
        self._bitmap = None
        self._preview = None
        self._preview_revision = -1
        if content is not None:
            release = getattr(content, "release", None)
            if release is not None:
                release()


    def wallpaper(self):
        """The shared desktop wallpaper Canvas; draw here to set wallpaper."""
        try:
            from bwm import renderer
        except ImportError:
            return None
        return renderer.wallpaper()

    def wallpaper_changed(self):
        """Invalidate the wallpaper after direct drawing into its bitmap."""
        try:
            from bwm import renderer
        except ImportError:
            return
        renderer.wallpaper_changed()


    def label(self, text, x=0, y=0, dim=False, tier=None):
        """Drop a static text label into the window; returns it."""
        widget = self._widget("Label", self.content, x, y, text, tier=tier, dim=dim)
        if widget is not None:
            self._keep(widget)
        return widget

    def menu(
        self, items, x=0, y=0, w=None, h=None, on_ok=None, on_alt=None, on_back=None
    ):
        """Drop a selectable list into the window; input handled for you."""
        menu = Menu(items, on_ok=on_ok, on_alt=on_alt, on_back=on_back)
        widget = self._widget(
            "ListView",
            self.content,
            x,
            y,
            w if w is not None else self.w,
            h if h is not None else max(1, self.h - y),
            items,
        )
        if widget is not None:
            widget.selected = menu.selected
            menu._widget = widget
            self._keep(widget)
        self.controls.append(menu)
        return menu

    def clear(self):
        """Remove every control and label from the window."""
        for widget in self.widgets:
            widget.release()
        self.controls = []
        self.widgets = []
        if self.content is not None:
            self.content.fill()

    def _keep(self, widget):
        self.widgets.append(widget)

    def _widget(self, name, *args, **kwargs):
        """Build a kit widget inside this window; None off-device."""
        try:
            from bwm import widgets
        except ImportError:
            return None
        cls = getattr(widgets, name, None)
        if cls is None:
            return None
        try:
            return cls(*args, **kwargs)
        except ImportError:
            return None

    def launch(self, name):
        """Ask the WM to spawn an app by executable name."""
        if name:
            self.requests.append(str(name))


def app_globals(name, base):
    """The exec namespace one app runs in: fpexec's globals, fresh-named.

    BWM itself is started by fpexec's bare exec(), so this module's own
    globals ARE the globals fpexec would hand a script (be, vr, pv, time,
    get_pid, the process APIs...). Seeding each app's namespace from a copy
    of them gives app code the same base it would have under `fpexec`,
    while the dict stays the app's own so it cannot leak names back.
    """
    ns = dict(base)
    ns["__name__"] = name
    return ns


def overview_accepts(event):
    """True when a raw event should exit overview into the focused window.

    The WM consumes input before apps in overview: Enter and Space (the
    ok/alt picks of every selector mapping), a mouse/trackball click and a
    touch tap all accept the focused window; everything else stays a
    direction move or is dropped.
    """
    kind = event[0]
    if kind == "key":
        return event[1] in ("return", "space")
    if kind == "mouse":
        return len(event) > 3 and event[3] > 0
    if kind == "touch":
        return event[1] == "tap"
    return False


def guarded(call):
    """Run one app-owned call; returns the exception it raised, else None.

    The WM wraps every app entry point with this so a bad app dies alone.
    """
    try:
        call()
    except Exception as err:
        return err
    return None


class Desk:
    """Ordered windows with one focus and an overview/fullscreen state."""

    def __init__(self, windows=None, focus=0):
        self.windows = list(windows) if windows else []
        self.focus = 0 if self.windows else -1
        self.mode = OVERVIEW

    def focused(self):
        if 0 <= self.focus < len(self.windows):
            return self.windows[self.focus]
        return None

    def spawn(self, window):
        self.windows.append(window)
        self.focus = len(self.windows) - 1
        return self.focus

    def close(self, window=None):
        """Remove a window (default: focused); returns it, or None if absent."""
        w = window if window is not None else self.focused()
        if w is None or w not in self.windows:
            return None
        self.windows.remove(w)
        if not self.windows:
            self.focus = -1
        elif self.focus >= len(self.windows):
            self.focus = len(self.windows) - 1
        return w

    def move(self, delta):
        """Move focus through the ordered app list; clamped, no wrap."""
        if self.windows:
            self.focus = max(0, min(len(self.windows) - 1, self.focus + delta))
        return self.focus

    def enter(self):
        self.mode = FULLSCREEN

    def leave(self):
        self.mode = OVERVIEW

    def toggle(self):
        if self.mode == OVERVIEW:
            self.mode = FULLSCREEN
        else:
            self.mode = OVERVIEW
