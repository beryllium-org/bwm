# BWM .desktop app discovery

The launcher scans `/etc/share/applications/*.desktop` at startup and on
a `back` (rescan). The format follows the freedesktop Desktop Entry spec,
restricted to what an embedded WM can honor, plus one BWM extension.

## Example

    [Desktop Entry]
    Type=Application
    Name=Files
    Exec=bwm_files
    Icon=folder
    X-BWM-Input=directional+ok
    Categories=System;FileManager

## Field semantics

| key           | required | semantics                                                    |
|---------------|----------|--------------------------------------------------------------|
| `[Desktop Entry]` | yes  | only this section is read; later sections are ignored        |
| `Type`        | no       | must be `Application` when present; anything else skips the file |
| `Name`        | yes      | display name; the file is skipped without it                 |
| `Exec`        | yes      | executable name, first token only (no args, no %-codes)      |
| `Icon`        | no       | reserved; rendered as text when space allows                 |
| `Comment`     | no       | reserved                                                     |
| `Categories`  | no       | reserved for future filtering                                |
| `NoDisplay`   | no       | `true` skips the entry                                       |
| `Hidden`      | no       | `true` skips the entry                                       |
| `X-BWM-Input` | no       | BWM extension: the input scheme the app requests             |
|               |          | (`docs/input-schemes.md`); defaults to `directional+ok`      |

Parsing rules: case-insensitive keys; first value wins (localized
`Name[xx]` keys are ignored); surrounding quotes stripped; `#` comments
and blank lines skipped; `TryExec`, `Terminal`, `OnlyShowIn` and friends
are ignored rather than fatal.

## Launch resolution

`Exec` is a bare name (no path, no arguments). The WM spawns the app as a
Micro process and resolves the name against, in order:

    /bin/<Exec>.py
    /bin/bwm/<Exec>.py

The first existing regular file wins; if none exists the launcher shows
"no app called <name>" and the entry stays launchable (device state may
change between attempts). A BWM app is a plain `.py` Micro process with
`setup(win)` / `tick(win)`; a script that must run standalone in a
terminal is not a window app and does not belong in `Exec`.

Entries are listed in a fixed order: Files, Help and
System Status first, then every other entry alphabetically by `Name`
(matched on `Name` or `Exec`, so display renames do not disturb the
order). Invalid or incomplete files are skipped silently, and rescan
replaces the whole list.
