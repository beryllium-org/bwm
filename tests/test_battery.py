"""Host tests for the battery readout: taskbar rendering and dash parsing.

bar() draws the percentage bottom-right only when the WM hands it a valid
0..100 reading; the System Status dash reads the same mkbat device
tdeckVT caches (`be.devices["bat"][0].percentage`) -- that device has no
`status` attribute, so an optional-attribute read must still return the
line with the percentage.
"""

import os
import sys
import types

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from bwm import core  # noqa: E402
from tests.test_renderer_takeover import (  # noqa: E402
    bitmap_renderer,
    restore_bitmap_renderer,
)


def test_bar_draws_battery_when_valid():
    rend, saved = bitmap_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        rend.present(win, overview=True)
        rend.bar(["A"], 0, show=True)
        assert len(rend.bargroup) == 1
        without = bytes(rend._bar_canvas.bitmap.data)
        rend.bar(["A"], 0, show=True, battery=87)
        with_bat = bytes(rend._bar_canvas.bitmap.data)
        assert without != with_bat
        # battery lives in the cache key: same args, new value redraws
        rend.bar(["A"], 0, show=True, battery=42)
        assert bytes(rend._bar_canvas.bitmap.data) != with_bat
        assert bytes(rend._bar_canvas.bitmap.data) != without
        # invalid readings draw nothing: back to the bare bar
        for bad in (None, -1, 101, "x", True):
            rend.bar(["A"], 0, show=True, battery=bad)
        assert bytes(rend._bar_canvas.bitmap.data) == without
    finally:
        rend.shutdown()
        restore_bitmap_renderer(saved)


def test_bar_battery_text_is_right_aligned_micro():
    rend, saved = bitmap_renderer()
    try:
        win = core.Window("A")
        rend.add_window(win)
        rend.present(win, overview=True)
        rend.bar(["A"], 0, show=True, battery=100)
        data = rend._bar_canvas.bitmap.data
        bar_w = rend.width
        # micro font advance is 4px: "100%" is 16px wide + 2px right margin.
        # Count ink pixels only: the Label pad rect fills with PAL_BAR (5),
        # the dim ink is PAL_DIM (4).
        ink = []
        for x in range(bar_w - 20, bar_w):
            for y in range(2, 7):
                v = data[y * bar_w + x]
                if v not in (0, 5):
                    ink.append(x)
        assert ink
        assert min(ink) >= bar_w - 18  # starts at width - 16 - 2
        assert min(ink) < bar_w - 10  # and is tight to the right edge
    finally:
        rend.shutdown()
        restore_bitmap_renderer(saved)


class _StubBat:
    def __init__(self, pct):
        self._pct = pct

    @property
    def percentage(self):
        return self._pct


def _exec_dash(bat=None):
    ns = {
        "rename_process": lambda name: None,
        "gc": types.SimpleNamespace(mem_free=lambda: 1024),
        "be": types.SimpleNamespace(
            devices={} if bat is None else {"bat": [bat]},
            api=types.SimpleNamespace(xarg=lambda: {}, setvar=lambda *a: None),
        ),
    }

    def vr(key, val="__unset__"):
        if val != "__unset__":
            ns[key] = val
            return None
        if key not in ns:
            raise KeyError(key)  # be's vr() is pv[pid][key]: unset raises
        return ns[key]

    ns["vr"] = vr
    with open(os.path.join(REPO, "apps", "bwm_dash.py")) as fh:
        exec(  # noqa: S102 - apps are exec'd by BWM the same way
            fh.read(), ns, ns
        )
    return ns["_battery"]()


def test_dash_reads_percentage_without_status():
    # mkbat's battery class has no `status`; the read must still succeed
    assert _exec_dash(_StubBat(76)) == "Battery 76%"
    assert _exec_dash(_StubBat(0)) == "Battery 0%"


def test_dash_battery_falls_back_when_device_missing():
    assert _exec_dash() == "Battery n/a"


def test_bwm_polls_battery_for_the_bar():
    # files/bwm.py must poll and forward bstat["val"] to rend.bar inside
    # main(); check the wiring textually (the pump guard also checks the
    # no-module-level-defs shape).
    with open(os.path.join(REPO, "files", "bwm.py")) as fh:
        src = fh.read()
    assert 'battery=bstat["val"]' in src
    assert "poll_battery()" in src
    assert 'be.devices["bat"][0]' in src


def main():
    tests = [
        test_bar_draws_battery_when_valid,
        test_bar_battery_text_is_right_aligned_micro,
        test_dash_reads_percentage_without_status,
        test_dash_battery_falls_back_when_device_missing,
        test_bwm_polls_battery_for_the_bar,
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
