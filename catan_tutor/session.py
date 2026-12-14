"""Persist each analysis (and optionally frames) so a game can be reviewed later."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .analyzer import AnalysisResult
from .capture.base import Frame


class SessionLog:
    def __init__(self, root: str | Path = "sessions", save_frames: bool = False):
        self.dir = Path(root) / time.strftime("%Y%m%d-%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.save_frames = save_frames
        self._log = (self.dir / "analyses.jsonl").open("a")
        self.count = 0

    def record(self, frame: Frame, result: AnalysisResult) -> None:
        self.count += 1
        if self.save_frames:
            frame.image.save(self.dir / f"frame-{self.count:04d}.png")
        entry = {
            "n": self.count,
            "captured_at": frame.captured_at,
            "latency_s": round(result.latency_s, 2),
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cache_read_tokens": result.cache_read_tokens,
            "analysis": result.analysis.model_dump(),
        }
        self._log.write(json.dumps(entry) + "\n")
        self._log.flush()

    def close(self) -> None:
        self._log.close()
