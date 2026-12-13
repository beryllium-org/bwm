def step():
    """One snake move: advance, wrap, eat, crash, level up. Returns 'ok',
    'dead' (lost a heart, or the last one) or 'levelup'."""
    st = vr("snk.st")
    tg = st["tg"]
    snake = st["snake"]
    apples = st["apples"]
    dropped = st["dropped"]
    next_move = st["next_move"]
    prev_move = st["prev_move"]
    dswap = st["swap"]

    if next_move == (prev_move ^ 1):
        next_move = prev_move

    if st["apple_power"]:
        st["apple_power"] -= 1
    else:
        set_tile(snake[-1][0], snake[-1][1], 0)
        snake.pop()

        tail_x, tail_y = snake[-1]
        prev_x, prev_y = snake[-2]

        if tail_x == 0 and prev_x == 14:
            prev_x = -1
        elif tail_x == 14 and prev_x == 0:
            prev_x = 15
        if tail_y == 2 and prev_y == 14:
            prev_y = 1
        elif tail_y == 14 and prev_y == 2:
            prev_y = 15

        if tg[tail_x][tail_y] == 5:  # Snake body vertical
            nt = 10 if prev_y > tail_y else 7
        elif tg[tail_x][tail_y] == 6:  # Snake body horizontal
            nt = 9 if prev_x > tail_x else 8
        elif tg[tail_x][tail_y] == 16:
            nt = 7 if prev_y < tail_y else 9
        elif tg[tail_x][tail_y] == 15:
            nt = 9 if prev_x > tail_x else 10
        elif tg[tail_x][tail_y] == 14:
            nt = 10 if prev_y > tail_y else 8
        else:
            nt = 8 if prev_x < tail_x else 7

        set_tile(tail_x, tail_y, nt)

    next_box = [snake[0][0], snake[0][1]]
    hit = False
    if not next_move:
        next_box[0] -= 1
        if next_box[0] < 0:
            next_box[0] = 14
        if tg[next_box[0]][next_box[1]] == 18:
            st["hearts"] += 1
        elif tg[next_box[0]][next_box[1]] == 11:
            hit = True
        set_tile(next_box[0], next_box[1], 2)
        if dswap:
            set_tile(snake[0][0], snake[0][1], 6)
        else:
            set_tile(snake[0][0], snake[0][1], 14 if prev_move == 2 else 13)
    elif next_move == 1:
        next_box[0] += 1
        if next_box[0] > 14:
            next_box[0] = 0
        if tg[next_box[0]][next_box[1]] == 18:
            st["hearts"] += 1
        elif tg[next_box[0]][next_box[1]] == 11:
            hit = True
        set_tile(next_box[0], next_box[1], 3)
        if dswap:
            set_tile(snake[0][0], snake[0][1], 6)
        else:
            set_tile(snake[0][0], snake[0][1], 15 if prev_move == 2 else 16)
    elif next_move == 2:
        next_box[1] -= 1
        if next_box[1] < 2:
            next_box[1] = 14
        if tg[next_box[0]][next_box[1]] == 18:
            st["hearts"] += 1
        elif tg[next_box[0]][next_box[1]] == 11:
            hit = True
        set_tile(next_box[0], next_box[1], 1)
        if dswap:
            set_tile(snake[0][0], snake[0][1], 5)
        else:
            set_tile(snake[0][0], snake[0][1], 16 if not prev_move else 13)
    else:
        next_box[1] += 1
        if next_box[1] > 14:
            next_box[1] = 2
        if tg[next_box[0]][next_box[1]] == 18:
            st["hearts"] += 1
        elif tg[next_box[0]][next_box[1]] == 11:
            hit = True
        set_tile(next_box[0], next_box[1], 4)
        if dswap:
            set_tile(snake[0][0], snake[0][1], 5)
        else:
            set_tile(snake[0][0], snake[0][1], 15 if not prev_move else 14)

    snake.insert(0, [next_box[0], next_box[1]])
    st["prev_move"] = next_move

    if hit or snake[0] in snake[1:] or tg[snake[0][0]][snake[0][1]] == 11:
        st["hearts"] -= 1
        if st["hearts"]:
            st["apple_power"] = 0
            st["chain"] = [list(seg) for seg in _SNAKEDEF]
            st["next_move"] = 0
            st["prev_move"] = 0
        return "dead"

    if snake[0] in apples:
        apples.remove(snake[0])
        st["apple_power"] += 3
        st["score"] += 1
        if (25 - st["score"] % 25 > 2) and st["score"] % 25:
            spot = spawn(False)
            if spot is not None:
                apples.append(spot)
        if st["hearts"] < 7:
            from os import urandom

            if int.from_bytes(urandom(1), "little") < 13:
                spot = spawn(True)
                if spot is not None:
                    dropped.append([spot, time.monotonic() + 15])
    else:
        for i in range(len(dropped)):
            if snake[0] == dropped[i][0]:
                dropped.remove(dropped[i])
                break

    for i in range(len(dropped) - 1, -1, -1):
        if dropped[i][1] < time.monotonic():
            set_tile(dropped[i][0][0], dropped[i][0][1], 0)
            dropped.remove(dropped[i])

    if not apples:
        st["level"] += 1
        st["apple_power"] = 0
        st["apples"] = []
        st["chain"] = [list(seg) for seg in _SNAKEDEF]
        st["next_move"] = 0
        st["prev_move"] = 0
        return "levelup"

    return "ok"
