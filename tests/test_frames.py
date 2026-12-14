from PIL import Image, ImageDraw

from catan_tutor.frames import ChangeDetector


def solid(color):
    return Image.new("RGB", (640, 360), color)


def test_first_frame_counts_as_change():
    d = ChangeDetector()
    changed, score = d.changed(solid("black"))
    assert changed and score == 255.0


def test_identical_frame_is_not_a_change():
    d = ChangeDetector()
    img = solid("gray")
    d.mark_analyzed(img)
    changed, score = d.changed(img.copy())
    assert not changed and score == 0.0


def test_small_ui_change_is_detected():
    d = ChangeDetector(threshold=1.0)
    base = solid("gray")
    d.mark_analyzed(base)
    other = base.copy()
    ImageDraw.Draw(other).rectangle((0, 300, 640, 360), fill="white")  # a card panel lit up
    changed, score = d.changed(other)
    assert changed and score > 1.0
