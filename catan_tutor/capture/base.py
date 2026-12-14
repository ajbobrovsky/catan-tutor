"""Common capture types."""

from __future__ import annotations

import io
import time
from dataclasses import dataclass, field

from PIL import Image


@dataclass
class Frame:
    image: Image.Image
    captured_at: float = field(default_factory=time.time)
    source: str = ""

    def to_png_bytes(self, max_side: int = 1568) -> bytes:
        """Encode as PNG, downscaling so the longest side is at most max_side.

        1568px is the largest size the Claude API uses without further downscaling,
        so sending more pixels costs upload time but no extra accuracy.
        """
        img = self.image
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        w, h = img.size
        scale = max(w, h) / max_side
        if scale > 1:
            img = img.resize((round(w / scale), round(h / scale)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()


class CaptureError(RuntimeError):
    pass


class Capturer:
    """Interface every backend implements."""

    name = "base"

    def start(self) -> None:  # pragma: no cover - interface
        pass

    def grab(self) -> Frame:  # pragma: no cover - interface
        raise NotImplementedError

    def stop(self) -> None:  # pragma: no cover - interface
        pass

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()
