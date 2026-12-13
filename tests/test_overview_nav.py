"""Host tests for overview focus movement via touch swipes and trackball flicks.

The swipe mapping and the flick accumulator live inside bwm.py's main(), so
they are exercised by extracting the real source with ast (the same approach
tests/test_pump.py takes toward the loop).
"""

import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tree():
    with open(os.path.join(REPO, "files", "bwm.py")) as source:
        return ast.parse(source.read())


def _main(tree):
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            return node
    raise AssertionError("main() not found")


def test_swipes_map_onto_direction_key_semantics():
    """swipe up/right = next focus, swipe down/left = previous focus."""
    found = None
    for node in ast.walk(_main(_tree())):
        if isinstance(node, ast.Dict) and any(
            isinstance(k, ast.Constant) and k.value == "swipe_up" for k in node.keys
        ):
            found = node
    assert found is not None, "swipe mapping dict missing from the overview branch"
    mapping = {
        k.value: v.value
        for k, v in zip(found.keys, found.values)
        if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)
    }
    assert mapping == {
        "swipe_up": "down",
        "swipe_down": "up",
        "swipe_left": "right",
        "swipe_right": "left",
    }
    # and overview_move's own table turns those into +/-1 steps
    steps = None
    for node in ast.walk(_main(_tree())):
        if isinstance(node, ast.Dict) and any(
            isinstance(k, ast.Constant) and k.value == "up" for k in node.keys
        ):
            steps = {
                k.value: ast.literal_eval(v)
                for k, v in zip(node.keys, node.values)
                if isinstance(k, ast.Constant)
            }
    assert steps["up"] == -1 and steps["left"] == -1
    assert steps["down"] == 1 and steps["right"] == 1


class _Desk:
    def __init__(self, n):
        self.focus = 0
        self.n = n

    def move(self, delta):
        self.focus = max(0, min(self.n - 1, self.focus + delta))


def _flick_fn(moves):
    """Extract overview_flick from main() and run it against a fake desk."""
    for node in ast.walk(_main(_tree())):
        if isinstance(node, ast.FunctionDef) and node.name == "overview_flick":
            source = ast.get_source_segment(open(os.path.join(REPO, "files", "bwm.py")).read(), node)
            flick = [0.0, 0.0]
            desk = _Desk(8)

            def overview_move(name, desk=desk):
                step = {"up": -1, "left": -1, "down": 1, "right": 1}.get(name)
                if step is None:
                    return False
                before = desk.focus
                desk.move(step)
                if desk.focus != before:
                    moves.append(name)
                    return True
                moves.append(name)  # counted even when clamped at the edge
                return False

            ns = {"overview_move": overview_move, "flick": flick}
            exec(source, ns, ns)
            return ns["overview_flick"], desk
    raise AssertionError("overview_flick not found in main()")


def test_trackball_flick_accumulates_and_moves_focus():
    moves = []
    flick, desk = _flick_fn(moves)
    flick(0, 0)
    assert desk.focus == 0 and moves == []  # nothing: no travel
    flick(2, -2)
    assert desk.focus == 0 and moves == []  # still below the 3px step
    flick(2, 0)
    assert desk.focus == 1 and moves == ["right"]  # 4px right crossed once
    # carry survives across loops: another 2px moves again
    flick(2, 0)
    assert desk.focus == 2 and moves == ["right", "right"]
    # upward travel = previous focus
    flick(0, -8)
    assert desk.focus == 0 and moves[-1] == "up"


def test_trackball_flick_capped_per_loop_and_waits_while_locked():
    moves = []
    flick, desk = _flick_fn(moves)
    flick(0, 240)  # a huge flick still only steps the per-loop cap
    right_down = sum(1 for name in moves if name in ("right", "down"))
    assert right_down <= 6
    # locked gating: the wake branch sits ahead of the overview branch
    with open(os.path.join(REPO, "files", "bwm.py")) as source:
        text = source.read()
    loop = text[text.index("for event in pump.read():") :]
    gate = loop.index("if not locked.accepts(event):")
    wake = loop.index("locked.wake()")
    overview = loop.index("desk.mode == core.OVERVIEW")
    assert gate < wake < overview  # swipes never move focus while locked


def main():
    tests = [
        test_swipes_map_onto_direction_key_semantics,
        test_trackball_flick_accumulates_and_moves_focus,
        test_trackball_flick_capped_per_loop_and_waits_while_locked,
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
