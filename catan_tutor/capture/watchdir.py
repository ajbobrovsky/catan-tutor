"""Directory-watching capture: analyze the newest screenshot dropped into a folder.

Useful as a zero-permission fallback: press F12 in Steam (or any screenshot hotkey)
and the tutor picks the file up. Also handy for replaying saved frames in tests.
"""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image

from .base import CaptureError, Capturer, Frame

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class WatchDirCapturer(Capturer):
    name = "watchdir"

    def __init__(self, directory: str | Path, poll_s: float = 0.5, timeout_s: float = 0):
        self.directory = Path(directory).expanduser()
        self.poll_s = poll_s
        self.timeout_s = timeout_s
        self._seen: set[Path] = set()

    def start(self) -> None:
        if not self.directory.is_dir():
            raise CaptureError(f"Not a directory: {self.directory}")
        # Ignore files already present so we only react to new screenshots.
        self._seen = set(self._images())

    def _images(self):
        return sorted(
            (p for p in self.directory.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES),
            key=lambda p: p.stat().st_mtime,
        )

    def grab(self) -> Frame:
        deadline = time.time() + self.timeout_s if self.timeout_s else None
        while True:
            new = [p for p in self._images() if p not in self._seen]
            if new:
                path = new[-1]
                self._seen.update(new)
                # Wait a beat so the writer has finished the file.
                time.sleep(0.2)
                try:
                    img = Image.open(path).convert("RGB")
                except OSError as e:
                    raise CaptureError(f"Could not read {path}: {e}") from e
                return Frame(image=img, source=f"{self.name}:{path.name}")
            if deadline and time.time() > deadline:
                raise CaptureError("No new screenshot appeared")
            time.sleep(self.poll_s)
