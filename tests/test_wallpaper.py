"""Host tests for the BWM wallpaper surface and Window.wallpaper helpers."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bwm import core, renderer, widgets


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

    def __len__(self):
        return len(self.children)

    def pop(self, index=None):
        if index is None:
            self.children.pop()
        else:
            self.children.pop(index)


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


def test_wallpaper_defaults_to_flat_desktop_gray_below_the_bar():
    saved = (renderer.displayio, getattr(widgets, "displayio", None), renderer._wallpaper)
    renderer.displayio = BitmapShim
    widgets.displayio = BitmapShim
    try:
        rend = renderer.Renderer(320, 240)
        rend._build()
        wall = renderer.wallpaper()
        assert wall is not None
        assert (wall.width, wall.height) == (320, 240 - renderer._BAR_H)
        # every pixel is the desktop palette slot: flat gray, unchanged look
        assert wall.bitmap[0, 0] == renderer.DESKTOP
        assert wall.bitmap[319, 229] == renderer.DESKTOP
        # the wallpaper TileGrid is the desktop group's first (bottom) child
        tile = rend.desktop.children[0]
        assert (tile.x, tile.y) == (0, 0)
        assert tile.bitmap.width == 320
    finally:
        renderer.displayio, widgets.displayio, renderer._wallpaper = saved


def test_wallpaper_changed_invalidates_and_window_helpers_see_it():
    saved = (renderer.displayio, getattr(widgets, "displayio", None), renderer._wallpaper)
    renderer.displayio = BitmapShim
    widgets.displayio = BitmapShim
    try:
        rend = renderer.Renderer(320, 240)
        rend._build()
        before = renderer._wallpaper_revision
        renderer.wallpaper_changed()
        assert renderer._wallpaper_revision == before + 1

        win = core.Window()
        canvas = win.wallpaper()
        assert canvas is renderer.wallpaper()
        before = renderer._wallpaper_revision
        win.wallpaper_changed()
        assert renderer._wallpaper_revision == before + 1

        # drawing into the wallpaper bitmap bumps its own revision too
        before = canvas.revision
        canvas.rect(10, 10, 4, 4, renderer.ACCENT)
        assert canvas.revision == before + 1
    finally:
        renderer.displayio, widgets.displayio, renderer._wallpaper = saved


def test_wallpaper_absent_before_build_and_cleared_on_shutdown():
    saved = (renderer.displayio, getattr(widgets, "displayio", None), renderer._wallpaper)
    renderer.displayio = BitmapShim
    widgets.displayio = BitmapShim
    try:
        renderer._set_wallpaper(None)
        assert renderer.wallpaper() is None
        assert core.Window().wallpaper() is None

        rend = renderer.Renderer(320, 240)
        rend._build()
        assert renderer.wallpaper() is not None
        rend.shutdown()
        assert renderer.wallpaper() is None
    finally:
        renderer.displayio, widgets.displayio, renderer._wallpaper = saved


def main():
    tests = [
        test_wallpaper_defaults_to_flat_desktop_gray_below_the_bar,
        test_wallpaper_changed_invalidates_and_window_helpers_see_it,
        test_wallpaper_absent_before_build_and_cleared_on_shutdown,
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
    print("%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
