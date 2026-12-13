import gc
import time


rename_process("bwm_dash")
vr("opts", be.api.xarg())
be.api.setvar("return", "1")

vr("dash.rows", [])
vr("dash.labels", None)
vr("dash.next", 0.0)


def _battery():
    try:
        bat = be.devices["bat"][0]
        pct = int(bat.percentage)
    except Exception:
        return "Battery n/a"
    line = "Battery " + str(pct) + "%"
    try:
        line += " " + str(bat.status)
    except Exception:
        pass
    return line


def _network():
    try:
        net = be.devices["network"][0]
        if not net.enabled:
            return "Network off"
        return "Network " + str(net.get_ipconf()["ip"])
    except Exception:
        return "Network n/a"


def _memory():
    try:
        return "Memory " + str(gc.mem_free() // 1024) + "k free"
    except Exception:
        return "Memory n/a"


def _collect():
    return [_battery(), _network(), _memory()]


def setup(win):
    win.title = "System Status"
    win.scheme = "none"
    win.label("Status")
    vr("dash.labels", [])
    _refresh(win)
    vr("dash.next", time.monotonic() + 1.0)


def _refresh(win):
    rows = _collect()
    vr("dash.rows", rows)
    labels = vr("dash.labels")
    if not labels and win.content is not None:
        for i in range(len(rows)):
            labels.append(win.label(rows[i], y=12 + i * 10))
        return
    for i in range(len(labels)):
        if i < len(rows):
            labels[i].set_text(rows[i])


def tick(win):
    win.dispatch()
    now = time.monotonic()
    if now >= vr("dash.next"):
        vr("dash.next", now + 1.0)
        _refresh(win)
