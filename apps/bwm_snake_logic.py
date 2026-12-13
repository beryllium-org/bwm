def blit_tile(x, y, tile):
    """Blit one sheet tile sprite onto the canvas at playfield (x, y).

    The sheet holds 16px art; the runtime tile size scales it to the
    display with nearest-neighbor sampling.
    """
    canvas = vr("snk.canvas")
    sheet = vr("snk.sheet")
    if canvas is None or sheet is None:
        return
    colors = vr("snk.colors").get(tile, ())
    logical = tuple(_slot(c) for c in colors)
    ts = vr("snk.ts") or _TILE
    dx = vr("snk.ox") + x * ts
    dy = vr("snk.oy") + y * ts
    canvas.sprite(dx, dy, sheet[tile], logical, scale=ts)


def set_tile(x, y, tile):
    """tg[x, y] = tile, with the tilegrid redrawing the changed cell."""
    st = vr("snk.st")
    tg = st["tg"]
    if tg[x][y] == tile:
        return
    tg[x][y] = tile
    if vr("snk.canvas") is not None and vr("snk.sheet") is not None:
        blit_tile(x, y, tile)


def rand_empty():
    """Random empty playfield cell, exactly twm's get_rand_empty ranges."""
    from os import urandom

    tg = vr("snk.st")["tg"]
    for _ in range(256):
        x = int.from_bytes(urandom(1), "little") % 15
        y = (int.from_bytes(urandom(1), "little") % 13) + 2
        if tg[x][y] == 0:
            return [x, y]
    return None  # twm spins forever here; we give up instead of hanging


def spawn(item):
    spot = rand_empty()
    if spot is None:
        return None
    set_tile(spot[0], spot[1], 18 if item else 17)
    return spot
