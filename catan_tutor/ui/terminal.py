"""Rich terminal dashboard."""

from __future__ import annotations

from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

import time

from ..analyzer import AnalysisResult

PRIORITY_STYLE = {"urgent": "bold white on red", "normal": "bold green", "info": "cyan"}


def render(result: AnalysisResult | None, status: str, frame_time: float | None = None, preview: str | None = None) -> Group:
    if result is None and preview is None:
        return Group(Panel(Text(status, style="dim"), title="Catan Tutor", border_style="blue"))
    if preview is not None:
        head = Panel(Text(preview, style="bold white"), title="Incoming advice", border_style="magenta")
        rest = render(result, status, frame_time) if result is not None else Group(Text(status, style="dim"))
        return Group(head, rest)
    a = result.analysis
    adv, b = a.advice, a.board

    head = Text(a.advice.headline, style=PRIORITY_STYLE.get(adv.priority, "bold"))
    body = [head, Text(""), Text(adv.reasoning)]
    if adv.strategy:
        body += [Text(""), Text("Plan: " + adv.strategy, style="italic")]
    if adv.alternatives:
        body += [Text(""), Text("Alternatives:", style="bold")] + [Text("  - " + x) for x in adv.alternatives]
    if adv.watch_out:
        body += [Text(""), Text("Watch out:", style="bold yellow")] + [Text("  ! " + x, style="yellow") for x in adv.watch_out]
    title = f"Advice [{adv.priority}]"
    if frame_time:
        age = time.time() - frame_time
        title += f" - screen as of {time.strftime('%H:%M:%S', time.localtime(frame_time))} ({age:.0f}s ago)"
    advice_panel = Panel(Group(*body), title=title, border_style="green" if age_ok(frame_time) else "yellow")

    t = Table(show_header=True, header_style="bold", expand=True)
    t.add_column("Player")
    t.add_column("VP", justify="right")
    t.add_column("Cards", justify="right")
    t.add_column("Dev", justify="right")
    t.add_column("Knights", justify="right")
    t.add_column("Awards")
    t.add_column("Threat")
    r = b.me.resources
    me_hand = f"w{r.wood} b{r.brick} s{r.sheep} wh{r.wheat} o{r.ore}"
    awards = " ".join(x for x, f in (("Road", b.me.has_longest_road), ("Army", b.me.has_largest_army)) if f)
    t.add_row("You", str(b.me.victory_points), me_hand, str(b.me.dev_cards), str(b.me.knights_played), awards, "-", style="bold")
    for o in b.opponents:
        awards = " ".join(x for x, f in (("Road", o.has_longest_road), ("Army", o.has_largest_army)) if f)
        t.add_row(o.name, str(o.victory_points), str(o.resource_cards), str(o.dev_cards), str(o.knights_played), awards, o.threat_level)

    meta = (
        f"phase={b.phase}  my_turn={b.is_my_turn}  confidence={b.read_confidence:.2f}  "
        f"robber={b.robber_location or '?'}  |  {result.latency_s:.1f}s, "
        f"{result.input_tokens} in / {result.output_tokens} out, cache {result.cache_read_tokens}"
    )
    changes = Text("Change: " + (b.change_summary or "none"), style="dim")
    board_panel = Panel(Group(t, changes, Text(meta, style="dim")), title="Board", border_style="blue")
    return Group(advice_panel, board_panel, Text(status, style="dim"))


def age_ok(frame_time: float | None, limit_s: float = 20.0) -> bool:
    return frame_time is None or time.time() - frame_time < limit_s


class TerminalUI:
    def __init__(self):
        self._live = Live(render(None, "starting..."), refresh_per_second=4, screen=False)
        self._result: AnalysisResult | None = None
        self._frame_time: float | None = None

    def __enter__(self):
        self._live.__enter__()
        return self

    def __exit__(self, *exc):
        self._live.__exit__(*exc)

    def show(self, result: AnalysisResult | None, status: str, frame_time: float | None = None) -> None:
        if result is not None:
            self._result = result
            self._frame_time = frame_time
        self._live.update(render(self._result, status, self._frame_time))

    def preview(self, headline: str) -> None:
        """Show the headline the moment it streams in, before the full analysis lands."""
        self._live.update(render(self._result, "finishing analysis...", self._frame_time, preview=headline))

    def status(self, text: str) -> None:
        self.show(None, text)
