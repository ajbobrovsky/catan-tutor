"""X11 capture with mss (works on native X11 sessions; on Wayland only inside XWayland)."""

from __future__ import annotations

from PIL import Image

from .base import CaptureError, Capturer, Frame


class X11Capturer(Capturer):
    name = "x11"

    def __init__(self, monitor: int = 1):
        self.monitor = monitor
        self._sct = None

    def start(self) -> None:
        try:
            import mss
        except ImportError as e:
            raise CaptureError("pip install mss for X11 capture") from e
        try:
            self._sct = mss.mss()
        except Exception as e:
            raise CaptureError(f"Could not open X display: {e}") from e

    def grab(self) -> Frame:
        if self._sct is None:
            raise CaptureError("Capturer not started")
        mon = self._sct.monitors[min(self.monitor, len(self._sct.monitors) - 1)]
        shot = self._sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if img.getextrema() == ((0, 0), (0, 0), (0, 0)):
            raise CaptureError(
                "X11 capture returned an all-black frame. On Wayland, XWayland cannot see other "
                "windows: use --backend portal instead."
            )
        return Frame(image=img, source=self.name)

    def stop(self) -> None:
        if self._sct is not None:
            self._sct.close()
            self._sct = None
