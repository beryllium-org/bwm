_SAVE_DIR = "~/.local/share/snake"


def hs_encode(scores):
    return "|".join(str(int(s)) for s in scores[:5])


def hs_decode(raw):
    out = []
    for num in str(raw).split("|"):
        try:
            out.append(int(num))
        except ValueError:
            out.append(0)
    return (out + [0] * 5)[:5]


def _save_path(name):
    try:
        return be.api.fs.resolve(_SAVE_DIR + "/" + name)
    except Exception:
        return None


def save_dir():
    try:
        return be.api.fs.resolve(_SAVE_DIR)
    except Exception:
        return None


def ensure_dirs(path):
    """Create every missing segment of an absolute path; os.makedirs is absent."""
    try:
        from os import mkdir
    except ImportError:
        return False
    cur = ""
    for seg in path.split("/"):
        if not seg:
            continue
        cur = cur + "/" + seg
        try:
            mkdir(cur)
        except OSError:
            pass  # already there (or unwritable): the open() below decides
    return True


def _read_file(name):
    path = _save_path(name)
    if path is None:
        return None
    try:
        with be.api.fs.open(path, "r") as fh:
            if fh is None:
                return None
            return fh.read()
    except Exception:
        return None


def _write_file(name, text):
    path = _save_path(name)
    if path is None:
        return
    try:
        from storage import remount
    except ImportError:
        remount = None
    try:
        if remount is not None:
            remount("/", False)
        ensure_dirs(save_dir())
        with be.api.fs.open(path, "w") as fh:
            if fh is not None:
                fh.write(text)
            else:
                print("bwm_snake: could not open " + name + " for writing")
    except Exception as e:
        print("bwm_snake: save failed (" + name + "):", e)
    finally:
        if remount is not None:
            try:
                remount("/", True)
            except Exception:
                pass


def hs_load():
    raw = _read_file("hscores")
    if raw is not None:
        return hs_decode(raw)
    return [0] * 5


def hs_save(scores):
    _write_file("hscores", hs_encode(scores))


def hs_record(score):
    board = hs_load()
    board.append(int(score))
    board.sort(reverse=True)
    hs_save(board[:5])


def decode_chain(chain):
    try:
        integers = [int(num) for num in chain.split("|")]
        return [integers[i : i + 3] for i in range(0, len(integers), 3)]
    except:
        return None


def decode_apples(apples):
    try:
        integers = [int(num) for num in apples.split("|")]
        return [integers[i : i + 2] for i in range(0, len(integers), 2)]
    except:
        return None


def stringify_chain(chain):
    res = ""
    for i in range(len(chain)):
        res += str(chain[i][0]) + "|" + str(chain[i][1]) + "|" + str(chain[i][2]) + "|"
    return res[:-1]


def stringify_apples(apples):
    res = ""
    for i in range(len(apples)):
        res += str(apples[i][0]) + "|" + str(apples[i][1]) + "|"
    return res[:-1]


def vlevel(lvl):
    return "(" + str(lvl // 5) + ":" + str(lvl % 5) + ")"


def _int(raw):
    try:
        return int(str(raw))
    except (TypeError, ValueError):
        return None


def interval(level):
    return 0.6 - (((level // 5) - 1) * 0.05)


def encode_chain():
    """Stash the live snake back into chain as [x, y, tile] triplets."""
    st = vr("snk.st")
    snake = st["snake"]
    if snake is None:
        return
    tg = st["tg"]
    st["chain"] = [[seg[0], seg[1], tg[seg[0]][seg[1]]] for seg in snake]


def save_all():
    st = vr("snk.st")
    if not st["played"]:
        return
    encode_chain()
    lines = []
    for key in ("hearts", "apple_power", "next_move", "prev_move", "score", "level"):
        lines.append(key + "=" + str(st[key]))
    lines.append("chain=" + stringify_chain(st["chain"]))
    lines.append("apples=" + stringify_apples(st["apples"]))
    _write_file("save", "\n".join(lines) + "\n")
    st["played"] = False


def load_save(st):
    """twm's snk_home load: every field must validate or it's a new game."""
    raw = _read_file("save")
    fields = {}
    if raw is not None:
        for line in str(raw).split("\n"):
            if "=" in line:
                parts = line.split("=", 1)
                fields[parts[0]] = parts[1]
    loaded = False
    hearts = _int(fields.get("hearts"))
    if hearts is not None and hearts > 0:
        score = _int(fields.get("score"))
        if score is not None and score > -1:
            level = _int(fields.get("level"))
            if level is not None and level > -1:
                apple_power = _int(fields.get("apple_power"))
                if apple_power is not None and apple_power > -1:
                    next_move = _int(fields.get("next_move"))
                    if next_move is not None and -1 < next_move < 5:
                        prev_move = _int(fields.get("prev_move"))
                        if prev_move is not None and -1 < prev_move < 5:
                            chain = decode_chain(fields.get("chain"))
                            if chain is not None:
                                raw_apples = fields.get("apples")
                                if raw_apples is not None:
                                    loaded = True
                                    apples = decode_apples(raw_apples)
                                    st["apples"] = apples if apples is not None else []
                                    st["hearts"] = hearts
                                    st["score"] = score
                                    st["level"] = level
                                    st["apple_power"] = apple_power
                                    st["next_move"] = next_move
                                    st["prev_move"] = prev_move
                                    st["chain"] = chain
    if not loaded:
        fresh_state(st)


def fresh_state(st):
    """A brand new game (twm's not-loaded branch)."""
    st["chain"] = [list(seg) for seg in _SNAKEDEF]
    st["apples"] = []
    st["dropped"] = []
    st["hearts"] = 3
    st["apple_power"] = 0
    st["next_move"] = 0
    st["prev_move"] = 0
    st["score"] = 0
    st["level"] = 0


def is_fresh(st):
    return (
        st["chain"] == _SNAKEDEF
        and st["apples"] == []
        and st["hearts"] == 3
        and st["apple_power"] == 0
        and st["next_move"] == 0
        and st["prev_move"] == 0
        and st["score"] == 0
        and st["level"] == 0
    )
