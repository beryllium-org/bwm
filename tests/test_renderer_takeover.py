"""Host tests for the renderer's console takeover (enable -> gui_group -> mode)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bwm import core, renderer, widgets


class FakeDisplay:
    def __init__(self):
        self.width = 320
        self.height = 240
        self.root_group = "boot-group"
        self.auto_refresh = True
        self.refreshed = 0

    def refresh(self):
        self.refreshed += 1


class FakeGroup:
    """displayio.Group stand-in for host runs (append/pop/len only)."""

    def __init__(self, x=0, y=0):
        self.x = x
        self.y = y
        self._kids = []

    def append(self, kid):
        self._kids.append(kid)

    def pop(self, idx=None):
        if idx is None:
            self._kids.pop()
        else:
            self._kids.pop(idx)

    def index(self, kid):
        return self._kids.index(kid)

    def insert(self, idx, kid):
        self._kids.insert(idx, kid)

    def remove(self, kid):
        self._kids.remove(kid)

    def __len__(self):
        return len(self._kids)


class FakeBitmap:
    def __init__(self, width, height, value_count):
        self.width = width
        self.height = height
        self.value_count = value_count
        self.bits_per_value = (value_count - 1).bit_length()
        self.data = bytearray(width * height)

    def fill(self, value):
        self.data[:] = bytes([value]) * len(self.data)

    def _at(self, xy):
        x, y = xy
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(xy)
        return y * self.width + x

    def __getitem__(self, xy):
        return self.data[self._at(xy)]

    def __setitem__(self, xy, value):
        self.data[self._at(xy)] = value


class FakeTileGrid:
    def __init__(self, bitmap, pixel_shader, x=0, y=0):
        self.bitmap = bitmap
        self.pixel_shader = pixel_shader
        self.x = x
        self.y = y


class Shim:
    Group = FakeGroup
    Palette = None
    Bitmap = None
    TileGrid = None


class BitmapShim(Shim):
    Bitmap = FakeBitmap
    TileGrid = FakeTileGrid


class ModeConsole:
    """tdeckVT-style console: enable()/disable(), mode() switch, gui_group.

    `calls` records the full takeover/shutdown ordering: "enable",
    "group" (a gui_group assignment) and the mode() booleans.
    """

    def __init__(self, group="default-group", enabled=False):
        self.calls = []
        self.group = group
        self._enabled = enabled
        self.display = FakeDisplay()

    @property
    def enabled(self):
        return self._enabled

    @property
    def gui_group(self):
        return self.group

    @gui_group.setter
    def gui_group(self, group):
        self.calls.append("group")
        self.group = group

    def enable(self):
        self.calls.append("enable")
        self._enabled = True

    def disable(self):
        self.calls.append("disable")
        self._enabled = False

    def mode(self, graphics=False):
        self.calls.append(graphics)


class ModeOnlyConsole:
    """A mode/gui_group console with no enable()/disable()/enabled at all."""

    def __init__(self, group="default-group"):
        self.calls = []
        self.group = group
        self.display = FakeDisplay()

    @property
    def gui_group(self):
        return self.group

    @gui_group.setter
    def gui_group(self, group):
        self.calls.append("group")
        self.group = group

    def mode(self, graphics=False):
        self.calls.append(graphics)


class RawConsole:
    """ttyDISPLAY0-style console with no mode/gui_group contract."""

    def __init__(self):
        self.display = FakeDisplay()
        self.enabled = False
        self.calls = []

    def enable(self):
        self.enabled = True
        self.calls.append("enable")

    def disable(self):
        self.enabled = False
        self.calls.append("disable")


def install(consoles):
    renderer._be = type("Stub", (), {"pv": [{"consoles": consoles}]})()


def make_renderer():
    return renderer.Renderer()


def test_find_console_prefers_mode_console():
    mode = ModeConsole()
    install({"tty1": mode})
    assert renderer.find_console() is mode
    install({"ttyDISPLAY0": RawConsole(), "tty1": mode})
    assert renderer.find_console() is mode


def test_find_console_requires_mode_console():
    install({})
    assert renderer.find_console() is None
    install({"ttyDISPLAY0": RawConsole()})
    assert renderer.find_console() is None
    install({"ttyUSB0": object()})
    assert renderer.find_console() is None


def test_find_console_mode_capable_ttydisplay0_first():
    raw_mode = ModeConsole()
    other = ModeConsole()
    install({"tty1": other, "ttyDISPLAY0": raw_mode})
    assert renderer.find_console() is raw_mode


def test_mode_takeover_and_restore():
    mode = ModeConsole()
    saved = renderer.displayio
    renderer.displayio = Shim()
    try:
        install({"tty1": mode})
        r = make_renderer()
        r._takeover_mode(mode)
        # enable() must run before the gui_group install and mode(True):
        # only enable() sets the _conn gate that lets keys into in_waiting()
        assert mode.calls == ["enable", "group", True], mode.calls
        assert mode.enabled is True
        assert r.console is mode
        assert r.width == 320 and r.height == 240, (r.width, r.height)
        # the display object must never be touched on a mode console
        assert mode.display.root_group == "boot-group"
        r.shutdown()
        # text mode first, gui_group restored, then the unlock is undone
        assert mode.calls == [
            "enable",
            "group",
            True,
            False,
            "group",
            "disable",
        ], mode.calls
        assert mode.group == "default-group", mode.group
        assert mode.enabled is False
        assert r.root is None
        r.shutdown()  # idempotent
        assert len(mode.calls) == 6, mode.calls
    finally:
        renderer.displayio = saved


def test_takeover_skips_enable_when_already_connected():
    saved = renderer.displayio
    renderer.displayio = Shim()
    try:
        mode = ModeConsole(enabled=True)
        install({"tty1": mode})
        r = make_renderer()
        r._takeover_mode(mode)
        assert mode.calls == ["group", True], mode.calls
        assert r.console is mode
        r.shutdown()
        # it was connected before the takeover: disable() must NOT run
        assert mode.calls == ["group", True, False, "group"], mode.calls
        assert mode.enabled is True
    finally:
        renderer.displayio = saved


def test_takeover_works_without_enable_contract():
    saved = renderer.displayio
    renderer.displayio = Shim()
    try:
        con = ModeOnlyConsole()
        install({"tty1": con})
        r = make_renderer()
        r._takeover_mode(con)
        # the selection contract stays mode/gui_group-only: enable() is
        # optional, and its absence is not a failure
        assert con.calls == ["group", True], con.calls
        assert r.console is con
        r.shutdown()
        assert con.calls == ["group", True, False, "group"], con.calls
    finally:
        renderer.displayio = saved


def test_mode_takeover_failure_rolls_back():
    saved = renderer.displayio
    renderer.displayio = Shim()

    class Boom(ModeConsole):
        def mode(self, graphics=False):
            raise OSError("dead")

    try:
        mode = Boom()
        install({"tty1": mode})
        r = make_renderer()
        r._takeover_mode(mode)
        # everything the failed enter did is undone: group restored and the
        # enable() undone via disable(); mode(False) never logs because the
        # stub's mode() raises before recording
        assert mode.calls == ["enable", "group", "group", "disable"], mode.calls
        assert mode.group == "default-group"
        assert mode.enabled is False
        assert r.console is None
        assert r._mode is False
        assert r.width is None
    finally:
        renderer.displayio = saved


def test_takeover_enable_failure_rolls_back():
    saved = renderer.displayio
    renderer.displayio = Shim()

    class NoEnable(ModeConsole):
        def enable(self):
            self.calls.append("enable")
            raise OSError("no input")

    try:
        mode = NoEnable()
        install({"tty1": mode})
        r = make_renderer()
        r._takeover_mode(mode)
        # enable() failed before mode/gui_group were touched: only the
        # gui_group snapshot restore runs, and the console stays out
        assert mode.calls == ["enable", "group"], mode.calls
        assert r.console is None
        assert r._mode is False
        assert mode.group == "default-group"
    finally:
        renderer.displayio = saved


def test_takeover_disables_auto_refresh_and_flush_restores():
    saved = renderer.displayio
    renderer.displayio = Shim()
    try:
        mode = ModeConsole()
        install({"tty1": mode})
        r = make_renderer()
        r._takeover_mode(mode)
        assert mode.display.auto_refresh is False  # manual refresh while owned
        r.flush()
        assert mode.display.refreshed == 1
        r.flush()
        assert mode.display.refreshed == 2
        r.shutdown()
        assert mode.display.auto_refresh is True  # restored to what it was
        r.flush()  # idle after shutdown: no refresh, no error
        assert mode.display.refreshed == 2
    finally:
        renderer.displayio = saved


def test_flush_noop_without_manual_refresh():
    saved = renderer.displayio
    renderer.displayio = Shim()
    try:
        mode = ModeConsole()
        del mode.display.auto_refresh  # console without the attribute
        install({"tty1": mode})
        r = make_renderer()
        r._takeover_mode(mode)
        r.flush()  # must not raise
        assert r._auto_off is False
        r.shutdown()
    finally:
        renderer.displayio = saved


class MiniTdeck(ModeConsole):
    """Faithful model of tdeckVT's keyboard gate (line numbers from tdeckVT.py).

    Keys reach _in_buf only under _conn (l.486 `if self._conn: self._key()`);
    enable() sets _conn but early-returns once _gfx (l.645); mode(True) sets
    _gfx (l.689-692); in_waiting()/read() merely report _in_buf after _rr()
    (l.541-543, 632-642) and never check _conn themselves.
    """

    def __init__(self, group="default-group"):
        ModeConsole.__init__(self, group=group)
        self._conn = False
        self._gfx = False
        self._in_buf = bytearray()

    @property
    def enabled(self):
        return self._conn

    def enable(self):
        if self._gfx:  # tdeckVT l.645: no-op once graphics mode is on
            return
        self.calls.append("enable")
        self._conn = True
        self._in_buf = bytearray()

    def disable(self):
        self.calls.append("disable")
        self._conn = False
        self._in_buf = bytearray()

    def mode(self, graphics=False):
        self.calls.append(graphics)
        if graphics and not self._gfx:
            self._gfx = True
        elif not graphics and self._gfx:
            self._gfx = False

    def press(self, byte):
        """One key byte as _rr() would treat it (tdeckVT l.484-487)."""
        if self._conn:
            self._in_buf.append(byte)

    @property
    def in_waiting(self):
        return len(self._in_buf)

    def read(self, count=None):
        if count is None:
            count = len(self._in_buf)
        res = bytes(self._in_buf[:count])
        del self._in_buf[: len(res)]
        return res


def test_keyboard_gate_opens_after_takeover():
    saved = renderer.displayio
    renderer.displayio = Shim()
    try:
        con = MiniTdeck()
        install({"tty1": con})
        r = make_renderer()
        r._takeover_mode(con)
        assert con.enabled is True  # enable() ran, and before mode(True)
        assert con._gfx is True
        con.press(ord("h"))
        assert con.in_waiting == 1  # keys now reach in_waiting()
        assert con.read(1) == b"h"
        r.shutdown()
        assert con._gfx is False  # text mode again
        assert con.enabled is False  # handed back locked, as found
        con.press(ord("x"))
        assert con.in_waiting == 0  # keys swallowed again while locked
    finally:
        renderer.displayio = saved


def test_mode_before_enable_leaves_keyboard_dead():
    # documents why the takeover order is fixed: mode(True) first would
    # make enable() a no-op (tdeckVT l.645), so _conn never turns on and
    # no key ever lands in in_waiting()/read()
    con = MiniTdeck()
    con.mode(True)
    con.enable()
    assert con.enabled is False
    con.press(ord("h"))
    assert con.in_waiting == 0


def bitmap_renderer():
    saved = (
        renderer.displayio,
        getattr(renderer, "bitmaptools", None),
        getattr(widgets, "displayio", None),
        getattr(widgets, "bitmaptools", None),
        widgets._fonts,
        renderer._palette,
    )
    renderer.displayio = BitmapShim
    renderer.bitmaptools = None
    renderer._palette = None
    widgets.displayio = BitmapShim
    widgets.bitmaptools = None
    widgets._fonts = {}
    con = ModeConsole()
    install({"tty1": con})
    rend = renderer.Renderer()
    assert rend.connect()
    return rend, saved


def restore_bitmap_renderer(saved):
    (
        renderer.displayio,
        renderer.bitmaptools,
        widgets.displayio,
        widgets.bitmaptools,
        widgets._fonts,
        renderer._palette,
    ) = saved


def test_fullscreen_uses_only_focused_full_size_bitmap():
    rend, saved = bitmap_renderer()
    try:
        first, second = core.Window("A"), core.Window("B")
        rend.add_window(first)
        rend.add_window(second)
        for win in (first, second):
            assert (win.bitmap.width, win.bitmap.height) == (320, 240)
            assert win.bitmap.value_count == 256
            assert (win.w, win.h) == (320, 240)
        assert first.bitmap is not second.bitmap

        second.content.rect(0, 0, 320, 240, renderer.ACCENT)
        rend.present(second, overview=False)
        assert rend.surface.bitmap is second.bitmap
        assert (rend.surface.x, rend.surface.y) == (0, 0)
        assert rend.surface.bitmap is not first.bitmap
        rend.bar(["A", "B"], 1, show=False)
        assert len(rend.bargroup) == 0

        rend.present(second, overview=True)
        assert rend.surface.bitmap is second._preview
        assert (rend.surface.bitmap.width, rend.surface.bitmap.height) == (288, 216)
        assert (rend.surface.x, rend.surface.y) == (16, 7)
        assert rend.surface.bitmap[0, 0] == renderer.ACCENT
        rend.bar(["A", "B"], 1, show=True)
        assert len(rend.bargroup) == 1
    finally:
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_window_surface_is_lazy_until_first_draw():
    rend, saved = bitmap_renderer()
    try:
        win = core.Window("idle")
        rend.add_window(win)
        assert win.content is not None
        assert win.content._bitmap is None
        rend.present(win, overview=False)
        assert win.content._bitmap is None  # merely showing an idle app draws nothing
        assert rend.surface is None
        bitmap = win.bitmap  # direct bitmap access is an app's first draw path
        assert bitmap is win.content._bitmap
        assert (bitmap.width, bitmap.height) == (320, 240)
    finally:
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_one_preview_buffer_is_shared_across_windows():
    rend, saved = bitmap_renderer()
    calls = []
    original = renderer.downscale
    renderer.downscale = lambda src, dst: calls.append((src, dst))
    try:
        first, second = core.Window("A"), core.Window("B")
        rend.add_window(first)
        rend.add_window(second)
        first.content.fill()
        second.content.fill()
        rend.present(first, overview=True)
        shared = rend._preview
        assert shared is not None
        assert rend.surface.bitmap is shared
        rend.present(second, overview=True)
        assert rend._preview is shared
        assert rend.surface.bitmap is shared
        assert len(calls) == 2  # a focus switch must refresh the shared pixels
        rend.present(second, overview=True)
        assert len(calls) == 2  # same window + revision stays cached
        rend.present(first, overview=True)
        assert len(calls) == 3  # switching back must not show B's pixels
    finally:
        renderer.downscale = original
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_preview_cached_until_focus_or_surface_changes():
    rend, saved = bitmap_renderer()
    calls = []
    original = renderer.downscale
    renderer.downscale = lambda src, dst: calls.append((src, dst))
    try:
        win = core.Window("A")
        rend.add_window(win)
        win.content.fill()
        rend.present(win, overview=True)
        rend.present(win, overview=True)
        assert len(calls) == 1
        rend.present(win, overview=False)
        rend.present(win, overview=True)
        assert len(calls) == 1
        win.changed()
        rend.present(win, overview=True)
        assert len(calls) == 2
    finally:
        renderer.downscale = original
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_drop_window_releases_surface_and_app_references():
    rend, saved = bitmap_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        win.content.fill()
        win.label("held by a widget")
        win.menu(["one"])
        win.requests.append("another_app")
        win.broker = object()
        rend.present(win, overview=True)
        content = win.content
        shared = rend._preview
        rend.drop_window(win)
        assert content.bitmap is None  # stale labels cannot keep the 76.8 KB store alive
        assert win.bitmap is None and win.content is None
        assert win.widgets == [] and win.controls == []
        assert win.requests == [] and win._events == []
        assert win.broker is None
        assert win._preview is None
        assert rend._preview is shared  # the one reusable scratch buffer survives
        assert rend._preview_window is None
        rend.present(win, overview=True)
        assert rend.surface is None  # dropped windows cannot resurrect a surface
    finally:
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_downscale_uses_rotozoom_and_python_fallback_is_nearest():
    src = FakeBitmap(4, 4, 256)
    dst = FakeBitmap(2, 2, 256)
    for y in range(4):
        for x in range(4):
            src[x, y] = y * 4 + x

    class Tools:
        def __init__(self):
            self.kwargs = None

        def rotozoom(self, dest, source, **kwargs):
            self.kwargs = kwargs
            dst.fill(9)

    saved = getattr(renderer, "bitmaptools", None)
    tools = Tools()
    renderer.bitmaptools = tools
    try:
        renderer.downscale(src, dst)
        assert tools.kwargs["ox"] == 0 and tools.kwargs["oy"] == 0
        assert tools.kwargs["px"] == 0 and tools.kwargs["py"] == 0
        assert tools.kwargs["scale"] == 0.5
        assert dst[0, 0] == 9
        renderer.bitmaptools = None
        renderer.downscale(src, dst)
        assert [dst[x, y] for y in range(2) for x in range(2)] == [0, 2, 8, 10]
    finally:
        renderer.bitmaptools = saved


def test_canvas_clips_rectangles_and_text_to_monitor_surface():
    saved_dio = getattr(widgets, "displayio", None)
    saved_tools = getattr(widgets, "bitmaptools", None)
    saved_fonts = widgets._fonts
    widgets.displayio = BitmapShim
    widgets.bitmaptools = None
    widgets._fonts = {}
    try:
        canvas = widgets.Canvas(8, 5)
        canvas.rect(-3, -2, 20, 20, renderer.FG)
        assert all(value == renderer.FG for value in canvas.bitmap.data)
        canvas.fill()
        widgets.Label(canvas, -2, 0, "too long", tier="micro")
        widgets.ListView(canvas, 0, 0, 20, 10, ["one", "two"], tier="micro")
        assert canvas.revision > 1
    finally:
        widgets.displayio = saved_dio
        widgets.bitmaptools = saved_tools
        widgets._fonts = saved_fonts


def main():
    tests = [
        test_find_console_prefers_mode_console,
        test_find_console_requires_mode_console,
        test_find_console_mode_capable_ttydisplay0_first,
        test_mode_takeover_and_restore,
        test_takeover_skips_enable_when_already_connected,
        test_takeover_works_without_enable_contract,
        test_mode_takeover_failure_rolls_back,
        test_takeover_enable_failure_rolls_back,
        test_keyboard_gate_opens_after_takeover,
        test_mode_before_enable_leaves_keyboard_dead,
        test_takeover_disables_auto_refresh_and_flush_restores,
        test_flush_noop_without_manual_refresh,
        test_fullscreen_uses_only_focused_full_size_bitmap,
        test_window_surface_is_lazy_until_first_draw,
        test_one_preview_buffer_is_shared_across_windows,
        test_preview_cached_until_focus_or_surface_changes,
        test_drop_window_releases_surface_and_app_references,
        test_downscale_uses_rotozoom_and_python_fallback_is_nearest,
        test_canvas_clips_rectangles_and_text_to_monitor_surface,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as exc:
            failed += 1
            print("FAIL %s [%s]: %s" % (t.__name__, type(exc).__name__, exc))
        else:
            print("PASS %s" % t.__name__)
    renderer._be = None
    print("%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
