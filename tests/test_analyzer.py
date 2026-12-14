import base64
from types import SimpleNamespace

from PIL import Image

from catan_tutor.analyzer import Analyzer
from catan_tutor.capture.base import Frame
from catan_tutor.models import Advice, Analysis, BoardReading
from catan_tutor.prompts import SYSTEM_PROMPT


ANALYSIS = Analysis(
    advice=Advice(priority="normal", headline="Buy a development card.", reasoning="Nothing to build."),
    board=BoardReading(phase="my_turn_build", is_my_turn=True, read_confidence=0.9),
)


class FakeStream:
    """Mimics MessageStreamManager: yields the JSON in chunks, then the parsed message."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        text = ANALYSIS.model_dump_json()
        for i in range(0, len(text), 7):
            yield text[i : i + 7]

    def get_final_message(self):
        return SimpleNamespace(
            parsed_output=ANALYSIS,
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1500, output_tokens=200, cache_read_input_tokens=1200),
        )


class FakeMessages:
    def __init__(self):
        self.calls = []

    def stream(self, **kw):
        self.calls.append(kw)
        return FakeStream()


def make_analyzer():
    fake = FakeMessages()
    client = SimpleNamespace(messages=fake)
    return Analyzer(client=client), fake


def test_analyze_sends_image_and_cached_system_prompt():
    analyzer, fake = make_analyzer()
    frame = Frame(image=Image.new("RGB", (1920, 1080), "green"))
    seen = []
    result = analyzer.analyze(frame, on_headline=seen.append)

    assert seen == ["Buy a development card."]
    kw = fake.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["output_format"] is Analysis
    assert kw["thinking"] == {"type": "adaptive"}
    assert kw["system"][0]["text"] == SYSTEM_PROMPT
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    img_block = kw["messages"][0]["content"][0]
    assert img_block["type"] == "image"
    png = base64.standard_b64decode(img_block["source"]["data"])
    assert png.startswith(b"\x89PNG")
    assert result.analysis.advice.headline == "Buy a development card."
    assert result.cache_read_tokens == 1200


def test_memory_feeds_next_prompt():
    analyzer, fake = make_analyzer()
    frame = Frame(image=Image.new("RGB", (800, 600), "blue"))
    analyzer.analyze(frame)
    analyzer.analyze(frame)
    text = fake.calls[1]["messages"][0]["content"][1]["text"]
    assert "earlier readings" in text
    assert "Buy a development card." in text


def test_png_is_downscaled_to_api_limit():
    frame = Frame(image=Image.new("RGB", (3840, 2160), "red"))
    png = frame.to_png_bytes()
    img = Image.open(__import__("io").BytesIO(png))
    assert max(img.size) == 1568
