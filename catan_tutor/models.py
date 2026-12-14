"""Structured output models. Field order matters: the model writes JSON in schema order,
so advice (and its headline) comes first and can be shown while the board reading streams."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Phase = Literal[
    "not_in_game",
    "setup_placement",
    "my_turn_roll",
    "my_turn_build",
    "opponent_turn",
    "trade_offer",
    "robber_placement",
    "discard",
    "game_over",
    "unknown",
]


class Advice(BaseModel):
    headline: str = Field(description="At most 12 words, imperative: the single best move right now")
    priority: Literal["urgent", "normal", "info"] = Field(
        description="urgent = a decision is on screen now; normal = my turn guidance; info = opponent's turn"
    )
    reasoning: str = Field(description="One or two short sentences grounded in what is on the board")
    alternatives: list[str] = Field(default_factory=list, description="At most 2 other moves, a few words each")
    watch_out: list[str] = Field(default_factory=list, description="At most 2 threats, a few words each")
    strategy: str = Field("", description="At most 8 words: the medium-term plan")


class Resources(BaseModel):
    wood: int = 0
    brick: int = 0
    sheep: int = 0
    wheat: int = 0
    ore: int = 0

    def total(self) -> int:
        return self.wood + self.brick + self.sheep + self.wheat + self.ore


class Opponent(BaseModel):
    name: str = Field(description="Player name or color as shown on screen")
    victory_points: int = 0
    resource_cards: int = Field(0, description="Resource cards in hand, if visible")
    dev_cards: int = 0
    knights_played: int = 0
    has_longest_road: bool = False
    has_largest_army: bool = False
    threat_level: Literal["low", "medium", "high"] = "low"


class MyStatus(BaseModel):
    victory_points: int = 0
    resources: Resources = Field(default_factory=Resources)
    dev_cards: int = 0
    settlements: int = 0
    cities: int = 0
    roads: int = 0
    knights_played: int = 0
    has_longest_road: bool = False
    has_largest_army: bool = False
    ports: list[str] = Field(default_factory=list, description="Ports I own, e.g. '3:1', '2:1 ore'")


class BoardReading(BaseModel):
    """What the model could read from the screenshot."""

    phase: Phase
    is_my_turn: bool
    read_confidence: float = Field(ge=0, le=1, description="0-1 confidence in the reading")
    me: MyStatus = Field(default_factory=MyStatus)
    opponents: list[Opponent] = Field(default_factory=list)
    robber_location: str = Field("", description="Hex the robber sits on, e.g. '8 wheat', or empty")
    change_summary: str = Field("", description="One short sentence: what changed since the previous reading")


class Analysis(BaseModel):
    """Top-level structured response for one frame. Advice first so it streams out first."""

    advice: Advice
    board: BoardReading
