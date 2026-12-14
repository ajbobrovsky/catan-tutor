# Roadmap

Status as of 2026-12-14. The tutor is a working end-to-end prototype: it has coached real
Catan Universe games (see `sessions/` logs from 2026-12-09) with 6-9 s per analysis and the
prompt cache hitting on every call. The items below are what keeps it from being reliable.

## Shortcomings

### 1. No evaluation set
There is no collection of saved frames with known-good board readings, so a prompt change
cannot be measured, only eyeballed.

- Record a full game with `--save-frames`.
- Hand-label 10-20 frames: phase, my hand, VPs, opponent card counts, robber hex.
- Add a `tests/eval/` script that scores the current prompt against those labels
  (exact match for phase and counts, tolerance for confidence).

### 2. Hex-corner geometry is guessed
The model reads the HUD (hand, VPs, turn) well, but settlement advice such as
"the 9 ore / 6 wheat / 3 wood corner" names intersections it cannot locate precisely.
Read confidence sits at 0.6-0.8 during setup placement.

- Add Catan Universe board layout knowledge to `prompts.py` (hex grid orientation,
  where number tokens sit relative to a hex, how ports are drawn).
- Ask for the hex triple plus a screen-relative position so the advice is checkable.
- Consider a larger or cropped board image during `setup_placement` and `robber_placement`.

### 3. Opponent hand sizes read as 0
Opponents' resource card counts are usually reported as 0 even when visible, which weakens
robber targeting and trade advice.

- Document in the prompt exactly where Catan Universe shows each opponent's card count.
- Verify against the eval set in item 1.

### 4. Latency outliers
Most analyses take 6-9 s, but one setup-placement frame took 27 s with 2,700 output tokens.

- Cap `reasoning`, `alternatives` and `watch_out` lengths harder in the schema descriptions.
- Lower `max_tokens` from 4000 toward about 1500 and handle truncation gracefully.
- Try `--model claude-sonnet-5-5 --thinking between_tools` as the default for non-placement phases.

### 5. Session memory is shallow
The rolling log keeps eight one-line summaries. It loses the board state (who owns which
hexes, where roads are heading) that matters for medium-term strategy.

- Carry a compact structured board summary across calls instead of only prose lines.
- Let the model update it in the structured output.

### 6. Hidden information is never estimated
Development cards and opponents' exact hands are unknown, and the tutor makes no attempt to
track them from observed dice rolls and purchases.

- Track dice rolls and known production per player to estimate hands.
- Track dev card purchases and plays to estimate remaining knights and VP cards.

## Smaller items

- Overlay cannot stay on top under GNOME Wayland; document the second-monitor workaround
  more prominently or add a `--always-on-top` that works on X11.
- `settle()` hard-codes a 1.5 s maximum wait; expose it as a flag.
- Add an `--api-key` or `--profile` flag so switching between CLI auth and a key is explicit.
- Cost reporting at the end of a session (tokens in, tokens out, estimated dollars).

## Done

- 2026-12-09: capture via portal, X11, watchdir; change detection; streaming structured
  analysis with headline preview; terminal dashboard; GTK overlay; session logging; 12 tests.
- 2026-12-14: first commit; roadmap written; README flag table fixed.
