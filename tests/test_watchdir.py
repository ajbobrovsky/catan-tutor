import pytest
from PIL import Image

from catan_tutor.capture import CaptureError, make_capturer


def test_watchdir_picks_up_only_new_files(tmp_path):
    Image.new("RGB", (10, 10), "red").save(tmp_path / "old.png")
    cap = make_capturer("watchdir", directory=str(tmp_path))
    cap.start()
    cap.timeout_s = 0.3
    with pytest.raises(CaptureError):
        cap.grab()
    Image.new("RGB", (10, 10), "blue").save(tmp_path / "new.png")
    frame = cap.grab()
    assert frame.source.endswith("new.png")
    assert frame.image.getpixel((0, 0)) == (0, 0, 255)


def test_unknown_backend():
    with pytest.raises(CaptureError):
        make_capturer("nope")
