"""Host tests for the launcher: scan, decorated build, paging, rescan."""

import io
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bwm import core


FILES = """[Desktop Entry]
Type=Application
Name=Files
Exec=bwm_files
Icon=folder
X-BWM-Input=directional+ok
Categories=System;FileManager
"""
TERMINAL = """[Desktop Entry]
Type=Application
Name=Terminal
Exec=other_kbd
X-BWM-Input=keyboard
"""
DASHBOARD = """[Desktop Entry]
Type=Application
Name=System Status
Exec=bwm_dash
X-BWM-Input=directional+ok
"""


class _Open:
    def __init__(self, text):
        self.text = text
        self.handle = None

    def __enter__(self):
        self.handle = io.StringIO(self.text)
        return self.handle

    def __exit__(self, *args):
        self.handle.close()


class _FS:
    def __init__(self, files):
        self.files = dict(files)
        self.reads = []

    def listdir(self, path):
        assert path == "/etc/share/applications"
        return [
            [name, "f", [7, 7, 7], len(text), None, "root", "root"]
            for name, text in self.files.items()
        ]

    def open(self, path, mode="r"):
        self.reads.append((path, mode))
        name = path.rsplit("/", 1)[-1]
        return _Open(self.files[name])


class _FakeBitmap:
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


class _Shim:
    Bitmap = _FakeBitmap


class _BitmapTools:
    @staticmethod
    def fill_region(bmp, x1, y1, x2, y2, value):
        for y in range(y1, y2):
            for x in range(x1, x2):
                bmp[x, y] = value


def _vr_factory(state):
    def vr(key, value=...):
        if value is ...:
            return state[key]
        state[key] = value

    return vr


def _load(files):
    fs = _FS(files)
    state = {}

    class API:
        def xarg(self):
            return {}

        def setvar(self, key, value):
            pass

    api = API()
    api.fs = fs
    be_module = types.ModuleType("be")
    be_module.be = types.SimpleNamespace(api=api)
    be_module.vr = _vr_factory(state)
    be_module.rename_process = lambda name: None
    previous = sys.modules.get("be")
    sys.modules["be"] = be_module
    # fpexec inherits be's globals; mirror that instead of importing be
    ns = {
        "__name__": "bwm_launcher_test",
        "be": be_module.be,
        "vr": be_module.vr,
        "rename_process": be_module.rename_process,
    }
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "apps",
        "bwm_launcher.py",
    )
    try:
        with open(path) as source:
            code = source.read()
        exec(compile(code, path, "exec"), ns, ns)
    finally:
        if previous is None:
            sys.modules.pop("be", None)
        else:
            sys.modules["be"] = previous
    return ns, fs, state


def _canvas_window(ns):
    """A window with a real kit canvas so the decorated build runs."""
    saved = sys.modules.get("displayio")
    sys.modules["displayio"] = _Shim()
    try:
        from bwm import widgets

        win = core.Window("Apps")
        win.content = widgets.Canvas(320, 240)
        win.w = 320
        win.h = 240
        ns["setup"](win)
        return win, widgets
    finally:
        if saved is None:
            sys.modules.pop("displayio", None)
        else:
            sys.modules["displayio"] = saved


def test_scan_reads_seven_field_entries_and_application_type():
    ns, fs, state = _load(
        {
            "files.desktop": FILES,
            "terminal.desktop": TERMINAL,
            "dashboard.desktop": DASHBOARD,
        }
    )
    entries = ns["scan"]()
    assert [entry["name"] for entry in entries] == [
        "Files",
        "System Status",
        "Terminal",
    ]
    assert entries[0] == {
        "name": "Files",
        "exec": "bwm_files",
        "icon": "folder",
        "scheme": "directional+ok",
    }
    assert ("/etc/share/applications/files.desktop", "r") in fs.reads


def test_empty_placeholder_is_inert_and_back_rescans():
    ns, fs, state = _load({})
    win = core.Window("Apps")
    ns["setup"](win)
    assert win.controls[0].items == ["(no apps)"]
    win._events.append("ok")
    win.dispatch()
    assert win.requests == []

    fs.files["files.desktop"] = FILES
    win.controls[0].handle("back")
    assert state["launcher.rescan"] is True
    ns["tick"](win)
    assert state["launcher.rescan"] is False
    assert win.controls[0].items == ["Files"]
    assert state["launcher.entries"][0]["exec"] == "bwm_files"


def test_decorated_build_list_selection_and_launch():
    ns, fs, state = _load(
        {
            "files.desktop": FILES,
            "terminal.desktop": TERMINAL,
            "dashboard.desktop": DASHBOARD,
        }
    )
    win, widgets = _canvas_window(ns)
    view = state["launcher.view"]
    assert view is not None and view.stripe and view.accent
    assert view.items[0][0] == "Files"
    assert view.items[2][1] == "kbd"
    assert state["launcher.scroll"]._state == (3, view.visible, 0)

    menu = state["launcher.menu"]
    win._events.append("down")
    win.dispatch(on_event=lambda action: ns["_on_event"](win, action))
    assert menu.selected == 1 and view.top == 0
    assert state["launcher.scroll"]._state == (3, view.visible, 0)

    win._events.append("ok")
    win.dispatch(on_event=lambda action: ns["_on_event"](win, action))
    assert win.requests == ["bwm_dash"]


def test_left_right_move_softkey_focus_and_fire():
    ns, fs, state = _load(
        {
            "app%d.desktop" % i: DASHBOARD.replace("Dashboard", "App%d" % i)
            for i in range(30)
        }
    )
    win, widgets = _canvas_window(ns)
    menu = state["launcher.menu"]
    view = state["launcher.view"]

    def dispatch():
        win.dispatch(on_event=lambda a: ns["_on_event"](win, a))
        ns["_sync_scroll"](win)

    assert menu.soft == 0  # starts focused on RUN
    win._events.append("right")
    dispatch()
    assert menu.soft == 1  # PAGE focused
    win._events.append("ok")  # PAGE fires: one page down
    dispatch()
    assert menu.selected == min(2 * view.visible - 1, 29)
    assert menu.soft == 1
    win._events.append("left")
    dispatch()
    assert menu.soft == 0
    win._events.append("ok")  # RUN fires the selected row
    dispatch()
    assert win.requests == ["bwm_dash"]
    win._events.append("right")
    win._events.append("right")
    dispatch()
    assert menu.soft == 2
    win._events.append("ok")  # BACK rescans
    dispatch()
    assert state["launcher.rescan"] is True


def test_qe_pages_jump_full_pages():
    ns, fs, state = _load(
        {
            "app%d.desktop" % i: DASHBOARD.replace("Dashboard", "App%d" % i)
            for i in range(30)
        }
    )
    win, widgets = _canvas_window(ns)
    menu = state["launcher.menu"]
    view = state["launcher.view"]
    visible = view.visible

    def dispatch():
        win.dispatch(on_event=lambda a: ns["_on_event"](win, a))
        ns["_sync_scroll"](win)

    win._events.append("pgdn")
    dispatch()
    assert menu.selected == min(2 * visible - 1, 29)
    assert state["launcher.scroll"]._state == (30, visible, view.top)

    win._events.append("pgup")
    dispatch()
    assert menu.selected == 0 and view.top == 0

    for _ in range(10):
        win._events.append("pgdn")
    dispatch()
    assert menu.selected == 29 and state["launcher.scroll"]._state[2] == view.top


def test_decorated_empty_state_keeps_inert_placeholder():
    ns, fs, state = _load({})
    win, widgets = _canvas_window(ns)
    assert state["launcher.view"] is None
    assert win.controls[0].items == ["(no apps)"]
    win._events.append("ok")
    win.dispatch(on_event=lambda action: ns["_on_event"](win, action))
    assert win.requests == []


def test_menu_jump_clamps_into_range():
    menu = core.Menu(["a", "b", "c"])
    assert menu.jump(9) == 2
    assert menu.jump(-3) == 0
    empty = core.Menu()
    assert empty.jump(4) == 0


HELP = """[Desktop Entry]
Type=Application
Name=Help
Exec=bwm_help
X-BWM-Input=directional+ok
"""

GENERIC = """[Desktop Entry]
Type=Application
Name=%s
Exec=other_app
X-BWM-Input=directional+ok
"""

STATUS = """[Desktop Entry]
Type=Application
Name=System Status
Exec=bwm_dash
X-BWM-Input=directional+ok
"""

SETTINGS = """[Desktop Entry]
Type=Application
Name=System Settings
Exec=bwm_settings
X-BWM-Input=directional+ok
"""


def test_scan_orders_priority_first_then_alphabetical():
    ns, fs, state = _load(
        {
            "zeta.desktop": GENERIC % "Zeta",
            "help.desktop": HELP,
            "alpha.desktop": GENERIC % "Alpha",
            "files.desktop": FILES,
            "terminal.desktop": TERMINAL,
            "status.desktop": STATUS,
            "settings.desktop": SETTINGS,
        }
    )
    entries = ns["scan"]()
    assert [entry["name"] for entry in entries] == [
        "Files",
        "Help",
        "System Settings",
        "System Status",
        "Alpha",
        "Terminal",
        "Zeta",
    ]


def test_count_note_says_total_and_title_names_launcher():
    ns, fs, state = _load({})
    assert ns["_count_note"](0) == "0 total"
    assert ns["_count_note"](1) == "1 total"
    assert ns["_count_note"](12) == "12 total"
    win = core.Window("Apps")
    ns["setup"](win)
    assert win.title == "Application Launcher"


def test_selection_strip_never_enters_scrollbar_gutter():
    ns, fs, state = _load(
        {
            "app%d.desktop" % i: DASHBOARD.replace("System Status", "App%d" % i)
            for i in range(30)
        }
    )
    from bwm import widgets

    class DeviceFont(widgets.MicroFont):
        def get_bounding_box(self):
            return (6, 14)

    saved_fonts, saved_tools = widgets._fonts, widgets.bitmaptools
    widgets._fonts = {2: DeviceFont()}
    widgets.bitmaptools = _BitmapTools()
    try:
        win, widgets = _canvas_window(ns)
        view = state["launcher.view"]
        bar = state["launcher.scroll"]
        assert view.x + view.w == 312 and bar.x == 313 and bar.x + bar.w == 318

        def gutter_errors():
            view = state["launcher.view"]
            bar = state["launcher.scroll"]
            total, vis, top = bar._state
            if total and vis and vis < total:
                thumb = max(2, bar.h * vis // total)
                off = (bar.h - thumb) * top // max(1, total - vis)
                lo, hi = bar.y + off, bar.y + off + thumb
            else:
                lo, hi = 0, -1
            bmp = win.content.bitmap
            errors = []
            for y in range(view.y, win.h):
                for x in range(view.x + view.w, win.w):
                    in_thumb = bar.x <= x < bar.x + bar.w and lo <= y < hi
                    in_track = (
                        bar.x <= x < bar.x + bar.w and bar.y <= y < bar.y + bar.h
                    )
                    expected = widgets.PAL_BG
                    if in_track:
                        expected = widgets.PAL_BAR
                    if in_thumb:
                        expected = widgets.PAL_ACCENT
                    if bmp[x, y] != expected:
                        errors.append((x, y, bmp[x, y], expected))
            return errors

        assert not gutter_errors(), gutter_errors()
        actions = ("down", "down", "up")
        actions += ("down",) * (view.visible + 1)
        actions += ("right", "right", "left", "up", "left")
        for act in actions:
            win._events.append(act)
            win.dispatch(on_event=lambda a: ns["_on_event"](win, a))
            ns["_sync_scroll"](win)
            assert gutter_errors() == [], act

        fs.files["extra.desktop"] = DASHBOARD.replace("System Status", "Extra")
        state["launcher.menu"].handle("back")
        ns["tick"](win)
        ns["_sync_scroll"](win)
        assert gutter_errors() == []

        ns["_build"](win)
        assert gutter_errors() == []
    finally:
        widgets._fonts = saved_fonts
        widgets.bitmaptools = saved_tools


def test_canvas_clip_bounds_every_rect_and_text_draw():
    from bwm import widgets

    saved_tools = widgets.bitmaptools
    sys_modules_displayio = sys.modules.get("displayio")
    sys.modules["displayio"] = _Shim()
    try:
        widgets.bitmaptools = _BitmapTools()
        canvas = widgets.Canvas(40, 20)
        canvas.set_clip(5, 5, 10, 8)
        canvas.rect(0, 0, 40, 20, widgets.PAL_ACCENT)
        widgets.Label(canvas, 0, 6, "wide text over the edge", tier="micro")
        canvas.clear_clip()
        for y in range(20):
            for x in range(40):
                inside = 5 <= x < 15 and 5 <= y < 13
                if not inside:
                    assert canvas.bitmap[x, y] == widgets.PAL_BG, (x, y)
    finally:
        widgets.bitmaptools = saved_tools
        if sys_modules_displayio is None:
            sys.modules.pop("displayio", None)
        else:
            sys.modules["displayio"] = sys_modules_displayio


def test_taps_hit_test_softkeys_and_rows():
    ns, fs, state = _load(
        {
            "files.desktop": FILES,
            "terminal.desktop": TERMINAL,
            "dashboard.desktop": DASHBOARD,
        }
    )
    win, widgets = _canvas_window(ns)
    menu = state["launcher.menu"]
    view = state["launcher.view"]
    h = win.h
    foot_y = h - 13

    def tap(x, y):
        win._events.append(("tap", x, y))
        win.dispatch(on_event=lambda a: ns["_on_event"](win, a))
        ns["_sync_scroll"](win)

    tap(10, view.y + (menu.selected + 1) * view.row_h)
    assert menu.selected == 1
    tap(10, view.y + menu.selected * view.row_h)
    assert win.requests == ["bwm_dash"]
    tap(10, foot_y)  # RUN third: fires the current selection
    assert win.requests == ["bwm_dash", "bwm_dash"]
    del win.requests[:]
    tap(win.w // 2, foot_y)  # PAGE third: one page down
    assert menu.selected == min(len(view.items) - 1, 2 * view.visible - 1)
    tap(win.w - 10, foot_y)  # BACK third: rescan rebuilds, selection resets
    assert state["launcher.rescan"] is True
    ns["tick"](win)
    menu = state["launcher.menu"]
    assert menu is not None and menu.selected == 0


def main():
    tests = [
        test_scan_reads_seven_field_entries_and_application_type,
        test_scan_orders_priority_first_then_alphabetical,
        test_count_note_says_total_and_title_names_launcher,
        test_selection_strip_never_enters_scrollbar_gutter,
        test_canvas_clip_bounds_every_rect_and_text_draw,
        test_empty_placeholder_is_inert_and_back_rescans,
        test_decorated_build_list_selection_and_launch,
        test_taps_hit_test_softkeys_and_rows,
        test_left_right_move_softkey_focus_and_fire,
        test_qe_pages_jump_full_pages,
        test_decorated_empty_state_keeps_inert_placeholder,
        test_menu_jump_clamps_into_range,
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
