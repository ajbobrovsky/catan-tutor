"""Cheap frame-change detection so we only pay for an analysis when the screen changed."""

from __future__ import annotations

from PIL import Image, ImageChops, ImageStat

THUMB = (48, 27)


def thumbnail(img: Image.Image) -> Image.Image:
    return img.convert("L").resize(THUMB, Image.BILINEAR)


def difference(a: Image.Image | None, b: Image.Image) -> float:
    """Mean absolute pixel difference (0-255) between two thumbnails. None -> max change."""
    if a is None:
        return 255.0
    diff = ImageChops.difference(a, b)
    return ImageStat.Stat(diff).mean[0]


class ChangeDetector:
    """Tracks the last analyzed thumbnail and answers 'is this frame worth analyzing?'."""

    def __init__(self, threshold: float = 4.0):
        self.threshold = threshold
        self._last: Image.Image | None = None

    def score(self, a: Image.Image, b: Image.Image) -> float:
        """Change score between two full-size frames."""
        return difference(thumbnail(a), thumbnail(b))

    def changed(self, img: Image.Image) -> tuple[bool, float]:
        thumb = thumbnail(img)
        score = difference(self._last, thumb)
        return score >= self.threshold, score

    def mark_analyzed(self, img: Image.Image) -> None:
        self._last = thumbnail(img)
