"""BWM app: Help; usage and chords for the window manager (scrollable text)."""

rename_process("bwm_help")
vr("opts", be.api.xarg())
be.api.setvar("return", "1")

_LINES = (
    "BWM - Beryllium Window Manager.",
    "",
    "Overview: the focused app's scaled",
    "preview with a bar at the bottom. Only",
    "the Launcher runs at boot; launch more",
    "from it.",
    "",
    "Chords:",
    "  Ctrl+P      overview <-> fullscreen",
    "  Ctrl+Q      close the focused app",
    "  Ctrl+Space  lock / unlock the display",
    "  Ctrl-C      send ctrl_c to a keyboard app",
    "",
    "Overview: wasd/hjkl/arrows move focus;",
    "swipes and trackball flicks move too;",
    "Enter, Space or a tap/click accept the",
    "focused window (fullscreen).",
    "",
    "In a window the app picks the input",
    "scheme: arrows/wasd/hjkl move, Enter or",
    "a tap is ok, Backspace backs out;",
    "keyboard-scheme apps take raw keys.",
    "",
    "Apps: Application Launcher (primary;",
    "quitting it exits), Files, System",
    "Status, Snake, Help.",
    "",
    "up/down scroll this page.",
)

vr("help.menu", None)


def setup(win):
    win.title = "Help"
    win.scheme = "directional+ok"
    menu = win.menu(list(_LINES), y=10)
    vr("help.menu", menu)


def tick(win):
    menu = vr("help.menu")
    for action in win.events():
        if menu is None:
            continue
        if action == "up":
            menu.up()
        elif action == "down":
            menu.down()


be.api.setvar("return", "0")
