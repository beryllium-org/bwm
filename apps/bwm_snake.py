"""BWM app: Snake; 1:1 port of twm's snake — tile sheet art, tilegrid playfield,
save/continue, hearts, spikes and high scores — with the menu rebuilt on
Window.menu().

The app is split into small stage scripts (nano-style segmentation):
setup() loads each stage with be.api.code_load + exec into this app's
namespace and drops the compiled source right away, so no single
on-device compile ever needs the whole app's worth of contiguous heap.
Stages: state, sheet1, sheet2 (frees the paint grid), logic, step, ui1,
ui2. The constants below must stay here: every stage reads them from the
namespace this file execs into.
"""

_COLS = 15
_ROWS = 15
_TILE = 16
_FIELD_W = _COLS * _TILE  # 240px, centered on wider screens

_SNAKEDEF = [[8, 7, 2], [9, 7, 6], [10, 7, 8]]

_ANSI = {
    0: 0x000000,  # black
    1: 0x800000,  # apple body
    7: 0xC0C0C0,  # spike
    10: 0x00FF00,  # apple leaf
    28: 0x006600,  # heart
    36: 0x009966,  # W95-wallpaper-like lime green background
    38: 0x0099CC,  # eye
    39: 0x0099FF,  # eye / tongue
    90: 0x660066,  # snake
}
S_BLACK = 6
S_APPLE = 7
S_SPIKE = 8
S_LEAF = 9
S_HEART = 10
S_FIELD = 11
S_EYE1 = 12
S_EYE2 = 13
S_BODY = 14
COL = {
    0: S_BLACK,
    1: S_APPLE,
    7: S_SPIKE,
    10: S_LEAF,
    28: S_HEART,
    36: S_FIELD,
    38: S_EYE1,
    39: S_EYE2,
    90: S_BODY,
}


def setup_palette():
    try:
        from bwm import widgets

        if widgets.mono():
            return
    except ImportError:
        pass
    try:
        from bwm import renderer

        pal = renderer.get_palette()
        for ansi, slot in COL.items():
            c = _ANSI[ansi]
            pal[slot] = ((c & 0xFF) << 16) | (c & 0xFF00) | (c >> 16)
    except Exception:
        pass


def _slot(slot):
    """A snake palette slot as a logical canvas color, mono-aware.

    8-bit mode passes the private palette slot straight through (twm's
    colors). Mono collapses to light/dark: the field, the status band
    and the head's eyes draw dark; snake, apple, spike, heart and leaf
    draw light on them.
    """
    try:
        from bwm import widgets

        if widgets.mono():
            dark = slot in (S_FIELD, S_BLACK, S_EYE1, S_EYE2)
            return widgets.PAL_DESKTOP if dark else widgets.PAL_FG
    except ImportError:
        pass
    return slot


def _stage(name):
    """Load one bwm_snake_<name>.py stage into this app's namespace.

    nano's segmentation trick, scoped to the app: code_load compiles the
    small stage file, exec runs it right here -- globals() IS the app
    namespace -- and the compiled source is dropped immediately. What a
    stage must keep alive survives as the functions it defined; the
    sheet stages additionally free their transient paint grid.
    """
    import gc

    path = None
    for base in ("/bin/bwm/", "/bin/"):
        candidate = base + "bwm_snake_" + name + ".py"
        try:
            if be.api.fs.isdir(candidate) == 0:
                path = candidate
                break
        except Exception:
            continue
    if path is None:
        path = "/bin/bwm/bwm_snake_" + name + ".py"
    gc.collect()
    code = be.api.code_load(path)
    exec(code, globals(), globals())
    del code
    gc.collect()


def setup(win):
    win.title = "Snake"
    win.scheme = "directional+precise"
    for stage in ("state", "sheet1", "sheet2", "logic", "step", "ui1", "ui2"):
        _stage(stage)
    setup_palette()
    ts = min(_TILE, win.w // _COLS, win.h // _ROWS)
    ts = max(4, (ts // 2) * 2)
    vr("snk.ts", ts)
    vr("snk.canvas", win.content)
    vr("snk.ox", max(0, (win.w - _COLS * ts) // 2))
    vr("snk.oy", max(0, (win.h - _ROWS * ts) // 2))
    st = {
        "mode": "home",
        "played": False,
        "snake": None,
        "tg": None,
        "dropped": [],
    }
    vr("snk.st", st)
    load_save(st)  # twm loads the saved run once, at startup
    show_home(win)


def tick(win):
    if vr("snk.st")["mode"] == "play":
        play_tick(win)
    else:
        win.dispatch()
