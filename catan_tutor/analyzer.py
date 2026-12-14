"""Send a frame to Claude and get a structured board reading + advice."""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable

import anthropic

from .capture.base import Frame
from .models import Analysis
from .prompts import SYSTEM_PROMPT, build_user_text

DEFAULT_MODEL = "claude-opus-5-5"
HISTORY_LIMIT = 8
HEADLINE_RE = re.compile(r'"headline"\s*:\s*"((?:[^"\\]|\\.)*)"')


@dataclass
class AnalysisResult:
    analysis: Analysis
    latency_s: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    raw_json: str
    error: str | None = None


@dataclass
class SessionMemory:
    """Rolling log of past readings so the tutor can track the game across frames."""

    entries: list[str] = field(default_factory=list)
    last_advice: str | None = None

    def add(self, a: Analysis) -> None:
        b = a.board
        opp = ", ".join(f"{o.name} {o.victory_points}VP" for o in b.opponents) or "no opponents read"
        r = b.me.resources
        line = (
            f"[{time.strftime('%H:%M:%S')}] phase={b.phase} me={b.me.victory_points}VP "
            f"hand=w{r.wood}/b{r.brick}/s{r.sheep}/wh{r.wheat}/o{r.ore} opponents=({opp}) "
            f"change={b.change_summary or 'none'} advice={a.advice.headline}"
        )
        self.entries.append(line)
        del self.entries[:-HISTORY_LIMIT]
        self.last_advice = a.advice.headline

    def log_text(self) -> str:
        return "\n".join(self.entries)


class Analyzer:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        effort: str = "low",
        client: anthropic.Anthropic | None = None,
        thinking: str = "adaptive",
    ):
        self.model = model
        self.effort = effort
        # "between_tools" turns reasoning off on Claude Sonnet 5.5 (no tools here, so no thinking at all).
        self.thinking = {"type": thinking}
        self.client = client or anthropic.Anthropic(timeout=90.0)
        self.memory = SessionMemory()

    def build_messages(self, png: bytes) -> list[dict]:
        return [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": base64.standard_b64encode(png).decode("ascii"),
                        },
                    },
                    {"type": "text", "text": build_user_text(self.memory.log_text(), self.memory.last_advice)},
                ],
            }
        ]

    def analyze(self, frame: Frame, on_headline: Callable[[str], None] | None = None) -> AnalysisResult:
        """Stream the analysis. on_headline fires as soon as the headline text is complete,
        typically a second or two before the rest of the JSON finishes."""
        png = frame.to_png_bytes()
        t0 = time.time()
        buf = ""
        announced = False
        with self.client.messages.stream(
            model=self.model,
            max_tokens=4000,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            thinking=self.thinking,
            output_config={"effort": self.effort},
            messages=self.build_messages(png),
            output_format=Analysis,
        ) as stream:
            for text in stream.text_stream:
                if announced or on_headline is None:
                    continue
                buf += text
                m = HEADLINE_RE.search(buf)
                if m:
                    announced = True
                    on_headline(json.loads('"' + m.group(1) + '"'))
            response = stream.get_final_message()
        latency = time.time() - t0
        if response.stop_reason == "refusal":
            raise anthropic.APIError(
                "Model declined to analyze this frame", request=None, body=None  # type: ignore[arg-type]
            )
        analysis = response.parsed_output
        if analysis is None:
            raise anthropic.APIError("No structured output in response", request=None, body=None)  # type: ignore[arg-type]
        self.memory.add(analysis)
        u = response.usage
        return AnalysisResult(
            analysis=analysis,
            latency_s=latency,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            raw_json=json.dumps(analysis.model_dump()),
        )
