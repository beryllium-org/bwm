"""BWM settings persistence and audio playback.

Settings live as one key=value file under ~/.local/share/bwm/ -- the
same home-directory pattern the snake save files use. Every write
remounts the root rw itself (fs.open only remounts inside __enter__,
so the mkdirs would fail silently on a read-only FS otherwise) and
reports failures by printing and returning False, never by crashing the
caller.

Audio plays through the board's i2s device with audiocore.WaveFile,
like twm's player; every call is guarded so boards without i2s
degrade to a False return instead of an exception.
"""

try:
    import sys as _sys
    _be = _sys.modules.get("be")  # peek the running kernel; never import be
    # sys.modules["be"] is the be module (renderer peeks pv on it); .api
    # lives on the be class, so unwrap it here.
    _be = getattr(_be, "be", _be) if _be is not None else None
except ImportError:  # pragma: no cover
    _be = None

SOUNDS_ON = "sounds"
SOUND_DIR = "/usr/share/sounds"

_SAVE_DIR = "~/.local/share/bwm"
SETTINGS = "settings"

DEFAULTS = {
    "brightness": 80,
    "sounds": 1,
    "alarm_sound": SOUND_DIR + "/bwm_alarm.wav",
    "timer_sound": SOUND_DIR + "/bwm_timer.wav",
    "notification_sound": SOUND_DIR + "/bwm_notification.wav",
}


def _path(name):
    if _be is None:
        return None
    try:
        return _be.api.fs.resolve(_SAVE_DIR + "/" + name)
    except Exception:
        return None


def _dir():
    if _be is None:
        return None
    try:
        return _be.api.fs.resolve(_SAVE_DIR)
    except Exception:
        return None


def _ensure_dirs(path):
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


def load():
    """The persisted settings as a dict; defaults fill anything missing."""
    out = dict(DEFAULTS)
    path = _path(SETTINGS)
    if path is None:
        return out
    try:
        with _be.api.fs.open(path, "r") as fh:
            if fh is None:
                return out
            raw = fh.read()
    except Exception:
        return out
    if not raw:
        return out
    for line in str(raw).split("\n"):
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key in ("brightness", "sounds"):
            try:
                value = int(value)
            except ValueError:
                continue
        if key:
            out[key] = value
    return out


def save(settings):
    """Persist a settings dict; False on failure (an unwritable fs is fine)."""
    path = _path(SETTINGS)
    if path is None:
        print("config: no kernel fs to persist to")
        return False
    try:
        from storage import remount
    except ImportError:
        remount = None
    lines = []
    for key in sorted(settings):
        lines.append(str(key) + "=" + str(settings[key]))

    def _attempt():
        # remount raises "visible via USB" when MSC exports the fs; write
        # first so an already-writable fs never needs it.
        _ensure_dirs(_dir())
        # fs.open swallows its own open() OSError and returns None; raise
        # OSError so the caller's remount-and-retry catches it.
        with _be.api.fs.open(path, "w") as fh:
            if fh is None:
                raise OSError(30, "config: could not open settings for writing")
            fh.write("\n".join(lines) + "\n")

    try:
        try:
            _attempt()
        except OSError:
            if remount is None:
                raise
            remount("/", False)
            _attempt()
        return True
    except Exception as e:
        print("config: save failed:", e)
        return False
    finally:
        if remount is not None:
            try:
                remount("/", True)
            except Exception:
                pass


def brightness(settings=None):
    """The persisted backlight percentage, clamped to 1..100."""
    if settings is None:
        settings = load()
    try:
        val = int(settings["brightness"])
    except (KeyError, TypeError, ValueError):
        return DEFAULTS["brightness"]
    return max(1, min(100, val))


def sounds_on(settings=None):
    if settings is None:
        settings = load()
    return settings.get(SOUNDS_ON, 1) in (1, "1", True, "true", "on")


class Player:
    """twm-style wav player over the board's i2s device (lazily bound)."""

    def __init__(self):
        self._dev = None
        self._file = None
        self._wave = None

    def _bind(self):
        if self._dev is not None:
            return True
        try:
            self._dev = _be.devices["i2s"][0]
        except Exception:
            return False
        return self._dev is not None

    def play(self, path):
        """Play one wav file; stops the previous one. False on failure."""
        if not _be or not self._bind() or path is None:
            return False
        self.stop()
        try:
            from audiocore import WaveFile
        except ImportError:
            return False
        try:
            resolved = _be.api.fs.resolve(str(path))
            if resolved is None:
                return False
            self._file = open(resolved, "rb")
            self._wave = WaveFile(self._file)
            self._dev.play(self._wave)
            return True
        except Exception:
            self.stop()
            return False

    def stop(self):
        if self._dev is not None:
            try:
                self._dev.stop()
            except Exception:
                pass
        if self._wave is not None:
            try:
                self._wave.deinit()
            except Exception:
                pass
            self._wave = None
        if self._file is not None:
            try:
                self._file.close()
            except Exception:
                pass
            self._file = None
