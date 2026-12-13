# BWM input schemes

Apps declare what input they want; the window manager maps whatever the
board physically has onto it. An app never sees a device — only logical
actions. The request is one string:

    win.scheme = "directional+ok"     # default
    win.scheme = "selector"

## Logical actions

| action     | meaning                                        |
|------------|------------------------------------------------|
| `up/down/left/right` | directional movement                 |
| `ok`       | primary pick / activate                        |
| `alt`      | second action on the same pick (e.g. delete)   |
| `back`     | go back one level (apps quit at their root)    |

WM chords never reach apps: `Ctrl+P` (0x10) toggles overview/fullscreen,
`Ctrl+Q` (0x11) closes the focused app, and `Ctrl+Space` (0x24 0x20 on the
T-Deck) or `Alt+L` (0x1B 0x6C; cardputer only, the T-Deck has no Alt)
locks/unlocks BWM.
While locked, every event except the unlock chord is discarded. Ctrl-C (0x03)
is not a WM chord: keyboard/full apps receive the raw key name `ctrl_c`. On
the T-Deck there is no Ctrl key: the tdeckVT-style `$` compose produces Ctrl
(`$`+`P` sends 0x10, `$`+`Q` sends 0x11); on other boards the chords are the
literal Ctrl combinations. In graphics mode the driver passes `$`+`P`
through, keeping the substitution cheat sheet text-mode only. `Ctrl+Space`
on the T-Deck reaches BWM as the two bytes `0x24 0x20` because Space is not
in the driver's compose substitution table.

## Schemes

| scheme           | delivered actions                                     |
|------------------|-------------------------------------------------------|
| `none`           | nothing (info display)                                |
| `selector`       | `ok`, `alt`, `back`                                   |
| `directional`    | `up/down/left/right`, `back`                          |
| `directional+ok` | `up/down/left/right`, `ok`, `back` (default)          |
| `directional+precise` | `up/down/left/right`, `ok`, `back` + raw `("tap", x, y)` with screen position; swipes are not accepted |
| `directional+touch` | `up/down/left/right` from swipes, `back` from two-finger tap, and raw `("tap", x, y)` for the app to hit-test itself (no automatic `ok`: a tap may just move the focus) |
| `mouse`          | raw `("mouse", dx, dy, clicks)` samples               |
| `touch`          | raw gesture names (`tap`, `swipe_left`, ...)          |
| `keyboard`       | raw key names (`"a"`, `"return"`, `"ctrl_c"`, ...)  |
| `full`           | all three raw streams at once                         |

Raw streams: keyboard keys are single names (`up`, `down`, `left`,
`right`, `return`, `escape`, `backspace`, `space`, `ctrl_c`, or one printable
character); mouse samples are `(dx, dy, clicks)` velocity-scaled deltas
plus click count; touch events are gesture names.

## Duplication principle

Every scheme maps **each physical source the board has** onto the logical
actions it makes sense for. A selector app on a full board accepts the
trackball click, Enter and a tap as `ok`; backspace and space as `alt`.
A directional+ok app gets directions from the trackball, the arrows, wasd,
hjkl and swipes alike. Sources the board lacks are simply absent — nothing
else changes.

## Mapping matrices

Keyboard key -> action, per scheme family:

| key                  | directional* | selector | keyboard/full |
|----------------------|--------------|----------|---------------|
| arrows, wasd, hjkl   | direction    | —        | raw key name  |
| Enter                | `ok`         | `ok`     | raw           |
| space                | `ok`         | `alt`    | raw           |
| Backspace/Delete     | `back`       | `alt`    | raw           |
| Escape               | `back`       | `back`   | raw           |
| any printable        | —            | —        | raw           |

(Ctrl+P, Ctrl+Q, Ctrl+Space and Alt+L are extracted before mapping, always; Ctrl-C is not.)

Trackball -> action:

| source            | directional* | selector | mouse/full |
|-------------------|--------------|----------|------------|
| dx (velocity)     | `left`/`right` | —      | raw sample |
| dy (velocity)     | `up`/`down`    | —      | raw sample |
| click             | `ok`           | `ok`   | raw sample |

Touch -> action:

| gesture       | directional* | selector | touch/full | directional+touch |
|---------------|--------------|----------|------------|-------------------|
| tap           | `ok`         | `ok`     | raw name   | raw `("tap", x, y)` |
| swipe up/down | `up`/`down`  | —        | raw name   | `up`/`down` |
| swipe left/right | `left`/`right` | —    | raw name   | `left`/`right` |
| two-finger tap| `back`       | `back`   | raw name   | `back` |

directional* = `directional` and `directional+ok` (identical direction
mapping; `directional` just omits `ok`). All directional schemes also
accept the page keys: `q`/`e` deliver `pgup`/`pgdn` (Menu pages by one
screen); on touch, left/right swipes stay directions.

## Touch-first boards

A board with a touch panel and one or two buttons can navigate every
stock app without a keyboard: `directional+touch` apps (the launcher)
map a tap onto the row or softkey under the finger — tapping a selected
row or the RUN key fires it, tapping elsewhere moves the selection —
swipes move the focus, and a two-finger tap goes back. Plain
`directional+ok` apps already work: taps are `ok`, swipes are
directions, two-finger tap is `back`.

## Velocity scaling

Trackball deltas are accumulated; one action fires per `STEP` (3.0) units
of carry, at most `CAP` (6) actions per poll and axis. A full flick
(~14 units) therefore pans ~4 steps; a slow roll pans one step at a time.
Sub-threshold carry survives between polls, so a scroll can be left
mid-way and continued without losing distance.
