"""Local, optional Windows click feedback. No system sound fallback."""

from pathlib import Path

try:
    import winsound
except ImportError:
    winsound = None


class ClickSound:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._started = False
        self._closed = False

    def play(self):
        if self._closed or winsound is None:
            return
        try:
            if self.path.is_file():
                flags = winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
                winsound.PlaySound(str(self.path), flags)
                self._started = True
        except (OSError, RuntimeError, ValueError):
            pass

    def close(self):
        self._closed = True
        if self._started and winsound is not None:
            self._started = False
            try:
                winsound.PlaySound(None, 0)
            except (OSError, RuntimeError, ValueError):
                pass
