"""Host tests for mono (1bpp) mode: kit remap, px/sprite API, previewless overview."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bwm import core, renderer, widgets

from test_renderer_takeover import bitmap_renderer, restore_bitmap_renderer


def _mono_renderer():
    saved_mono = (renderer._mono, widgets._mono, renderer._palette)
    renderer.set_mono(True)
    rend, saved = bitmap_renderer()
    return rend, saved, saved_mono


def _restore(rend, saved, saved_mono):
    try:
        rend.shutdown()
    except Exception:
        pass
    restore_bitmap_renderer(saved)
    renderer._mono, widgets._mono, renderer._palette = saved_mono


def test_mono_canvas_is_one_bit_and_remaps():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        assert canvas.bitmap.value_count == 2
        canvas.fill(widgets.PAL_FG)
        assert canvas.bitmap[0, 0] == 1  # light slot collapses to 1
        canvas.fill(widgets.PAL_BG)
        assert canvas.bitmap[0, 0] == 0  # background slot collapses to 0
        canvas.rect(2, 2, 3, 3, widgets.PAL_ACCENT)
        assert canvas.bitmap[3, 3] == 1
        assert canvas.bitmap[1, 1] == 0
        canvas.px(0, 0, widgets.PAL_FG)
        assert canvas.px_read(0, 0) == 1
        assert canvas.px_read(-1, 0) is None
        assert canvas.px_read(canvas.width, 0) is None
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_sprite_blits_colors_bg_and_transparency():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        canvas.fill(widgets.PAL_BG)  # all 0
        # 2x2 sprite: values 1, 0 (transparent), 2, 3
        data = bytes([(1 << 6) | (0 << 4) | (2 << 2) | 3])
        sprite = (2, 2, data * 2)
        canvas.sprite(0, 0, sprite, (widgets.PAL_FG, widgets.PAL_ACCENT), bg=None)
        assert canvas.bitmap[0, 0] == 1  # v1 -> PAL_FG -> 1
        assert canvas.bitmap[1, 0] == 0  # v0 transparent: fill shows through
        assert canvas.bitmap[0, 1] == 1  # v2 -> PAL_ACCENT -> 1
        assert canvas.bitmap[1, 1] == 0  # v3 beyond colors: skipped, fill shows
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_sprite_opaque_bg_paints_transparent_pixels():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        canvas.fill(widgets.PAL_FG)  # all 1
        data = bytes([(1 << 6) | (0 << 4)])
        sprite = (2, 1, data)
        canvas.sprite(0, 0, sprite, (widgets.PAL_DESKTOP,), bg=widgets.PAL_BG)
        assert canvas.bitmap[0, 0] == 0  # v1 -> PAL_DESKTOP -> dark
        assert canvas.bitmap[1, 0] == 0  # v0 -> bg PAL_BG -> dark (opaque)
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_sprite_scale_samples_nearest_neighbor():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        canvas.fill(widgets.PAL_BG)
        # 2x2 sprite: values 1, 0 (transparent), 2, 3
        data = bytes([(1 << 6) | (0 << 4) | (2 << 2) | 3])
        sprite = (2, 2, data * 2)
        # scale 4 upsamples 2x2 -> 4x4; every dst pixel samples src (i*2//4)
        canvas.sprite(0, 0, sprite, (widgets.PAL_FG, widgets.PAL_ACCENT), scale=4)
        assert canvas.bitmap[0, 0] == 1  # v1
        assert canvas.bitmap[1, 0] == 1  # same src px as (0,0)
        assert canvas.bitmap[2, 0] == 0  # v0 transparent
        assert canvas.bitmap[3, 0] == 0
        assert canvas.bitmap[0, 2] == 1  # v2 -> PAL_ACCENT -> 1 in mono
        assert canvas.bitmap[2, 2] == 0  # v3 beyond colors: skipped
        # scale equal to the source edge is the identity
        canvas.fill(widgets.PAL_BG)
        canvas.sprite(0, 0, sprite, (widgets.PAL_FG, widgets.PAL_ACCENT), scale=2)
        assert canvas.bitmap[0, 0] == 1 and canvas.bitmap[1, 0] == 0
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_list_selection_inverts_the_row():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        canvas.fill(widgets.PAL_BG)
        listing = widgets.ListView(canvas, 0, 0, 40, 20, ["aaa", "bbb"])
        listing.selected = 1
        ry = listing.y + (1 - listing.top) * listing.row_h
        assert canvas.bitmap[38, ry + 1] == 1  # selected row fills light
        assert canvas.bitmap[38, 1] == 0  # unselected row stays dark
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_overview_shows_surface_without_preview():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        rend.present(win, overview=True)
        assert rend.surface is None  # the focused app is invisible here
        assert win._preview is None  # mono never allocates a preview
        assert rend._label_tile is not None  # the app name labels overview
        rend.present(win, overview=False)
        assert rend.surface.bitmap is win.bitmap  # back to 1:1 in normal mode
        assert rend._label_tile is None  # the label is overview-only
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_scrollbar_outline_stays_visible():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        canvas.fill(widgets.PAL_BG)
        bar = widgets.Scrollbar(canvas, 10, 10, 5, 40)
        bar.update(5, 5, 0)  # every row visible: no thumb at all
        vals = set(canvas.bitmap[10 + x, 10 + y] for x in range(5) for y in range(40))
        assert 1 in vals  # the outline keeps the track visible in mono
        bar.update(10, 5, 0)
        assert canvas.bitmap[12, 10 + 1] == 1  # thumb pixels are light
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_softkey_focus_fills_like_run_key():
    rend, saved, saved_mono = _mono_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        canvas = win.content
        canvas.fill(widgets.PAL_BG)
        keys = (("RUN", 40), ("BACK", 40))
        # no focus: both keys dark
        widgets.SoftkeyRow(canvas, 0, 0, 160, keys, focus=-1)
        assert canvas.bitmap[0, 0] == 0 and canvas.bitmap[42, 0] == 0
        # focused BACK fills, RUN stays dark
        canvas.fill(widgets.PAL_BG)
        widgets.SoftkeyRow(canvas, 0, 0, 160, keys, focus=1)
        assert canvas.bitmap[42, 0] == 1 and canvas.bitmap[0, 0] == 0
        # focused RUN fills, BACK returns to dark (old fill fully cleared)
        canvas.fill(widgets.PAL_BG)
        widgets.SoftkeyRow(canvas, 0, 0, 160, keys, focus=0)
        assert canvas.bitmap[0, 0] == 1 and canvas.bitmap[20, 1] == 1
        assert canvas.bitmap[42, 0] == 0
    finally:
        _restore(rend, saved, saved_mono)


def test_mono_palette_has_two_entries():
    rend, saved, saved_mono = _mono_renderer()
    try:
        assert len(rend.palette) == 2
        assert rend.palette[0] == renderer._COLORS[renderer.DESKTOP]  # slate back
        assert rend.palette[1] == 0xFD8B3D  # the launcher accent's orange
    finally:
        _restore(rend, saved, saved_mono)


def test_eight_bit_default_stays_256():
    rend, saved = bitmap_renderer()
    try:
        assert renderer.mono() is False
        win = core.Window("A")
        rend.add_window(win)
        assert win.content.bitmap.value_count == 256
        rend.present(win, overview=True)
        assert win._preview is not None  # 8-bit keeps the preview path
    finally:
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_set_mono_forces_the_decision():
    saved = (renderer._mono, widgets._mono, renderer._palette)
    try:
        renderer.set_mono(True)
        assert renderer.mono() is True
        assert widgets.mono() is True
        renderer.set_mono(False)
        assert renderer.mono() is False
        assert widgets.mono() is False
    finally:
        renderer._mono, widgets._mono, renderer._palette = saved


TESTS = [
    test_mono_canvas_is_one_bit_and_remaps,
    test_mono_sprite_blits_colors_bg_and_transparency,
    test_mono_sprite_opaque_bg_paints_transparent_pixels,
    test_mono_sprite_scale_samples_nearest_neighbor,
    test_mono_list_selection_inverts_the_row,
    test_mono_overview_shows_surface_without_preview,
    test_mono_scrollbar_outline_stays_visible,
    test_mono_softkey_focus_fills_like_run_key,
    test_mono_palette_has_two_entries,
    test_eight_bit_default_stays_256,
    test_set_mono_forces_the_decision,
]

if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        try:
            t()
            print("PASS " + t.__name__)
        except Exception as err:
            failed += 1
            print("FAIL " + t.__name__ + " [" + type(err).__name__ + "]: " + str(err))
    print(str(len(TESTS) - failed) + "/" + str(len(TESTS)) + " passed")
    sys.exit(1 if failed else 0)
