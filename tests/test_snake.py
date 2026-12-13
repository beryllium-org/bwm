"""Host tests for the bwm_snake app: the twm port's rules, saves and menu.

apps/bwm_snake.py is a Be process script; it is exec'd here against stub
globals (rename_process/vr/be/time) so its pure logic runs on the host.
Window/menu behaviour comes from the real bwm.core (importable under
CPython); win.content stays None so drawing no-ops.
"""

import os
import sys
import types

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from bwm import core  # noqa: E402


class _StubFS:
    """be.api.fs stand-in: resolve passes through, open is a memory store."""

    def __init__(self):
        self.files = {}

    def resolve(self, path):
        return path

    class open:
        def __init__(self, fname, mod="r", ctx=None):
            self.fn = fname
            self.mod = mod
            self.fh = None

        def __enter__(self):
            store = _FS.files
            if "w" in self.mod or "a" in self.mod:
                self._ctx = _Writer(store, self.fn)
            else:
                raw = store.get(self.fn)
                self._ctx = None if raw is None else _Reader(raw)
            return self._ctx

        def __exit__(self, *args):
            if "w" in self.mod and self._ctx is not None:
                store = _FS.files
                store[self.fn] = "".join(self._ctx.parts)
            self._ctx = None


class _Reader:
    def __init__(self, raw):
        self.raw = raw

    def read(self):
        return self.raw


class _Writer:
    def __init__(self, store, fn):
        self.store = store
        self.fn = fn
        self.parts = []

    def write(self, text):
        self.parts.append(text)


_FS = _StubFS()


class _StubBe:
    def __init__(self):
        self.api = types.SimpleNamespace(
            fs=_FS,
            xarg=lambda: {},
            setvar=lambda *a: None,
            isdir=lambda path: 0,
            code_load=_code_load,
        )
        self.devices = {}


def _code_load(path):
    """Host stand-in: read the stage file straight from apps/."""
    with open(os.path.join(REPO, "apps", path.rsplit("/", 1)[-1])) as fh:
        return fh.read()


def _load_snake():
    ns = {
        "rename_process": lambda name: None,
        "be": _StubBe(),
        "time": types.SimpleNamespace(monotonic=lambda: _NOW[0]),
    }

    def vr(key, val="__unset__"):
        if val != "__unset__":
            _VARS[key] = val
            return None
        if key not in _VARS:
            raise KeyError(key)  # be's vr() is pv[pid][key]: unset raises
        return _VARS[key]

    ns["vr"] = vr
    with open(os.path.join(REPO, "apps", "bwm_snake.py")) as source:
        exec(compile(source.read(), "bwm_snake.py", "exec"), ns, ns)
    return ns


_VARS = {}
_NOW = [0.0]

SAVE = "~/.local/share/snake/save"


def _win():
    win = core.Window(title="snake")
    win.w = 320
    win.h = 240
    return win


def _menu(win):
    assert len(win.controls) == 1
    return win.controls[0]


def _only_apple(ns, x, y):
    """One apple far from the action: empty apples means level-up in twm."""
    st = ns["vr"]("snk.st")
    for spot in st["apples"]:
        st["tg"][spot[0]][spot[1]] = 0
    assert st["tg"][x][y] == 0
    st["apples"] = [[x, y]]
    st["tg"][x][y] = 17


def _run(ns, win):
    """Advance one move (due in the past)."""
    ns["vr"]("snk.st")["due"] = _NOW[0] - 1.0
    ns["tick"](win)


def test_save_load_roundtrip_and_fresh_fallback():
    ns = _load_snake()
    vr = ns["vr"]
    _FS.files[SAVE] = (
        "hearts=2\napple_power=1\nnext_move=1\nprev_move=0\n"
        "score=7\nlevel=3\nchain=8|7|2|9|7|6|10|7|8\napples=3|5|4|9\n"
    )
    win = _win()
    ns["setup"](win)
    st = vr("snk.st")
    assert st["mode"] == "home"
    assert st["hearts"] == 2 and st["score"] == 7 and st["level"] == 3
    assert st["apple_power"] == 1
    assert st["next_move"] == 1 and st["prev_move"] == 0
    assert st["chain"] == [[8, 7, 2], [9, 7, 6], [10, 7, 8]]
    assert st["apples"] == [[3, 5], [4, 9]]
    # a run in progress offers Continue
    assert _menu(win).items == ["Continue", "New Game"]
    # garbage state must fall back to a fresh game (twm's validation chain)
    _FS.files[SAVE] = "hearts=0\nscore=5\n"
    win2 = _win()
    ns["setup"](win2)
    st2 = vr("snk.st")
    assert st2["hearts"] == 3 and st2["score"] == 0 and st2["level"] == 0
    assert st2["chain"] == [[8, 7, 2], [9, 7, 6], [10, 7, 8]]
    assert _menu(win2).items == ["New Game"]


def test_new_game_builds_twm_board_and_apples():
    ns = _load_snake()
    vr = ns["vr"]
    win = _win()
    ns["setup"](win)
    _menu(win).on_ok("New Game")
    st = vr("snk.st")
    assert st["mode"] == "play"
    assert st["chain"] == [[8, 7, 2], [9, 7, 6], [10, 7, 8]]
    assert st["hearts"] == 3 and st["apple_power"] == 0
    assert len(st["apples"]) == min(25 - 0, 3)
    # rows 0-1 are the black status band, like twm's dualmode top
    for x in range(15):
        assert st["tg"][x][0] == 12 and st["tg"][x][1] == 12
    # head/body/tail tiles sit where the default chain put them
    assert st["tg"][8][7] == 2 and st["tg"][9][7] == 6 and st["tg"][10][7] == 8


def test_move_tail_tiles_wrap_and_eat():
    ns = _load_snake()
    vr = ns["vr"]
    win = _win()
    ns["setup"](win)
    _menu(win).on_ok("New Game")
    st = vr("snk.st")
    _only_apple(ns, 1, 2)
    # one step left: tail straightens out to tile 8, head advances
    _run(ns, win)
    assert st["snake"][0] == [7, 7]
    assert st["tg"][10][7] == 0  # popped tail cell is cleared
    assert st["tg"][9][7] == 8  # new tail end takes the tail-right tile
    assert st["tg"][8][7] == 6  # old head becomes horizontal body (no input)
    assert st["tg"][7][7] == 2
    # apple directly ahead: score, growth and apple_power like twm
    st["tg"][6][7] = 17
    st["apples"] = [[6, 7]]
    _run(ns, win)
    assert st["score"] == 1 and st["apple_power"] == 3
    assert st["snake"][0] == [6, 7] and len(st["snake"]) == 3
    # growth is deferred: twm's apple_power suspends tail pops for 3 moves
    # wrap left edge 0 -> 14
    st["apple_power"] = 0
    st["chain"] = [[0, 7, 2], [1, 7, 6], [2, 7, 8]]
    ns["start_round"](win)
    st["next_move"] = 0
    _only_apple(ns, 7, 2)
    _run(ns, win)
    assert st["snake"][0] == [14, 7]
    # wrap top edge 2 -> 14 (twm's playable band starts at row 2)
    st["apple_power"] = 0
    st["chain"] = [[5, 2, 1], [5, 3, 5], [5, 4, 7]]
    ns["start_round"](win)
    st["next_move"] = 2
    _only_apple(ns, 1, 2)
    _run(ns, win)
    assert st["snake"][0] == [5, 14]
    assert st["tg"][5][3] == 7  # tail up


def test_reversal_is_ignored():
    ns = _load_snake()
    vr = ns["vr"]
    win = _win()
    ns["setup"](win)
    _menu(win).on_ok("New Game")
    st = vr("snk.st")
    _only_apple(ns, 1, 2)
    # going left, input "right" is a U-turn: ignored, the snake keeps
    # going left and loses no heart
    win._events.append("right")
    _NOW[0] += 10.0
    ns["tick"](win)
    assert st["hearts"] == 3
    assert st["mode"] == "play"
    # the head kept moving left: it now sits on column 7
    assert st["snake"][0][0] == 7


def test_pause_saves_and_continue_resumes():
    ns = _load_snake()
    vr = ns["vr"]
    win = _win()
    ns["setup"](win)
    _menu(win).on_ok("New Game")
    _only_apple(ns, 1, 2)
    _run(ns, win)  # head now at 7,7
    win._events.append("ok")  # pause -> menu, with the run persisted
    _NOW[0] += 10.0
    ns["tick"](win)
    st = vr("snk.st")
    assert st["mode"] == "home"
    raw = _FS.files[SAVE]
    assert "hearts=3" in raw and "score=0" in raw
    assert "chain=7|7|2|8|7|6|9|7|8" in raw
    # resume continues exactly where the run was saved
    _menu(win).on_ok("Continue")
    assert st["mode"] == "play"
    assert st["chain"] == [[7, 7, 2], [8, 7, 6], [9, 7, 8]]
    assert st["snake"][0] == [7, 7]


def test_final_death_records_highscore_and_resets():
    ns = _load_snake()
    vr = ns["vr"]
    win = _win()
    ns["setup"](win)
    _menu(win).on_ok("New Game")
    st = vr("snk.st")
    _only_apple(ns, 1, 2)
    st["score"] = 12
    st["hearts"] = 1
    st["tg"][7][7] = 11  # a spike right in front of the (left-going) head
    _NOW[0] += 10.0
    ns["tick"](win)
    assert st["hearts"] == 3 and st["score"] == 0 and st["level"] == 0
    stored = _FS.files["~/.local/share/snake/hscores"]
    assert "12" in stored.split("|")


def test_level_spike_layouts_match_twm():
    ns = _load_snake()
    vr = ns["vr"]
    win = _win()
    ns["setup"](win)
    _menu(win).on_ok("New Game")
    st = vr("snk.st")
    st["level"] = 1
    st["apples"] = []  # level-up always empties apples before the next round
    ns["start_round"](win)
    assert st["tg"][4][5] == 11 and st["tg"][10][5] == 11
    assert st["tg"][4][10] == 11 and st["tg"][10][10] == 11
    st["level"] = 3
    st["apples"] = []
    ns["start_round"](win)
    assert st["tg"][0][2] == 11 and st["tg"][0][5] == 11
    assert st["tg"][0][11] == 11 and st["tg"][0][14] == 11
    assert st["tg"][3][2] == 11 and st["tg"][11][2] == 11
    assert st["tg"][3][14] == 11 and st["tg"][11][14] == 11


def test_back_closes_the_app():
    ns = _load_snake()
    win = _win()
    ns["setup"](win)
    ns["tick"](win)  # home dispatch: back reaches the menu's on_back
    win._events.append("back")
    ns["tick"](win)
    assert win.quit


def main():
    tests = [
        test_save_load_roundtrip_and_fresh_fallback,
        test_new_game_builds_twm_board_and_apples,
        test_move_tail_tiles_wrap_and_eat,
        test_reversal_is_ignored,
        test_pause_saves_and_continue_resumes,
        test_final_death_records_highscore_and_resets,
        test_level_spike_layouts_match_twm,
        test_back_closes_the_app,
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
