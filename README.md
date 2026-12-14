# Catan Tutor

A real-time Settlers of Catan coach. It watches the Catan Universe window (Steam), reads the
board with Claude vision every few seconds, and tells you the single best move right now,
with reasoning, alternatives, and threats to watch.

## How it works

```
screen capture  ->  change detection  ->  Claude (vision + structured output)  ->  terminal / overlay
(portal/PipeWire)   (skip identical frames)  (board reading + advice JSON)        (rich dashboard or GTK)
```

- **Capture.** On Wayland (GNOME) it uses the xdg-desktop-portal ScreenCast API over PipeWire.
  A system picker appears once; choose the Catan Universe window. The grant is remembered, so
  later runs skip the picker. Native X11 sessions use `mss`. A `watchdir` backend analyzes any new
  screenshot dropped into a folder (for example Steam's F12 screenshots) and needs no permissions.
- **Change detection.** Frames are compared as 48x27 grayscale thumbnails. Only a visible change,
  and at most one analysis per `--min-gap` seconds, triggers a Claude call, which keeps the cost
  down while the opponents are thinking.
- **Analysis.** Each analyzed frame is sent to `claude-opus-5-5` with a cached system prompt of
  Catan Universe UI knowledge and strategy principles, plus a rolling log of the last eight
  readings so the tutor tracks the game over time. The reply is validated against the schema in
  `catan_tutor/models.py` (phase, your hand, opponents, robber, advice).
- **Output.** A rich terminal dashboard by default, or `--overlay` for a small GTK window you can
  park next to the game. Every analysis is appended to `sessions/<timestamp>/analyses.jsonl`.

## Setup (Fedora / GNOME Wayland)

System packages (already present on a default Fedora Workstation): `python3-gobject`,
`python3-dbus`, `pipewire-gstreamer`, `gstreamer1-plugins-base`, `gstreamer1-plugins-good`.

```bash
python3 -m venv --system-site-packages .venv   # system site packages expose gi/dbus to the venv
.venv/bin/pip install -e ".[x11,dev]"
# Sign in with Anthropic's CLI (the Java build tool is also called `ant`; keep both by
# installing Anthropic's to its own folder):
mkdir -p ~/.local/share/anthropic-cli
curl -fsSL https://github.com/anthropics/anthropic-cli/releases/download/v2.18.0/ant_2.18.0_linux_amd64.tar.gz \
  | tar -xz -C ~/.local/share/anthropic-cli ant
~/.local/share/anthropic-cli/ant auth login
# ...or skip the CLI and use a key from https://platform.claude.com/settings/keys:
# export ANTHROPIC_API_KEY=sk-ant-...
```

If Claude Code warns that its own `/login` is expiring, run `/login` there before continuing, or it
can switch to the Console sign-in and bill that organization.

## Run

```bash
# 1. Launch Catan Universe in Steam and get into a game (windowed or borderless works best).
# 2. In another terminal:
.venv/bin/catan-tutor                 # picker appears: choose the Catan Universe window
.venv/bin/catan-tutor --overlay       # GTK advice window instead of the terminal dashboard
.venv/bin/catan-tutor --once          # one analysis, then exit (good first test)
.venv/bin/catan-tutor --dry-run       # capture one frame to dry-run.png, no API call
.venv/bin/catan-tutor --backend watchdir --watch-dir ~/Pictures/Screenshots
```

Useful flags:

| Flag | Default | Meaning |
|---|---|---|
| `--interval` | 1 | seconds between frame checks |
| `--min-gap` | 2 | minimum seconds between two Claude calls |
| `--settle` | 0.4 | seconds the screen must hold still before a frame is analyzed |
| `--threshold` | 4.0 | change score (0-255) needed to re-analyze; lower = more sensitive |
| `--effort` | low | `medium`/`high` for tougher endgames, at the cost of latency |
| `--model` | claude-opus-5-5 | `claude-sonnet-5-5` or `claude-haiku-5-5` answer faster and cheaper |
| `--thinking` | adaptive | `between_tools` turns reasoning off for the fastest answers (Sonnet 5.5 only) |
| `--save-frames` | off | keep each analyzed PNG in the session folder |

Latency is dominated by output tokens (about 90 per second), so the schema is kept short, advice
comes before the board reading in the JSON, and the response streams: the headline is shown in
an "Incoming advice" panel as soon as it arrives, usually a second or two before the rest.
The fastest setup is:

```bash
.venv/bin/catan-tutor --model claude-sonnet-5-5 --thinking between_tools
```

The advice panel title shows the time of the screen it describes and how old that is.
Expect roughly one inference time (a few seconds) between a change and the advice; the panel border
turns yellow once the advice is more than 20 seconds old.

Rough cost: a 1568px frame is about 1,600 input tokens plus the cached prompt; a typical game
with 40-80 analyses costs on the order of a dollar or two at Opus 5.5 rates. Use `--effort low`
and a larger `--min-gap` to spend less.

## Development

```bash
.venv/bin/python -m pytest
```

Layout:

- `catan_tutor/capture/` - `portal.py` (Wayland), `x11.py`, `watchdir.py`
- `catan_tutor/frames.py` - change detection
- `catan_tutor/analyzer.py` - Claude call, session memory
- `catan_tutor/prompts.py` - system prompt (keep stable: it is prompt-cached)
- `catan_tutor/models.py` - structured output schema
- `catan_tutor/ui/` - terminal dashboard and GTK overlay
- `catan_tutor/__main__.py` - CLI and main loop

## Roadmap

See [ROADMAP.md](ROADMAP.md) for known shortcomings and planned work.

## Known limits

- The tutor only sees what is on screen. Hidden development cards and opponents' exact hands are
  estimated, never known.
- GNOME Wayland does not let apps force a window to stay on top. Put the overlay on a second
  monitor or run the game windowed.
- If the game is fullscreen in Proton, the portal picker may not list it; switch to borderless
  window mode in the game's settings, or share the whole monitor with `--source monitor`.
