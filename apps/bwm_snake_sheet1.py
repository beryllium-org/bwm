_W = 240
_H = 32
grid = bytearray(_W * _H)
for i in range(len(grid)):
    grid[i] = S_FIELD


def px(x, y, c):
    slot = COL[c]
    if slot == S_EYE1:
        slot = S_EYE2
    grid[y * _W + x] = slot


for i in range(21, 27):
    px(i, 2, 90)
for i in range(20, 28):
    px(i, 3, 90)
    px(i, 4, 90)
for i in range(20, 28):
    px(i, 9, 90)
for i in range(19, 29):
    px(i, 7, 90)
    px(i, 8, 90)
for i in range(5, 7):
    px(19, i, 90)
    px(20, i, 90)
    px(21, i, 38)
    px(22, i, 39)
    px(23, i, 90)
    px(24, i, 90)
    px(25, i, 39)
    px(26, i, 39)
    px(27, i, 90)
    px(28, i, 90)
for i in range(10, 16):
    for z in range(21, 27):
        px(z, i, 90)

for i in range(36, 42):
    px(i, 3, 90)
    px(i, 12, 90)
for i in range(35, 43):
    px(i, 4, 90)
    px(i, 11, 90)
for i in [5, 6, 9, 10]:
    px(34, i, 90)
    px(35, i, 90)
    px(36, i, 90)
    px(37, i, 39)
    px(38, i, 39)
    for z in range(39, 48):
        px(z, i, 90)
for i in range(7, 9):
    for z in range(34, 48):
        px(z, i, 90)

for i in range(55, 60):
    px(i, 3, 90)
    px(i, 12, 90)
for i in range(54, 61):
    px(i, 4, 90)
    px(i, 11, 90)
for i in [5, 6, 9, 10]:
    for z in range(48, 57):
        px(z, i, 90)
    px(57, i, 39)
    px(58, i, 39)
    px(59, i, 90)
    px(60, i, 90)
    px(61, i, 90)
for i in range(7, 9):
    for z in range(48, 62):
        px(z, i, 90)

for i in range(14):
    for z in range(69, 75):
        px(z, i, 90)
for i in range(7, 12):
    px(67, i, 90)
    px(76, i, 90)
for i in range(6, 13):
    px(68, i, 90)
    px(75, i, 90)
px(69, 9, 39)
px(70, 9, 39)
px(69, 10, 39)
px(70, 10, 39)
px(73, 9, 39)
px(74, 9, 39)
px(73, 10, 39)
px(74, 10, 39)

for i in range(16):
    for z in range(85, 91):
        px(z, i, 90)

for i in range(5, 11):
    for z in range(96, 112):
        px(z, i, 90)

for i in range(14):
    for z in range(117, 123):
        px(z, i, 90)
for i in range(118, 122):
    px(i, 14, 90)

for i in range(5, 11):
    for z in range(128, 141):
        px(z, i, 90)
for i in range(6, 10):
    px(141, i, 90)

for i in range(6, 10):
    px(146, i, 90)
for i in range(5, 11):
    for z in range(147, 160):
        px(z, i, 90)

for i in range(166, 170):
    px(i, 2, 90)
for i in range(3, 16):
    for z in range(165, 171):
        px(z, i, 90)
