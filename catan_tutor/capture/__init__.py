"""Screen capture backends and auto-selection."""

from __future__ import annotations

import os

from .base import CaptureError, Capturer, Frame
from .portal import PortalCapturer
from .watchdir import WatchDirCapturer
from .x11 import X11Capturer

__all__ = ["CaptureError", "Capturer", "Frame", "make_capturer", "PortalCapturer", "X11Capturer", "WatchDirCapturer"]


def make_capturer(backend: str = "auto", **kw) -> Capturer:
    if backend == "auto":
        backend = "portal" if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY") else "x11"
    if backend == "portal":
        return PortalCapturer(source=kw.get("source", "window"))
    if backend == "x11":
        return X11Capturer(monitor=kw.get("monitor", 1))
    if backend == "watchdir":
        if not kw.get("directory"):
            raise CaptureError("watchdir backend needs --watch-dir")
        return WatchDirCapturer(kw["directory"])
    raise CaptureError(f"Unknown capture backend: {backend}")
