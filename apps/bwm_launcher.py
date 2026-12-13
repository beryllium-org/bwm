"""BWM launcher: the primary app; discovers .desktop entries and spawns apps."""


rename_process("bwm_launcher")
vr("opts", be.api.xarg())
be.api.setvar("return", "1")

APPS_DIR = "/etc/share/applications"

_PRIORITY = (
    ("Files", "bwm_files"),
    ("Help", "bwm_help"),
    ("System Settings", "bwm_settings"),
    ("System Status", "bwm_dash"),
)


def _sort_key(entry):
    for rank, (name, exec_) in enumerate(_PRIORITY):
        if entry["name"] == name or entry["exec"] == exec_:
            return (rank, entry["name"])
    return (len(_PRIORITY), entry["name"])

vr("launcher.entries", [])
vr("launcher.rescan", False)
vr("launcher.menu", None)
vr("launcher.view", None)
vr("launcher.scroll", None)
vr("launcher.on_event", None)
vr("launcher.soft_drawn", -1)


def _read(path):
    # be.api.fs.open is a context manager: a direct call returns the wrapper
    try:
        with be.api.fs.open(path, "r") as fh:
            if fh is None:
                return None
            return fh.read()
    except Exception:
        return None


def _parse(text):
    """Parse one .desktop file into a flat dict; localized keys ignored.

    First value wins for repeated keys; only the [Desktop Entry] section
    is read; quotes are stripped; keys are lowercased.
    """
    entry = {}
    section = None
    for line in text.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            end = line.find("]")
            section = line[1:end].strip().lower() if end > 0 else None
            continue
        if section != "desktop entry" or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower()
        if "[" in key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]
        if key not in entry:
            entry[key] = value
    return entry


def scan():
    """Valid entries: priority apps first, then the rest by Name."""
    try:
        raw = be.api.fs.listdir(APPS_DIR)
    except Exception:
        return []
    names = []
    for entry in raw:
        names.append(entry[0] if isinstance(entry, (list, tuple)) else entry)
    out = []
    for name in names:
        if not name.endswith(".desktop"):
            continue
        entry = _parse(_read(APPS_DIR + "/" + name) or "")
        if not entry:
            continue
        if entry.get("type", "application").lower() != "application":
            continue
        if entry.get("no_display", "").lower() == "true":
            continue
        if entry.get("hidden", "").lower() == "true":
            continue
        if not entry.get("name") or not entry.get("exec"):
            continue
        out.append(
            {
                "name": entry["name"],
                "exec": entry["exec"].split()[0] if entry["exec"] else "",
                "icon": entry.get("icon", ""),
                "scheme": entry.get("x-bwm-input", ""),
            }
        )
    out.sort(key=_sort_key)
    return out


def _widgets(win):
    """The kit when a bitmap surface exists; None on host fallbacks."""
    if win.content is None:
        return None
    try:
        from bwm import widgets
    except ImportError:
        return None
    return widgets


def _meta(scheme):
    """Short scheme tag for the row's right edge; None for the default."""
    if scheme in ("", "directional+ok"):
        return None
    return "kbd" if scheme == "keyboard" else scheme


def _count_note(n):
    return str(n) + " total"


def _launch(win, item):
    for e in vr("launcher.entries"):
        if e["name"] == item:
            win.launch(e["exec"])
            return


def _on_back():
    vr("launcher.rescan", True)


def _panel(canvas, kit, x, y, w, h, title, hint):
    """Decorated empty state: framed box with a centered hint pair."""
    canvas.rect(x, y, w, h, kit.PAL_DESKTOP)
    for ex, ey, ew, eh in (
        (x, y, w, 1),
        (x, y + h - 1, w, 1),
        (x, y + 1, 1, h - 2),
        (x + w - 1, y + 1, 1, h - 2),
    ):
        canvas.rect(ex, ey, ew, eh, kit.PAL_DIM)
    font = kit.tier_font()
    kit.Label(canvas, x + (w - kit._text_width(font, title)) // 2, y + 8, title)
    kit.Label(
        canvas,
        x + (w - kit._text_width(font, hint)) // 2,
        y + h - 13,
        hint,
        dim=True,
    )


def _build(win):
    from bwm import core

    win.clear()
    entries = vr("launcher.entries")
    items = [e["name"] for e in entries] or ["(no apps)"]
    menu = core.Menu(
        items,
        on_ok=lambda item: _launch(win, item),
        on_back=_on_back,
        softkeys=3,
        on_softkey=lambda which: _soft_fire(win, which),
    )
    win.controls.append(menu)
    vr("launcher.menu", menu)
    vr("launcher.view", None)
    vr("launcher.scroll", None)
    kit = _widgets(win)
    if kit is None:
        return
    kit.set_screen(win.w, win.h)
    canvas = win.content
    w, h = win.w, win.h
    header = kit.Header(
        canvas, 0, 0, w, "Application Launcher", _count_note(len(entries))
    )
    foot_y = h - 13
    kit.SoftkeyRow(canvas, 0, foot_y, w, _SOFT_KEYS, menu.soft)
    vr("launcher.soft_drawn", menu.soft)
    top = header.y + header.h
    list_h = foot_y - 4 - top
    gutter = 8  # right gutter reserved for the scrollbar; the list never draws in it
    if not entries:
        _panel(
            canvas,
            kit,
            (w - 220) // 2,
            top + (list_h - 46) // 2,
            220,
            46,
            "No apps installed",
            "back: rescan",
        )
        return
    view = kit.ListView(
        canvas,
        0,
        top,
        w - gutter,
        list_h,
        [(e["name"], _meta(e["scheme"])) for e in entries],
        stripe=True,
        accent=True,
    )
    menu._widget = view
    bar = kit.Scrollbar(canvas, w - gutter + 1, top, 5, list_h)
    vr("launcher.view", view)
    vr("launcher.scroll", bar)
    _sync_scroll(win)


def _sync_scroll(win):
    view = vr("launcher.view")
    bar = vr("launcher.scroll")
    if view is not None and bar is not None:
        bar.update(len(view.items), view.visible, view.top)


_SOFT_KEYS = (("RUN", 80), ("PAGE", 120), ("BACK", 80))


def _draw_softkeys(win, focus):
    kit = _widgets(win)
    if kit is None:
        return
    canvas = win.content
    canvas.rect(0, win.h - 13, win.w, 13, kit.PAL_BG)
    kit.SoftkeyRow(canvas, 0, win.h - 13, win.w, _SOFT_KEYS, focus)


def _sync_softkeys(win):
    """Repaint the footer when the menu's softkey focus moved."""
    menu = vr("launcher.menu")
    if menu is None or not menu.softkeys:
        return
    if menu.soft == vr("launcher.soft_drawn"):
        return
    vr("launcher.soft_drawn", menu.soft)
    _draw_softkeys(win, menu.soft)


def _soft_fire(win, which):
    menu = vr("launcher.menu")
    if menu is None:
        return
    if which == 0:
        if 0 <= menu.selected < len(menu.items):
            _launch(win, menu.items[menu.selected])
    elif which == 1:
        menu.handle("pgdn")
    else:
        _on_back()


def _tap(win, x, y):
    """Touch-only boards: hit-test the softkeys and the app list.

    The directional+touch scheme delivers the raw tap position instead of
    an automatic OK, so a tap can just move the selection; tapping the
    selected row (or the RUN key) fires it.
    """
    menu = vr("launcher.menu")
    if menu is None:
        return
    if y >= win.h - 13:
        third = win.w // 3
        which = 0 if x < third else (1 if x < 2 * third else 2)
        menu.soft = which
        vr("launcher.soft_drawn", which)
        _draw_softkeys(win, which)
        _soft_fire(win, which)
        return
    view = vr("launcher.view")
    if view is None:
        return
    if x >= view.x + view.w:
        return  # the scrollbar gutter is not interactive
    idx = view.row_at(int(y))
    if idx is None:
        return
    if idx == menu.selected:
        menu.handle("ok")
    else:
        menu.jump(idx)


def _on_event(win, action):
    if isinstance(action, tuple):
        if action and action[0] == "tap":
            _tap(win, action[1], action[2])


def setup(win):
    win.title = "Application Launcher"
    win.scheme = "directional+touch"
    vr("launcher.entries", scan())
    vr("launcher.on_event", lambda action: _on_event(win, action))
    _build(win)


def tick(win):
    if vr("launcher.rescan"):
        vr("launcher.rescan", False)
        vr("launcher.entries", scan())
        _build(win)
    menu = vr("launcher.menu")
    if menu is not None:
        win.dispatch(on_event=vr("launcher.on_event"))
    _sync_softkeys(win)
    _sync_scroll(win)


be.api.setvar("return", "0")
