for i in [0, 1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15]:
    px(183, i, 7)
    px(184, i, 7)
for i in [176, 177, 178, 179, 180, 181, 186, 187, 188, 189, 190, 191]:
    px(i, 7, 7)
    px(i, 8, 7)
for i in range(3, 7):
    px(182, i, 7)
    px(185, i, 7)
    px(182, 7 + i, 7)
    px(185, 7 + i, 7)
for i in range(179, 183):
    px(i, 6, 7)
    px(i, 9, 7)
    px(i + 6, 6, 7)
    px(i + 6, 9, 7)
px(181, 4, 7)
px(180, 5, 7)
px(181, 5, 7)
px(180, 10, 7)
px(181, 10, 7)
px(181, 11, 7)
px(186, 4, 7)
px(186, 5, 7)
px(187, 5, 7)
px(186, 10, 7)
px(187, 10, 7)
px(186, 11, 7)

for i in range(192, 208):
    for z in range(16):
        px(i, z, 0)

for i in range(208, 213):
    for z in range(5, 11):
        px(i, z, 90)
for i in range(213, 219):
    for z in range(11):
        px(i, z, 90)
px(218, 9, 36)
px(217, 10, 36)
px(218, 10, 36)

for i in range(224, 229):
    for z in range(5, 11):
        px(i, z, 90)
for i in range(229, 235):
    for z in range(5, 16):
        px(i, z, 90)
px(233, 5, 36)
px(234, 5, 36)
px(234, 6, 36)

for i in range(5, 11):
    for z in range(21, 32):
        px(i, z, 90)
for i in range(11, 16):
    for z in range(21, 27):
        px(i, z, 90)
px(5, 21, 36)
px(6, 21, 36)
px(5, 22, 36)

for i in range(27, 32):
    for z in range(21, 27):
        px(i, z, 90)
for i in range(21, 27):
    for z in range(16, 27):
        px(i, z, 90)
px(21, 25, 36)
px(21, 26, 36)
px(22, 26, 36)

px(41, 17, 10)
px(42, 17, 10)
px(40, 18, 10)
px(41, 18, 10)
px(39, 19, 10)
px(40, 19, 10)
for i in range(20, 28):
    for z in range(34, 46):
        px(z, i, 1)
px(34, 20, 36)
px(34, 27, 36)
px(45, 20, 36)
px(45, 27, 36)

px(52, 20, 28)
px(53, 20, 28)
px(54, 20, 28)
px(57, 20, 28)
px(58, 20, 28)
px(59, 20, 28)
for i in range(51, 61):
    for z in range(21, 24):
        px(i, z, 28)
for i in range(52, 60):
    px(i, 24, 28)
for i in range(53, 59):
    px(i, 25, 28)
for i in range(54, 58):
    px(i, 26, 28)
px(55, 27, 28)
px(56, 27, 28)

sheet = {}
colors = {}
for tile in range(19):
    tx = (tile % 15) * _TILE
    ty = (tile // 15) * _TILE
    codes = []
    data = bytearray(_TILE * _TILE // 4)  # 2bpp: 4 pixels per byte
    for y in range(_TILE):
        for x in range(_TILE):
            slot = grid[(ty + y) * _W + tx + x]
            if not slot:
                continue  # transparent: the destination shows through
            if slot not in codes:
                if len(codes) >= 3:
                    raise ValueError("snake tile has too many colors")
                codes.append(slot)
            v = codes.index(slot) + 1
            bit = (y * _TILE + x) * 2
            data[bit >> 3] |= v << (6 - (bit & 7))
    sheet[tile] = (_TILE, _TILE, bytes(data))
    colors[tile] = tuple(codes)
vr("snk.sheet", sheet)
vr("snk.colors", colors)
del grid
del px
