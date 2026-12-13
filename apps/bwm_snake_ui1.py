def pstr():
    try:
        bat = be.devices["bat"][0]
        return str(bat.percentage) + "%"
    except Exception:
        return "N/A"


def update_status(win):
    """The two status lines over the black band, like twm's tty lines."""
    labels = vr("snk.lbl")
    if labels is None:
        return
    st = vr("snk.st")
    score = st["score"]
    lvlstr = vlevel(st["level"])[1:-1]
    line1 = "Score: " + (" " * (5 - len(str(score)))) + str(score) + " |"
    line2 = (
        "Level: "
        + (" " * (5 - len(lvlstr)))
        + lvlstr
        + " | HP: "
        + str(st["hearts"])
        + " |"
    )
    if (vr("snk.ts") or _TILE) >= _TILE:
        batt = pstr()
        if len(line2) + len(batt) < 60:
            line2 = line2 + (" " * (60 - len(line2) - len(batt))) + batt
    labels[0].set_text(line1)
    labels[1].set_text(line2)


def show_play(win):
    """Fresh playfield surface: lime background, black status band, labels."""
    st = vr("snk.st")
    st["mode"] = "play"
    win.clear()
    canvas = win.content
    tg = [[0] * _COLS for _ in range(_ROWS)]
    st["tg"] = tg
    if canvas is not None:
        ts = vr("snk.ts") or _TILE
        canvas.fill(1)  # PAL_BG: black everywhere outside the playfield
        canvas.rect(
            vr("snk.ox"),
            vr("snk.oy") + 2 * ts,
            _COLS * ts,
            (_ROWS - 2) * ts,
            _slot(S_FIELD),
        )
    for x in range(_COLS):
        set_tile(x, 0, 12)
        set_tile(x, 1, 12)
    if canvas is None:
        vr("snk.lbl", None)
        return
    try:
        from bwm import widgets

        ts = vr("snk.ts") or _TILE
        oy = vr("snk.oy")
        tier = "large" if ts >= 12 else "micro"
        labels = [
            widgets.Label(
                canvas, vr("snk.ox"), oy + 1, "", tier=tier, pad=_slot(S_BLACK)
            ),
            widgets.Label(
                canvas, vr("snk.ox"), oy + ts + 1, "", tier=tier, pad=_slot(S_BLACK)
            ),
        ]
        vr("snk.lbl", labels)
    except Exception:
        vr("snk.lbl", None)


def start_round(win):
    """twm's snk_start: rebuild the board, snake, apples and status."""
    st = vr("snk.st")
    st["played"] = True
    st["dropped"] = []
    show_play(win)
    tg = st["tg"]

    ltype = st["level"] % 5
    if ltype in [1, 2]:
        for i in range(4, 11):
            set_tile(i, 5, 11)
            set_tile(i, 10, 11)
    if ltype == 2:
        for i in range(6, 10):
            set_tile(4, i, 11)
    elif ltype == 3:
        for i in range(2, 6):
            set_tile(0, i, 11)
            set_tile(14, i, 11)
            set_tile(0, i + 9, 11)
            set_tile(14, i + 9, 11)
            set_tile(i - 2, 2, 11)
            set_tile(i + 9, 2, 11)
            set_tile(i - 2, 14, 11)
            set_tile(i + 9, 14, 11)
    elif ltype == 4:
        for i in range(5, 10):
            set_tile(i, 3, 11)
            set_tile(i, 13, 11)
        set_tile(7, 2, 11)
        set_tile(7, 14, 11)
        for i in range(6, 11):
            set_tile(1, i, 11)
            set_tile(13, i, 11)
        set_tile(0, 8, 11)
        set_tile(14, 8, 11)

    snake = []
    for i in range(len(st["chain"])):
        seg = st["chain"][i]
        snake.append([seg[0], seg[1]])
        set_tile(seg[0], seg[1], seg[2])
    st["snake"] = snake

    apples = st["apples"]
    while len(apples) < min(25 - st["score"] % 25, 3):
        spot = spawn(False)
        if spot is None:
            break
        apples.append(spot)

    for i in range(len(apples)):
        set_tile(apples[i][0], apples[i][1], 17)

    st["swap"] = True
    st["due"] = time.monotonic() + interval(st["level"])
    update_status(win)
