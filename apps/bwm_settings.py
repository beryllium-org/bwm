"""BWM System Settings: wifi, persistent brightness, sounds.

The settings file and audio paths come from bwm.config; every change is
persisted immediately. The layout follows the launcher's decorated form:
header, list view, scrollbar, softkeys. The default directional+ok scheme
keeps every input source working: arrows/trackball/swipes navigate, Enter
and taps pick, two-finger tap or Escape goes back.
"""

import time


rename_process("bwm_settings")
vr("opts", be.api.xarg())
be.api.setvar("return", "1")

vr("cfg.entries", [])
vr("cfg.menu", None)
vr("cfg.view", None)
vr("cfg.scroll", None)
vr("cfg.mode", "main")  # main | brightness | alarm | timer | notification
vr("cfg.settings", None)
vr("cfg.player", None)


def _kit(win):
    if win.content is None:
        return None
    try:
        from bwm import widgets
    except ImportError:
        return None
    return widgets


def _config():
    try:
        from bwm import config
    except ImportError:
        return None
    return config


def _wifi_on():
    try:
        return bool(be.devices["network"][0].enabled)
    except Exception:
        return None


def _apply_brightness(pct):
    """Set the display backlight right now (1..100), persistence is caller's."""
    try:
        from bwm import renderer

        con = renderer.find_console()
        display = getattr(con, "display", None)
        if display is not None:
            display.brightness = min(0.99, max(1, int(pct)) / 100.0)
    except Exception:
        pass


def _sound_dir(cfg):
    return cfg.SOUND_DIR


def _wav_list(cfg):
    """Sorted .wav names in /usr/share/sounds; [] when unreadable."""
    try:
        raw = be.api.fs.listdir(_sound_dir(cfg))
    except Exception:
        return []
    names = []
    for entry in raw:
        name = entry[0] if isinstance(entry, (list, tuple)) else entry
        if str(name).endswith(".wav"):
            names.append(str(name))
    names.sort()
    return names


def _main_items():
    on = _wifi_on()
    wifi = "Wi-Fi [" + ("n/a" if on is None else ("ON" if on else "OFF")) + "]"
    cfg = _config()
    st = vr("cfg.settings")
    bright = cfg.brightness(st) if cfg else 80
    sounds = cfg.sounds_on(st) if cfg else True
    return (
        wifi,
        "Brightness " + str(bright) + "%",
        "Sounds [" + ("ON" if sounds else "OFF") + "]",
        "Alarm sound",
        "Timer sound",
        "Notification sound",
    )


def _save(cfg, st):
    cfg.save(st)  # raises through: a failed save must be visible


def _on_main(win, item):
    cfg = _config()
    st = vr("cfg.settings")
    mode = vr("cfg.mode")
    if cfg is None or st is None:
        return
    if item.startswith("Wi-Fi"):
        on = _wifi_on()
        if on is None:
            return
        try:
            be.based.run("rfkill " + ("block" if on else "unblock") + " wlan")
        except Exception:
            pass
        time.sleep(0.2)
        _rebuild(win)
    elif item.startswith("Brightness"):
        if mode == "main":
            vr("cfg.mode", "brightness")
            _rebuild(win)
    elif item.startswith("Sounds"):
        st["sounds"] = 0 if cfg.sounds_on(st) else 1
        _save(cfg, st)
        _rebuild(win)
    elif item.startswith("Alarm"):
        vr("cfg.mode", "alarm")
        _rebuild(win)
    elif item.startswith("Timer"):
        vr("cfg.mode", "timer")
        _rebuild(win)
    elif item.startswith("Notification"):
        vr("cfg.mode", "notification")
        _rebuild(win)


def _on_pick(win, name):
    """One sound file picked for the current picker mode."""
    cfg = _config()
    st = vr("cfg.settings")
    mode = vr("cfg.mode")
    if cfg is None or st is None or mode not in ("alarm", "timer", "notification"):
        return
    key = mode + "_sound"
    st[key] = _sound_dir(cfg) + "/" + name
    _save(cfg, st)
    if cfg.sounds_on(st):
        player = vr("cfg.player")
        if player is None:
            player = cfg.Player()
            vr("cfg.player", player)
        player.play(st[key])
    vr("cfg.mode", "main")
    _rebuild(win)


def _on_ok(win, item):
    mode = vr("cfg.mode")
    if mode == "main":
        _on_main(win, item)
    elif mode == "brightness":
        cfg = _config()
        st = vr("cfg.settings")
        if cfg is None or st is None:
            return
        pct = int(str(item).rstrip("%"))
        st["brightness"] = pct
        _save(cfg, st)
        _apply_brightness(pct)
        vr("cfg.mode", "main")
        _rebuild(win)
    else:
        _on_pick(win, item)


def _on_back(win):
    if vr("cfg.mode") != "main":
        vr("cfg.mode", "main")
        _rebuild(win)


def _panel(canvas, kit, x, y, w, h, title, hint):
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


def _sync_scroll(win):
    view = vr("cfg.view")
    bar = vr("cfg.scroll")
    if view is not None and bar is not None:
        bar.update(len(view.items), view.visible, view.top)


def _soft_fire(win, menu):
    """The softkey row: RUN fires the current selection, BACK goes back."""
    if menu is None:
        return
    if menu.soft == 0 and 0 <= menu.selected < len(menu.items):
        item = menu.items[menu.selected]
        if item != "(no sounds)":
            _on_ok(win, item)
    else:
        _on_back(win)


_SOFT_KEYS = (("RUN", 80), ("BACK", 80))


def _draw_softkeys(win, focus):
    kit = _kit(win)
    if kit is None:
        return
    win.content.rect(0, win.h - 13, win.w, 13, kit.PAL_BG)
    kit.SoftkeyRow(win.content, 0, win.h - 13, win.w, _SOFT_KEYS, focus)


def _sync_softkeys(win):
    menu = vr("cfg.menu")
    if menu is None or not menu.softkeys:
        return
    if menu.soft == vr("cfg.soft_drawn"):
        return
    vr("cfg.soft_drawn", menu.soft)
    _draw_softkeys(win, menu.soft)


def _rebuild(win):
    """Redraw for the current mode: one entry point for every state change."""
    from bwm import core

    cfg = _config()
    st = vr("cfg.settings")
    if cfg is not None and st is None:
        vr("cfg.settings", cfg.load())
        st = vr("cfg.settings")

    win.clear()
    mode = vr("cfg.mode")
    if mode == "main":
        title, items = "System Settings", _main_items()
    elif mode == "brightness":
        title, items = "Brightness", [
            str(i + 1) + "%" for i in range(100)
        ]
    else:
        title = {"alarm": "Alarm sound", "timer": "Timer sound"}.get(mode, "Notification sound")
        names = _wav_list(cfg) if cfg else []
        items = names or ["(no sounds)"]

    def on_ok(item):
        if items == ["(no sounds)"]:
            return
        _on_ok(win, item)

    menu = core.Menu(
        items,
        on_ok=on_ok,
        on_back=lambda: _on_back(win),
        softkeys=2,
        on_softkey=lambda which: _soft_fire(win, menu),
    )
    win.controls.append(menu)
    vr("cfg.menu", menu)
    vr("cfg.view", None)
    vr("cfg.scroll", None)
    kit = _kit(win)
    if kit is None:
        return
    kit.set_screen(win.w, win.h)
    canvas = win.content
    w, h = win.w, win.h
    header = kit.Header(canvas, 0, 0, w, title)
    foot_y = h - 13
    kit.SoftkeyRow(canvas, 0, foot_y, w, _SOFT_KEYS, menu.soft)
    vr("cfg.soft_drawn", menu.soft)
    top = header.y + header.h
    list_h = foot_y - 4 - top
    if not items:
        _panel(canvas, kit, (w - 220) // 2, top + (list_h - 46) // 2, 220, 46, title, "back: return")
        return
    gutter = 8
    pre = 0
    if mode == "brightness" and st is not None:
        try:
            pre = max(0, min(99, int(st["brightness"]) - 1))
        except (KeyError, TypeError, ValueError):
            pre = 0
    elif mode != "main" and st is not None:
        cur = st.get(mode + "_sound")
        if cur:
            base = str(cur).rsplit("/", 1)[-1]
            if base in names:
                pre = names.index(base)
    view = kit.ListView(
        canvas, 0, top, w - gutter, list_h, items, stripe=True, accent=True
    )
    view.selected = min(pre, len(items) - 1)
    menu.selected = view.selected
    menu._widget = view
    bar = kit.Scrollbar(canvas, w - gutter + 1, top, 5, list_h)
    vr("cfg.view", view)
    vr("cfg.scroll", bar)
    _sync_scroll(win)


def setup(win):
    win.title = "System Settings"
    win.scheme = "directional+ok"
    vr("cfg.settings", None)
    _rebuild(win)


def tick(win):
    win.dispatch()
    _sync_softkeys(win)
    _sync_scroll(win)


be.api.setvar("return", "0")
