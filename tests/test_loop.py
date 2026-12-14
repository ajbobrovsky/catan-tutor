import threading
from types import SimpleNamespace

from PIL import Image

from catan_tutor.__main__ import parse_args, settle, tutor_loop
from catan_tutor.frames import ChangeDetector
from catan_tutor.capture.base import Frame


class FakeCapturer:
    """Yields a scripted sequence of frames, repeating the last one."""

    def __init__(self, frames):
        self.frames = list(frames)
        self.grabs = 0

    def grab(self):
        self.grabs += 1
        f = self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]
        return Frame(image=f)


class FakeAnalyzer:
    def __init__(self):
        self.frames = []

    def analyze(self, frame, on_headline=None):
        self.frames.append(frame)
        from catan_tutor.models import Advice, Analysis, BoardReading

        a = Analysis(
            board=BoardReading(phase="trade_offer", is_my_turn=False, read_confidence=0.9),
            advice=Advice(priority="urgent", headline="Decline.", reasoning="Feeds the leader."),
        )
        return SimpleNamespace(analysis=a, latency_s=0.01, input_tokens=1, output_tokens=1, cache_read_tokens=0, raw_json="{}")


class FakeUI:
    def __init__(self):
        self.calls = []

    def show(self, result, status, frame_time=None):
        self.calls.append((result, status, frame_time))


class FakeLog:
    def __init__(self):
        self.records = []

    def record(self, frame, result):
        self.records.append(frame)


def solid(c):
    return Image.new("RGB", (320, 180), c)


def test_settle_returns_newest_frame_once_screen_holds_still():
    mid, final = solid("gray"), solid("white")
    cap = FakeCapturer([mid, final, final])
    det = ChangeDetector(threshold=4.0)
    f = settle(cap, Frame(image=solid("black")), det, settle_s=0.01, max_wait_s=1.0)
    assert f.image.getpixel((0, 0)) == (255, 255, 255)


def test_loop_analyzes_settled_frame_and_reports_frame_time():
    cap = FakeCapturer([solid("black"), solid("white"), solid("white")])
    analyzer, ui, log = FakeAnalyzer(), FakeUI(), FakeLog()
    args = parse_args(["--once", "--settle", "0.01"])
    tutor_loop(args, cap, analyzer, ui, log, threading.Event())
    assert len(analyzer.frames) == 1
    assert analyzer.frames[0].image.getpixel((0, 0)) == (255, 255, 255)
    final = ui.calls[-1]
    assert final[0] is not None and final[2] is not None
    assert len(log.records) == 1
