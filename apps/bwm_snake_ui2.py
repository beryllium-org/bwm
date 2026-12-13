def finish_round(win):
    """twm's snk_end: out of hearts records the highscore and resets."""
    st = vr("snk.st")
    if not st["hearts"]:
        st["apple_power"] = 0
        st["chain"] = [list(seg) for seg in _SNAKEDEF]
        st["next_move"] = 0
        st["prev_move"] = 0
        st["hearts"] = 3
        hs_record(st["score"])
        st["score"] = 0
        st["level"] = 0
    st["snake"] = None
    save_all()
    show_home(win)


def show_home(win):
    """twm's snk_home as a Window.menu(): highscores, current run, start.

    The tdeck layout is absolute; displays under 200px tall get a compact,
    height-relative one so the menu never falls off the bottom.
    """
    st = vr("snk.st")
    st["mode"] = "home"
    win.clear()
    hscr = hs_load()
    small = win.h < 200
    if small:
        win.label("Snake", 4, 2)
        for i in range(5):
            h = hscr[i]
            win.label(
                str(i + 1) + ". " + ((str(h) + " " + vlevel(h // 25)) if h else ""),
                4,
                14 + i * 9,
                tier="micro",
                dim=True,
            )
        y = 60
        lh = 9
        tier = "micro"
        menu_h = 26
    else:
        win.label("Snake", 4, 4)
        for i in range(5):
            h = hscr[i]
            win.label(
                str(i + 1) + ". " + ((str(h) + " " + vlevel(h // 25)) if h else ""),
                4,
                24 + i * 14,
                dim=True,
            )
        y = 110
        lh = 18
        tier = None
        menu_h = 44
    if st["score"]:
        win.label(
            "Current: " + str(st["score"]) + " " + vlevel(st["level"]),
            4,
            y,
            tier=tier,
        )
        win.label("Length: " + str(len(st["chain"])), 4, y + lh, tier=tier)
        win.label("Health: " + str(st["hearts"]), 4, y + 2 * lh, tier=tier)

    def on_ok(item):
        if item == "Continue":
            start_round(win)
        else:
            fresh_state(vr("snk.st"))
            start_round(win)

    def on_back():
        save_all()
        win.close()

    items = ["New Game"] if is_fresh(st) else ["Continue", "New Game"]
    win.menu(
        items,
        x=4,
        y=win.h - menu_h,
        w=win.w - 8,
        h=menu_h,
        on_ok=on_ok,
        on_back=on_back,
    )


def play_tick(win):
    st = vr("snk.st")
    heading = {"left": 0, "right": 1, "up": 2, "down": 3}
    events = win.events()
    # tap steers by screen half, absolutely; its mapped OK is swallowed
    for action in events:
        if isinstance(action, tuple) and action and action[0] == "tap":
            x, y = action[1], action[2]
            if st["prev_move"] in (0, 1):
                move = 2 if y < win.h // 2 else 3
            else:
                move = 0 if x < win.w // 2 else 1
            if move != (st["prev_move"] ^ 1):
                st["next_move"] = move
                st["swap"] = False
            while "ok" in events:
                events.remove("ok")
            break
    for action in events:
        if isinstance(action, tuple):
            continue
        if action in heading:
            move = heading[action]
            if move == (st["prev_move"] ^ 1):
                continue
            st["next_move"] = move
            st["swap"] = False
        elif action == "ok":
            save_all()
            show_home(win)
            return
        elif action == "back":
            save_all()
            win.close()
            return
    if time.monotonic() >= st["due"]:
        result = step()
        st["swap"] = True
        st["due"] = time.monotonic() + interval(st["level"])
        if result == "ok":
            update_status(win)
        else:
            finish_round(win)
