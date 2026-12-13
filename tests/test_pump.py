"""Host tests for the bwm.py main loop's ^Q close gating.

Decode coverage lives in tests/test_lock.py (bwm.lock.Keys is the single
decoder since the Pump hoist was reverted: fpexec exec's scripts with
split globals/locals, so module-level definitions are invisible to
functions defined in the same script).
"""

import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from bwm import core


def load_nested(name, namespace):
    """Execute one real main() helper with a controlled WM environment."""
    with open(os.path.join(REPO, "files", "bwm.py")) as source:
        tree = ast.parse(source.read())
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef))
    fn = next(
        node
        for node in main.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name
    )
    module = ast.Module(body=[fn], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "bwm.py", "exec"), namespace, namespace)
    return namespace[name]


def test_quit_gated_before_overview_in_main_loop():
    """^Q must be handled ahead of the overview branch so it works in every mode."""
    with open(os.path.join(REPO, "files", "bwm.py")) as source:
        text = source.read()
    loop = text[text.index("for event in pump.read():") :]
    quit_at = loop.index('kind == "quit"')
    overview_at = loop.index("desk.mode == core.OVERVIEW")
    assert quit_at < overview_at


def test_quit_detaches_window_immediately_and_defers_only_reap():
    class App:
        def __init__(self):
            self.grace = 0
            self.reaps = 0

        def reap(self):
            self.reaps += 1

    class Renderer:
        def __init__(self):
            self.drops = []

        def drop_window(self, window):
            self.drops.append(window)

    window = core.Window("A")
    window.app = App()
    window._events.append("ok")
    desk = core.Desk()
    desk.spawn(window)
    rend = Renderer()
    dying = []
    layouts = []
    ns = {
        "window": window,
        "desk": desk,
        "rend": rend,
        "dying": dying,
        "layout": lambda: layouts.append(True),
        "state": {"exit": False},
    }
    quit_request = load_nested("quit_request", ns)
    quit_request(window)
    assert window.quit is True
    assert window._events == []
    assert window not in desk.windows  # no longer ticked or input-addressable
    assert dying == [window]
    assert rend.drops == [window]  # surface disappears now
    assert layouts == [True]
    assert window.app.grace == 45
    assert window.app.reaps == 0  # process cleanup alone waits for grace
    quit_request(window)
    assert dying == [window]  # repeated chords do not duplicate the reap entry


def test_deferred_reap_keeps_user_chosen_mode():
    """The grace reap must not re-enter overview after the user left it.

    quit_request detaches the window and leaves immediately; the reap runs
    ~1.5 s later, after the user may have gone fullscreen via ^P or a tap.
    close_window must not force desk.leave() for an already-detached window
    or the desk snaps back into overview (the $+Q repro).
    """

    class App:
        def __init__(self):
            self.grace = 0
            self.reaps = 0

        def reap(self):
            self.reaps += 1

    class Renderer:
        def __init__(self):
            self.drops = []

        def drop_window(self, window):
            self.drops.append(window)

    import gc as _gc

    rend = Renderer()
    dying = []
    layouts = []
    ns = {
        "rend": rend,
        "dying": dying,
        "layout": lambda: layouts.append(True),
        "state": {"exit": False},
        "gc": _gc,
    }
    close_window = load_nested("close_window", ns)

    # deferred-reap path: user picked a mode (either ^P or tap-accept) while
    # the grace ran; the reap must leave that mode untouched.
    chosen = core.Window("A")
    chosen_app = App()
    chosen.app = chosen_app
    desk = core.Desk()
    desk.spawn(chosen)
    ns["desk"] = desk
    quit_request = load_nested("quit_request", ns)
    quit_request(chosen)
    assert desk.mode == core.OVERVIEW  # the one, immediate leave
    desk.toggle()  # user exits overview: ^P chord or tap-accept path
    assert desk.mode == core.FULLSCREEN
    close_window(chosen)  # grace expired: reap only
    assert desk.mode == core.FULLSCREEN  # chosen mode sticks
    assert chosen_app.reaps == 1 and dying == []
    assert rend.drops == [chosen, chosen]  # quit_request drop + reap drop

    # live-close path: a window that never went through quit_request
    # (crash, self-exit) still returns the desk to overview.
    crashed = core.Window("B")
    crashed.app = App()
    desk.spawn(crashed)
    close_window(crashed)
    assert desk.mode == core.OVERVIEW
    assert desk.windows == [] and dying == []


def test_quit_stops_tick_delivery():
    class App:
        def __init__(self):
            self.ticks = 0

        def tick(self, window):
            self.ticks += 1

    window = core.Window("A")
    window.app = App()
    window.quit = True
    ns = {
        "core": core,
        "apply_scheme": lambda w: None,
        "app_crashed": lambda w, err: None,
    }
    tick_window = load_nested("tick_window", ns)
    tick_window(window)
    assert window.app.ticks == 0


def test_no_module_level_cross_referenced_definitions():
    """fpexec splits globals/locals: every def/class must live inside main()."""
    with open(os.path.join(REPO, "files", "bwm.py")) as source:
        for line in source:
            if line[0] in (" ", "\t", "") or not line.strip():
                continue
            stripped = line.strip()
            if stripped.startswith("def ") or stripped.startswith("class "):
                if stripped.startswith("def main"):
                    continue  # the entry point itself
                raise AssertionError("module-level def/class: " + stripped)


def main():
    tests = [
        test_quit_gated_before_overview_in_main_loop,
        test_quit_detaches_window_immediately_and_defers_only_reap,
        test_deferred_reap_keeps_user_chosen_mode,
        test_quit_stops_tick_delivery,
        test_no_module_level_cross_referenced_definitions,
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
