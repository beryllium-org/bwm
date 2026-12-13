# Beryllium OS Micro coding standards (binding for all BWM code)

These are the standards of Beryllium OS Micro (`~/git/Beryllium/Micro`). All BWM
code that runs on-device MUST follow them.

## Process and shell integration

- Every on-device entry point starts with `rename_process("<name>")`, then
  `vr("opts", be.api.xarg())`, then `be.api.setvar("return", "1")` as the
  default failure value, and sets `"0"` on every success path.
- Container storage via `vr()`/`vra()`/`vrp()`; no module-level mutable globals
  for state that must survive parking — park/unpark round-trips state through
  `vr()`.
- `be.api.xarg()` returns `{"o": {...}, "w": [...]}`; leading dashes are
  stripped but `=` is not split: `--path=foo rest` yields
  `o == {"path=foo": "rest"}`, while a quoted `"--path=foo"` lands in `w`.
  Only bare `-k value` pairs give clean `o["k"]` entries. Verify against
  the lexer's xarg implementation before relying on parsing details.

## Filesystem

- NEVER use builtin `open()` in on-device code. Use `be.api.fs.open(path, mode)`:
  it resolves `~`/`&`/relative paths and handles the read-only-root remount for
  `w`/`a` modes. It returns `None` on OSError instead of raising — always check
  the handle before use.
- Listing: `be.api.fs.listdir()`; type checks: `be.api.fs.isdir()` (0=file,
  1=dir, 2=missing).

## Output and errors

- User-facing output through `term.write()` (or `term.nwrite()`); kernel-log
  style lines via `dmtex()`.
- Errors requiring user action: print a plain sentence, not a traceback.
- Exit value: `be.api.setvar("return", "0")` on success.

## Display takeover

Boards with a builtin display have a `ttyDISPLAY0` console, registered at boot
DISABLED (screen off, `root_group=None`, brightness 0). To take it over:
snapshot its `enabled` property, `enable()` it, set `term.console` and
`pv[0]["console_active"]` to it; on exit restore the previous console and call
`disable()` ONLY if it was disabled before the takeover. Boards without a
builtin display lack the `ttyDISPLAY0` key — degrade gracefully, never fail.

## Hardware import discipline

- `bwm/core.py` and `bwm/actions.py` must be importable under CPython (host
  testable): no `board`/`displayio`/`vectorio`/`microcontroller` imports there.
- displayio imports are confined to `bwm/widgets.py` and `bwm/renderer.py` and
  are done lazily (inside functions or guarded), so the package can still be
  imported in host tests without hardware.
- No `asyncio`, no threads; cooperative scheduling only.

## Style

- Python compatible with CircuitPython 9.x/10.x semantics (no walrus in
  comprehensions-heavy hot paths is fine, but keep it simple; no dataclasses,
  no f-string spec tricks beyond basic f-strings).
- Comments: only where the code is not self-explanatory. No comment spam.
- Modules start with a one-line docstring saying what the module is.
