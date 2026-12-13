"""Host tests for bwm.core: plain asserts, stdlib only, run directly."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bwm import core


def test_window_events_drain_fifo():
    w = core.Window("A")
    w._events.extend(["up", "down", "ok"])
    assert w.events() == ["up", "down", "ok"]
    assert w.events() == []


def test_empty_event_poll_reuses_window_queue():
    w = core.Window("A")
    first = w.events()
    assert first == []
    assert w.events() is first
    w.close()
    assert w.events() == []


def test_window_dispatch_feeds_controls_then_on_event():
    w = core.Window("A")
    seen = []
    picked = []
    w.menu(["a", "b"], on_ok=picked.append)
    w._events.extend(["down", "up", "ok", "mouse"])
    w.dispatch(on_event=seen.append)
    assert picked == ["a"]
    assert seen == ["mouse"]


def test_menu_callbacks_and_selection():
    m = core.Menu(["x", "y", "z"])
    log = []
    m.on_ok = log.append
    m.on_back = lambda: log.append("backed")
    m.down()
    m.down()
    m.down()  # clamped
    assert m.selected == 2
    m.handle("ok")
    assert log == ["z"]
    m.handle("up")
    assert m.selected == 1
    m.handle("back")
    assert log == ["z", "backed"]


def test_menu_left_right_page_and_softkey_focus():
    fired = []
    m = core.Menu(list(range(30)), on_ok=lambda i: fired.append(("ok", i)))
    assert m.handle("right") is True  # no softkeys: right pages down
    assert m.selected == 29
    m.handle("left")
    assert m.selected == 0

    soft = []
    m2 = core.Menu(
        ["a", "b"], on_ok=lambda i: fired.append(("ok", i)), softkeys=2,
        on_softkey=lambda which: soft.append(which),
    )
    assert m2.soft == 0  # focus starts on RUN, one right lands on BACK
    m2.handle("right")
    assert m2.soft == 1
    m2.handle("ok")  # fires the focused softkey, not the list row
    assert soft == [1] and fired == []
    m2.handle("left")
    assert m2.soft == 0
    m2.handle("ok")
    assert soft == [1, 0] and fired == []


def test_menu_set_clamps_selection():
    m = core.Menu(["a", "b", "c"])
    m.down()
    m.down()
    m.set(["a"])
    assert m.selected == 0


def test_window_launch_and_close():
    w = core.Window("A")
    w.launch("bwm_files")
    w.launch("")
    assert w.requests == ["bwm_files"]
    assert w.quit is False
    w.close()
    assert w.quit is True


def test_quit_window_drops_queued_input():
    w = core.Window("A")
    w._events.extend(["ok", "down"])
    seen = []
    w.close()
    assert w.events() == []
    w.dispatch(on_event=seen.append)
    assert seen == []
    assert w._events == []


def test_desk_spawn_close_focus():
    d = core.Desk()
    a, b, c = core.Window("A"), core.Window("B"), core.Window("C")
    d.spawn(a)
    d.spawn(b)
    d.spawn(c)
    assert d.focused() is c
    assert d.close(b) is b
    assert d.focused() is c
    assert d.close(c) is c
    assert d.focused() is a
    assert d.close(a) is a
    assert d.close() is None
    assert d.focus == -1


def test_desk_move_linear_clamped():
    d = core.Desk()
    wins = [core.Window(str(i)) for i in range(6)]
    for w in wins:
        d.spawn(w)
    d.focus = 0
    d.move(1)
    assert d.focus == 1
    d.move(-1)
    assert d.focus == 0
    d.move(-1)
    assert d.focus == 0
    d.move(5)
    assert d.focus == 5
    d.move(1)
    assert d.focus == 5
    d.move(-5)
    assert d.focus == 0


def test_desk_toggle_modes():
    d = core.Desk()
    assert d.mode == core.OVERVIEW
    d.toggle()
    assert d.mode == core.FULLSCREEN
    d.toggle()
    assert d.mode == core.OVERVIEW
    d.enter()
    assert d.mode == core.FULLSCREEN
    d.leave()
    assert d.mode == core.OVERVIEW


def test_window_changed_invalidates_direct_bitmap_drawing():
    w = core.Window("A")

    class Surface:
        def __init__(self):
            self.calls = 0

        def changed(self):
            self.calls += 1

    w.content = Surface()
    w.changed()
    w.changed()
    assert w.content.calls == 2


def test_label_and_menu_widgets_are_optional():
    """label()/menu() degrade to None widgets off-device but still work."""
    w = core.Window("A")
    lab = w.label("hi", dim=True)  # must accept the widget kwargs
    assert lab is None  # no displayio on host
    picked = []
    w.menu(["x"], on_ok=picked.append)
    w._events.append("ok")
    w.dispatch()
    assert picked == ["x"]


def test_widgets_stay_out_of_dispatch():
    """Widgets (like Label, no handle()) are kept out of the dispatch list."""
    w = core.Window("A")

    class FakeWidget:  # stands in for Label: drawable but no handle()
        released = 0

        def release(self):
            FakeWidget.released += 1

    fw = FakeWidget()
    w._keep(fw)
    seen = []
    w.menu(["a"], on_ok=seen.append)
    w._events.extend(["down", "ok", "mouse"])
    leftovers = []
    w.dispatch(on_event=leftovers.append)
    assert seen == ["a"]  # the menu still consumes input
    assert leftovers == ["mouse"]
    assert fw not in w.controls
    assert fw in w.widgets
    w.clear()
    assert FakeWidget.released == 1  # cleared widgets are still released
    assert w.widgets == [] and w.controls == []


def test_guarded_returns_exception_without_raising():
    def boom():
        raise ValueError("tick blew up")

    assert isinstance(core.guarded(boom), ValueError)
    assert core.guarded(lambda: None) is None


def test_crashing_app_removed_wm_keeps_running():
    """A raising tick is reported and its window removed; the desk survives."""
    d = core.Desk()
    a, b = core.Window("A"), core.Window("B")
    d.spawn(a)
    d.spawn(b)
    ticks = []
    reported = []

    def tick(w):
        ticks.append(w.title)
        if w.title == "A":
            raise RuntimeError("app blew up")

    for w in list(d.windows):
        err = core.guarded(lambda: tick(w))
        if err is not None:
            reported.append(w.title)
            d.close(w)  # what the WM does before reaping the app
    assert ticks == ["A", "B"]
    assert reported == ["A"]
    assert [x.title for x in d.windows] == ["B"]
    assert d.focused() is b


def test_app_globals_seeds_fpexec_base():
    """spawn() namespaces get fpexec's globals (be/vr/...) under a new name."""
    base = {"be": "BE", "vr": "VR", "time": "TIME", "__name__": "bwm"}
    ns = core.app_globals("bwm_testapp", base)
    assert ns["__name__"] == "bwm_testapp"
    assert ns["be"] == "BE" and ns["vr"] == "VR" and ns["time"] == "TIME"
    # the app's own namespace is a copy: app mutations must not leak back
    src = "be = 'mutated'\nMY = vr\n"
    exec(src, ns, ns)
    assert ns["MY"] == "VR"
    assert base["be"] == "BE" and "MY" not in base


def test_app_globals_visible_inside_app_functions():
    """Bare names resolve inside the app's defs, as under real fpexec."""
    base = {"be": object()}
    ns = core.app_globals("app", base)
    exec("def probe():\n    return be\n", ns, ns)
    assert ns["probe"]() is base["be"]


def test_overview_accepts_ok_alt_and_click():
    # Enter/Space are ok/alt across the selector mappings; click and tap too
    assert core.overview_accepts(("key", "return"))
    assert core.overview_accepts(("key", "space"))
    assert core.overview_accepts(("mouse", 0, 0, 1))
    assert core.overview_accepts(("touch", "tap"))
    # directions and anything else stay movement/dropped
    for ev in (
        ("key", "a"),
        ("key", "up"),
        ("key", "escape"),
        ("mouse", 4, 0, 0),
        ("touch", "swipe_left"),
        ("mode",),
        ("quit",),
    ):
        assert not core.overview_accepts(ev), ev


def main():
    tests = [
        test_window_events_drain_fifo,
        test_empty_event_poll_reuses_window_queue,
        test_window_dispatch_feeds_controls_then_on_event,
        test_menu_callbacks_and_selection,
        test_menu_set_clamps_selection,
        test_menu_left_right_page_and_softkey_focus,
        test_window_launch_and_close,
        test_quit_window_drops_queued_input,
        test_desk_spawn_close_focus,
        test_desk_move_linear_clamped,
        test_desk_toggle_modes,
        test_window_changed_invalidates_direct_bitmap_drawing,
        test_label_and_menu_widgets_are_optional,
        test_widgets_stay_out_of_dispatch,
        test_guarded_returns_exception_without_raising,
        test_crashing_app_removed_wm_keeps_running,
        test_app_globals_seeds_fpexec_base,
        test_app_globals_visible_inside_app_functions,
        test_overview_accepts_ok_alt_and_click,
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
