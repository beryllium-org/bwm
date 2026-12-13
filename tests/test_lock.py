"""Host tests for BWM lock chords, input gating, overlay and backlight."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bwm import actions, lock, renderer, widgets


class FakeDisplay:
    def __init__(self, brightness=0.8):
        self._brightness = brightness
        self.values = [brightness]

    @property
    def brightness(self):
        return self._brightness

    @brightness.setter
    def brightness(self, value):
        self._brightness = value
        self.values.append(value)


class FakeConsole:
    def __init__(self):
        self.display = FakeDisplay()


class FakeRend:
    def __init__(self):
        self.console = FakeConsole()
        self.root = None


class FakeBitmap:
    def __init__(self, width, height, value_count):
        self.width = width
        self.height = height
        self.data = bytearray(width * height)

    def fill(self, value):
        self.data[:] = bytes([value]) * len(self.data)

    def __getitem__(self, xy):
        x, y = xy
        return self.data[y * self.width + x]

    def __setitem__(self, xy, value):
        x, y = xy
        if 0 <= x < self.width and 0 <= y < self.height:
            self.data[y * self.width + x] = value


class FakeGroup:
    def __init__(self):
        self.children = []

    def append(self, child):
        self.children.append(child)

    def index(self, child):
        return self.children.index(child)

    def pop(self, index):
        return self.children.pop(index)


class FakeTileGrid:
    def __init__(self, bitmap, pixel_shader, x=0, y=0):
        self.bitmap = bitmap
        self.pixel_shader = pixel_shader
        self.x = x
        self.y = y


class BitmapShim:
    Bitmap = FakeBitmap
    Group = FakeGroup
    TileGrid = FakeTileGrid
    Palette = None


def test_lock_chord_decode_whole_and_split():
    keys = lock.Keys()
    assert keys.feed(b"$ ", now=1.0) == [("lock",)]
    assert keys.feed(b"$", now=2.0) == []
    assert keys.feed(b" ", now=2.01) == [("lock",)]
    assert keys.feed(b"$x", now=3.0) == [("key", "$"), ("key", "x")]
    assert keys.feed(b"$", now=4.0) == []
    assert keys.feed(now=4.2) == [("key", "$")]


def test_alt_l_lock_whole_and_split():
    keys = lock.Keys()
    assert keys.feed(b"\x1bl", now=1.0) == [("lock",)]
    assert keys.feed(b"\x1b", now=2.0) == []
    assert keys.feed(b"l", now=2.01) == [("lock",)]
    # stale ESC still degrades to the escape key
    assert keys.feed(b"\x1b", now=3.0) == []
    assert keys.feed(b"l", now=3.5) == [("key", "escape"), ("key", "l")]


def test_existing_key_decode_and_escape_split_survive():
    keys = lock.Keys()
    assert keys.feed(b"\x10\x11\n\x7f", now=1.0) == [
        ("mode",),
        ("quit",),
        ("key", "return"),
        ("key", "backspace"),
    ]
    # 0x0D ($+M on the T-Deck) is intentionally inert: no chord, not forwarded.
    assert keys.feed(b"\x0d", now=1.1) == []
    assert keys.feed(b"\x1b[", now=2.0) == []
    assert keys.feed(b"A", now=2.01) == [("key", "up")]
    assert keys.feed(b"\x1b", now=3.0) == []
    assert keys.feed(now=3.2) == [("key", "escape")]


def test_key_decoder_can_reuse_caller_output_buffer():
    keys = lock.Keys()
    out = []
    assert keys.feed(b"a", now=1.0, out=out) is out
    assert out == [("key", "a")]
    del out[:]
    assert keys.feed(now=2.0, out=out) is out
    assert out == []


def test_ctrl_c_is_a_raw_key_not_a_wm_exit():
    keys = lock.Keys()
    assert keys.feed(b"\x03", now=1.0) == [("key", "ctrl_c")]
    assert actions.Broker("keyboard").key("ctrl_c") == ["ctrl_c"]
    assert actions.Broker("full").key("ctrl_c") == ["ctrl_c"]
    assert actions.Broker().key("ctrl_c") == []


def test_locked_input_gate_only_accepts_unlock_chord():
    locked = lock.Lock(FakeRend())
    assert locked.accepts(("key", "ctrl_c"))
    locked.active = True
    assert locked.accepts(("lock",))
    for event in (("key", "ctrl_c"), ("quit",), ("mode",), ("mouse", 1, 0, 0)):
        assert not locked.accepts(event)


def test_backlight_fades_after_lit_polls_and_restores_saved_level():
    rend = FakeRend()
    locked = lock.Lock(rend)
    original_sleep = lock.time.sleep
    lock.time.sleep = lambda _seconds: None
    try:
        assert locked.enter()
        assert not locked.enter()
        for _ in range(lock.Lock.LIT_POLLS - 1):
            locked.tick()
        assert rend.console.display.brightness == 0.8
        locked.tick()
        assert rend.console.display.brightness == 0.0
        values = rend.console.display.values
        assert max(abs(b - a) for a, b in zip(values, values[1:])) <= 0.025001
        assert locked.exit()
        assert rend.console.display.brightness == 0.8
        assert not locked.exit()
        values = rend.console.display.values
        assert max(abs(b - a) for a, b in zip(values, values[1:])) <= 0.025001
    finally:
        lock.time.sleep = original_sleep


def test_wake_while_locked_pulses_backlight_and_refades():
    rend = FakeRend()
    locked = lock.Lock(rend)
    original_sleep = lock.time.sleep
    lock.time.sleep = lambda _seconds: None
    try:
        locked.enter()
        for _ in range(lock.Lock.LIT_POLLS):
            locked.tick()
        assert rend.console.display.brightness == 0.0  # fully dimmed
        assert locked.wake()  # any key while locked
        assert rend.console.display.brightness == 0.8  # saved level restored
        for _ in range(lock.Lock.LIT_POLLS - 1):
            locked.tick()
        assert rend.console.display.brightness == 0.8
        locked.tick()
        assert rend.console.display.brightness == 0.0  # re-faded, still locked
        assert locked.active
        # wake is a no-op when not locked
        locked.exit()
        assert rend.console.display.brightness == 0.8
        assert not locked.wake()
    finally:
        lock.time.sleep = original_sleep


def test_lock_overlay_is_dim_normal_text_with_corner_margin():
    rend = FakeRend()
    rend.root = FakeGroup()
    saved = (
        renderer.displayio,
        renderer._palette,
        getattr(widgets, "displayio", None),
        widgets._fonts,
        widgets.Label,
    )
    seen = {}

    def capture_label(*args, **kwargs):
        seen.update(kwargs)
        return saved[-1](*args, **kwargs)

    renderer.displayio = BitmapShim
    renderer._palette = None
    widgets.displayio = BitmapShim
    widgets._fonts = {}
    widgets.Label = capture_label
    locked = lock.Lock(rend)
    try:
        locked.show()
        assert len(rend.root.children) == 1
        tile = rend.root.children[0].children[0]
        assert (tile.x, tile.y) == (lock.Lock.MARGIN, lock.Lock.MARGIN)
        assert seen["dim"] is True
        assert seen["pad"] == renderer.DESKTOP
        assert "tier" not in seen
        locked.show()
        assert len(rend.root.children) == 1
        locked.hide()
        assert rend.root.children == []
    finally:
        (
            renderer.displayio,
            renderer._palette,
            widgets.displayio,
            widgets._fonts,
            widgets.Label,
        ) = saved


def main():
    tests = [
        test_lock_chord_decode_whole_and_split,
        test_existing_key_decode_and_escape_split_survive,
        test_key_decoder_can_reuse_caller_output_buffer,
        test_ctrl_c_is_a_raw_key_not_a_wm_exit,
        test_locked_input_gate_only_accepts_unlock_chord,
        test_wake_while_locked_pulses_backlight_and_refades,
        test_backlight_fades_after_lit_polls_and_restores_saved_level,
        test_lock_overlay_is_dim_normal_text_with_corner_margin,
    ]
    failed = 0
    for test in tests:
        try:
            test()
        except Exception as exc:
            failed += 1
            print("FAIL %s [%s]: %s" % (test.__name__, type(exc).__name__, exc))
        else:
            print("PASS %s" % test.__name__)
    print("%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
