"""BWM entry point: process-per-app, single-surface overview and chords.

Takeover sequence (tdeckVT contract): enable() -> gui_group -> mode(True).
The WM starts in overview with only the launcher; Ctrl+P (byte 0x10)
toggles fullscreen, Ctrl+Q (byte 0x11) closes the
focused app, and Ctrl+Space (or Alt+L on boards with an Alt key) locks the
screen. Ctrl-C goes to the focused app.
Quitting the launcher also exits.
"""

import gc
import sys
import time

try:
    _self = pvd[get_pid()][0]
    if not _self.endswith(".py"):
        _self = globals().get("__file__", "")
    _dir = _self[: _self.rfind("/")] if "/" in _self else ""
    if _dir and _dir not in sys.path:
        sys.path.insert(0, _dir)
except Exception:
    pass

rename_process("bwm")
vr("opts", be.api.xarg())
be.api.setvar("return", "1")
try:
    be.io.ledset(1)  # idle: the WM is up and idles between pumps
except Exception:
    pass



def main():
    # helpers live inside main(): fpexec resolves nested names from globals
    from bwm import actions, core, lock, renderer, widgets

    class Pump:
        """Raw console bytes, touch points and mouse deltas -> raw events.

        Events: ("key", name), ("mouse", dx, dy, clicks), ("touch", gesture),
        ("mode",) from Ctrl+P, ("quit",) from Ctrl+Q, ("lock",) from
        Ctrl+Space or Alt+L.
        """

        def __init__(self, console, pad):
            from bwm import lock

            self.console = console
            self.pad = pad
            self.held = False
            self.two = False
            self.sx = self.sy = self.ex = self.ey = 0
            self.t0 = 0.0
            self._key_decoder = lock.Keys()
            self._out = []

        def read(self):
            out = self._out
            del out[:]
            self._keys(out)
            self._mouse(out)
            self._touch(out)
            return out

        def _keys(self, out):
            if self.console is None:
                return
            self._key_decoder.feed(now=time.monotonic(), out=out)
            try:
                waiting = self.console.in_waiting
            except Exception:
                return
            if not waiting:
                return
            try:
                data = self.console.read(waiting)
            except Exception:
                return
            if data:
                self._key_decoder.feed(data, time.monotonic(), out)

        def _mouse(self, out):
            if self.console is None:
                return
            read_mouse = getattr(self.console, "read_mouse", None)
            if read_mouse is None:
                return
            try:
                dx, dy, clicks = read_mouse()
            except Exception:
                return
            if dx or dy or clicks:
                out.append(("mouse", dx, dy, clicks))

        def _touch(self, out):
            if self.pad is None:
                return
            now = time.monotonic()
            try:
                touches = self.pad.touches
            except Exception:
                touches = None
            if touches:
                try:
                    pt = touches[0]
                    if isinstance(pt, dict):
                        x, y = pt.get("x", 0), pt.get("y", 0)
                    else:
                        x, y = pt[1], 240 - pt[0]
                except (TypeError, IndexError, KeyError):
                    return
                if not self.held:
                    self.held = True
                    self.sx, self.sy = x, y
                    self.t0 = now
                self.ex, self.ey = x, y
                if len(touches) > 1:
                    self.two = True
            elif self.held:
                self.held = False
                if self.two:
                    self.two = False
                    out.append(("touch", "two_finger_tap"))
                    return
                dx = self.ex - self.sx
                dy = self.ey - self.sy
                if abs(dx) > 8 or abs(dy) > 8:
                    if abs(dx) >= abs(dy):
                        out.append(("touch", "swipe_left" if dx < 0 else "swipe_right"))
                    else:
                        out.append(("touch", "swipe_up" if dy < 0 else "swipe_down"))
                elif now - self.t0 < 0.6:
                    out.append(("touch", "tap", self.sx, self.sy))

    rend = renderer.Renderer()
    if not rend.connect() or rend.width is None or rend.height is None:
        term.write("bwm: no mode/gui_group virtual console with a live display")
        return

    widgets.set_screen(rend.width, rend.height)
    con = rend.console
    source = term.console

    try:
        from bwm import config

        disp = getattr(rend.console, "display", None)
        if disp is not None:
            disp.brightness = min(0.99, config.brightness() / 100.0)
    except Exception:
        pass

    touch = None
    for name in ("ftouch", "gtouch"):
        try:
            touch = be.devices[name][0]
            break
        except Exception:
            touch = None

    class App:
        """Protocol proxy: runs one app's code under its own pid and container."""

        def __init__(self, name, pid, ns):
            self.name = name
            self.pid = pid
            self.ns = ns
            self.grace = 0

        def _call(self, meth, *args):
            if self.pid not in pv:
                return
            pushed = pid_activate(self.pid)
            try:
                fn = self.ns.get(meth)
                if fn is not None:
                    fn(*args)
            finally:
                if pushed:
                    pid_deactivate()

        def setup(self, window):
            self._call("setup", window)

        def tick(self, window):
            self._call("tick", window)

        def alive(self):
            return self.pid in pv

        def reap(self):
            if self.pid in pv and pid_activate(self.pid):
                end_process()

    def resolve(name):
        for path in ("/bin/" + name + ".py", "/bin/bwm/" + name + ".py"):
            try:
                if be.api.fs.isdir(path) == 0:
                    return path
            except Exception:
                pass
        return None

    desk = core.Desk()
    dying = []  # invisible, non-ticking apps waiting out their quit grace
    state = {"exit": False}
    locked = lock.Lock(rend)
    unlocked_mode = core.OVERVIEW
    bstat = {"val": None, "t": -86400.0}

    def read_battery():
        try:
            bat = be.devices["bat"][0]
            val = int(bat.percentage)
        except Exception:
            return None
        return val if 0 <= val <= 100 else None

    def poll_battery():
        if time.monotonic() - bstat["t"] < 3.0:
            return
        bstat["t"] = time.monotonic()
        val = read_battery()
        if val is not None:
            bstat["val"] = val

    bar_titles = []
    window_scan = []

    def layout():
        del bar_titles[:]
        for window in desk.windows:
            bar_titles.append(window.title)
        if locked.active:
            rend.present(None, overview=True)
            rend.bar(
                bar_titles,
                desk.focus,
                show=bool(desk.windows),
                battery=bstat["val"],
            )
            locked.show()
            return
        overview = desk.mode == core.OVERVIEW
        rend.present(desk.focused(), overview=overview)
        rend.bar(
            bar_titles,
            desk.focus,
            show=overview and bool(desk.windows),
            battery=bstat["val"],
        )

    def overview_move(name):
        """Move through the ordered app list with any direction key."""
        step = {
            "up": -1,
            "w": -1,
            "k": -1,
            "left": -1,
            "a": -1,
            "h": -1,
            "down": 1,
            "s": 1,
            "j": 1,
            "right": 1,
            "d": 1,
            "l": 1,
        }.get(name)
        if step is None:
            return False
        before = desk.focus
        desk.move(step)
        if desk.focus != before:
            layout()
            return True
        return False

    flick = [0.0, 0.0]

    def overview_flick(dx, dy):
        """Trackball flicks move focus like direction keys in overview.

        Deltas accumulate across loops; every 3 px of travel (the broker's
        velocity step) moves one step, capped per loop like Broker.CAP.
        """
        moved = False
        fx = flick[0] + dx
        fy = flick[1] + dy
        n = 0
        while fx >= 3.0 and n < 6:
            moved = overview_move("right") or moved
            fx -= 3.0
            n += 1
        while fx <= -3.0 and n < 6:
            moved = overview_move("left") or moved
            fx += 3.0
            n += 1
        while fy >= 3.0 and n < 6:
            moved = overview_move("down") or moved
            fy -= 3.0
            n += 1
        while fy <= -3.0 and n < 6:
            moved = overview_move("up") or moved
            fy += 3.0
            n += 1
        flick[0], flick[1] = fx, fy
        return moved

    def apply_scheme(window):
        try:
            window.broker.scheme = actions.check(window.scheme)
        except Exception:
            window.scheme = window.broker.scheme

    def spawn(name):
        """Exec one app under its own pid, hand it a Window; None on failure."""
        path = resolve(name)
        if path is None:
            term.write("bwm: no app called " + name)
            return None
        try:
            code = be.api.code_load(path)
        except Exception as err:
            term.write("bwm: cannot load " + name + ": " + str(err))
            return None
        window = core.Window(title=name)
        window.broker = actions.Broker()
        pid = launch_process(name)
        ns = core.app_globals(name, globals())
        try:
            exec(code, ns, ns)
        except Exception as err:
            term.write("bwm: app " + name + " failed to load: " + str(err))
            pid_activate(pid)
            end_process()
            return None
        app = App(name, get_pid(), ns)
        pid_deactivate()
        rend.add_window(window)
        desk.spawn(window)
        window.app = app
        layout()

        def boot():
            app.setup(window)
            apply_scheme(window)
            app.tick(window)

        err = core.guarded(boot)
        if err is not None:
            app_crashed(window, err)
            return None
        if not app.alive() or window.quit:
            close_window(window)
            return None
        layout()
        return window

    def close_window(window):
        """Reap the app, release every reference, and return to overview."""
        if window is None:
            return
        app = window.app
        window.app = None
        if app is not None:
            app.reap()
            app.ns = None
        if window in dying:
            dying.remove(window)
        if window in desk.windows:
            desk.close(window)
            desk.leave()
        rend.drop_window(window)
        layout()
        if getattr(window, "primary", False):
            state["exit"] = True
        gc.collect()

    def quit_request(window):
        """Ctrl-Q: hide and quiesce now; defer only the process reap."""
        if window is None or window.quit:
            return
        window.close()  # sets quit and discards already queued input
        if window.app is not None and window.app.grace == 0:
            window.app.grace = 45  # ticks (~1.5 s) before end_process
        dying.append(window)
        desk.close(window)
        rend.drop_window(window)
        desk.leave()
        layout()
        if getattr(window, "primary", False):
            state["exit"] = True

    def app_crashed(window, err):
        """Report one line, then kill and clean the offending app; WM lives on."""
        try:
            term.write("bwm: app " + window.title + " crashed: " + str(err))
        except Exception:
            pass
        close_window(window)

    def tick_window(window):
        """One guarded live-app tick; no closure allocation on the 30 ms path."""
        if window.quit or window.app is None:
            return
        try:
            window.app.tick(window)
            apply_scheme(window)
        except Exception as err:
            app_crashed(window, err)


    launcher = spawn("bwm_launcher")
    if launcher is None:
        rend.shutdown()
        be.api.setvar("return", "1")
        return
    launcher.primary = True
    layout()
    rend.flush()

    pump = Pump(con if con is not None else source, touch)
    be.api.setvar("return", "1")

    try:
        while not state["exit"]:
            try:
                be.api.tasks.run()
            except Exception:
                pass
            window_scan[:] = desk.windows
            for window in window_scan:
                while window.requests:
                    name = window.requests.pop(0)
                    err = core.guarded(lambda: spawn(name))
                    if err is not None:
                        app_crashed(window, err)
                        break
            window_scan[:] = desk.windows
            for window in window_scan:
                app = window.app
                if app is None:
                    continue
                if not app.alive() or window.quit:
                    close_window(window)
            window_scan[:] = dying
            for window in window_scan:
                app = window.app
                if app is None or not app.alive():
                    close_window(window)
                elif app.grace > 0:
                    app.grace -= 1
                    if app.grace <= 0:
                        close_window(window)
            if state["exit"] or not desk.windows:
                break
            for event in pump.read():
                kind = event[0]
                if kind == "lock":
                    if locked.active:
                        locked.exit()
                        desk.mode = unlocked_mode
                    else:
                        unlocked_mode = desk.mode
                        desk.leave()
                        locked.enter()
                    layout()
                    continue
                if not locked.accepts(event):
                    if kind == "key":
                        locked.wake()
                    continue
                if kind == "mode":
                    desk.toggle()
                    layout()
                    continue
                if kind == "quit":
                    quit_request(desk.focused())
                    continue
                if desk.mode == core.OVERVIEW:
                    # touch swipes are inverted on purpose: a flick drags
                    # the deck, so swipe up/right = next focus
                    if core.overview_accepts(event):
                        desk.toggle()
                        layout()
                    elif kind == "key":
                        overview_move(event[1])
                    elif kind == "touch":
                        step = {
                            "swipe_up": "down",
                            "swipe_down": "up",
                            "swipe_left": "right",
                            "swipe_right": "left",
                        }.get(event[1])
                        if step is not None:
                            overview_move(step)
                    elif kind == "mouse":
                        overview_flick(event[1], event[2])
                    continue
                window = desk.focused()
                if window is None:
                    continue
                broker = window.broker
                if kind == "key":
                    window._events.extend(broker.key(event[1]))
                elif kind == "mouse":
                    window._events.extend(broker.mouse(event[1], event[2], event[3]))
                elif kind == "touch":
                    window._events.extend(broker.touch(*event[1:]))
            if not desk.windows:
                break  # everything closed: overview with nothing left exits
            window = desk.focused()
            if window is not None and window.app is not None:
                tick_window(window)
            poll_battery()
            layout()
            # auto_refresh is off while BWM holds the screen: one flush = one frame
            rend.flush()
            locked.tick()
            time.sleep(0.03)
    except KeyboardInterrupt:
        pass
    except Exception as err:
        term.write("BWM stopped: " + str(err))
    finally:
        locked.restore()
        for window in list(desk.windows) + dying:
            app = window.app
            window.app = None
            if app is not None:
                app.reap()
                app.ns = None
            rend.drop_window(window)
        gc.collect()
        rend.shutdown()

    be.api.setvar("return", "0")


main()
