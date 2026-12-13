"""BWM app: filesystem browser window."""


rename_process("bwm_files")
vr("opts", be.api.xarg())
be.api.setvar("return", "1")

vr("files.path", "/")
vr("quit", False)


def _join(path, name):
    if path == "/":
        return "/" + name
    return path + "/" + name


def _parent(path):
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    cut = path.rfind("/")
    if cut < 1:
        return "/"
    return path[:cut]


def _names(path):
    try:
        raw = be.api.fs.listdir(path)
    except Exception:
        raw = None
    if not raw:
        raw = []
    names = []
    for entry in raw:
        names.append(entry[0] if isinstance(entry, (list, tuple)) else entry)
    names.sort()
    return names


def _items(path, names):
    items = []
    for name in names:
        if be.api.fs.isdir(_join(path, name)) == 1:
            items.append(name + "/")
        else:
            items.append(name)
    return items


def _show(win):
    """Rebuild the window for the current path; callbacks close over win."""
    path = vr("files.path")
    names = _names(path)

    def on_ok(item):
        target = _join(path, item.rstrip("/"))
        if be.api.fs.isdir(target) == 1:
            vr("files.path", target)
            _show(win)

    def on_back():
        if path == "/":
            win.close()
        else:
            vr("files.path", _parent(path))
            _show(win)

    win.clear()
    win.label(path)
    win.menu(_items(path, names), y=10, on_ok=on_ok, on_back=on_back)


def setup(win):
    win.title = "Files"
    _show(win)


def tick(win):
    win.dispatch()


be.api.setvar("return", "0")
