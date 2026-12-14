"""CLI entry point: capture loop -> change detection -> Claude analysis -> UI."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time

import anthropic

from . import __version__
from .analyzer import DEFAULT_MODEL, Analyzer
from .capture import CaptureError, make_capturer
from .frames import ChangeDetector
from .session import SessionLog


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="catan-tutor", description="Real-time Catan coach for Catan Universe")
    p.add_argument("--backend", choices=["auto", "portal", "x11", "watchdir"], default="auto",
                   help="Screen capture backend (auto: portal on Wayland, x11 otherwise)")
    p.add_argument("--source", choices=["window", "monitor", "any"], default="window",
                   help="What the portal picker offers (default: pick the Catan Universe window)")
    p.add_argument("--monitor", type=int, default=1, help="Monitor index for the x11 backend")
    p.add_argument("--watch-dir", help="Directory to watch for new screenshots (watchdir backend)")
    p.add_argument("--interval", type=float, default=1.0, help="Seconds between frame checks")
    p.add_argument("--min-gap", type=float, default=2.0, help="Minimum seconds between two analyses")
    p.add_argument("--settle", type=float, default=0.4, help="Seconds the screen must hold still before analysis")
    p.add_argument("--threshold", type=float, default=4.0, help="Change score (0-255) needed to re-analyze")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default="low",
                   help="Reasoning effort; low is fastest and fine for most turns")
    p.add_argument("--thinking", choices=["adaptive", "between_tools"], default="adaptive",
                   help="between_tools disables reasoning for the fastest answers (Claude Sonnet 5.5 only)")
    p.add_argument("--overlay", action="store_true", help="Show a GTK window with the advice instead of the terminal dashboard")
    p.add_argument("--save-frames", action="store_true", help="Save every analyzed frame into the session folder")
    p.add_argument("--sessions-dir", default="sessions")
    p.add_argument("--once", action="store_true", help="Analyze a single frame and exit")
    p.add_argument("--dry-run", action="store_true", help="Capture one frame to dry-run.png without calling Claude")
    p.add_argument("--version", action="version", version=f"catan-tutor {__version__}")
    return p.parse_args(argv)


def settle(capturer, first, detector, settle_s: float, max_wait_s: float):
    """Wait until the screen stops changing (end of an animation), returning the newest frame."""
    frame = first
    deadline = time.time() + max_wait_s
    while time.time() < deadline:
        time.sleep(settle_s)
        try:
            nxt = capturer.grab()
        except CaptureError:
            return frame
        if detector.score(frame.image, nxt.image) < detector.threshold:
            return nxt
        frame = nxt
    return frame


def tutor_loop(args, capturer, analyzer, ui, log, stop: threading.Event):
    detector = ChangeDetector(threshold=args.threshold)
    last_analysis = 0.0
    result = None
    while not stop.is_set():
        try:
            frame = capturer.grab()
        except CaptureError as e:
            ui.show(None, f"capture error: {e}")
            if stop.wait(args.interval):
                break
            continue

        changed, score = detector.changed(frame.image)
        wait_left = args.min_gap - (time.time() - last_analysis)
        if not args.once and (not changed or wait_left > 0):
            if not changed:
                why = "screen unchanged"
            else:
                why = f"screen changed, re-analyzing in {wait_left:.0f}s"
            ui.show(None, f"{why} (score {score:.1f})")
            if stop.wait(min(args.interval, max(wait_left, 0.1)) if changed else args.interval):
                break
            continue

        # Let animations finish so we analyze the settled screen, not a mid-transition frame.
        frame = settle(capturer, frame, detector, args.settle, max_wait_s=1.5)
        ui.show(None, f"analyzing frame (change score {score:.1f})...")
        try:
            result = analyzer.analyze(frame, on_headline=getattr(ui, "preview", None))
        except anthropic.AuthenticationError:
            ui.show(None, "authentication failed: run `ant auth login` or set ANTHROPIC_API_KEY")
            stop.set()
            break
        except anthropic.RateLimitError:
            ui.show(None, "rate limited, backing off 30s")
            stop.wait(30)
            continue
        except anthropic.APIStatusError as e:
            ui.show(None, f"API error {e.status_code}: {e.message}")
            stop.wait(args.interval)
            continue
        except anthropic.APIConnectionError as e:
            ui.show(None, f"network error: {e}")
            stop.wait(args.interval)
            continue
        except anthropic.APIError as e:
            ui.show(None, f"analysis failed: {e}")
            stop.wait(args.interval)
            continue

        detector.mark_analyzed(frame.image)
        last_analysis = time.time()
        log.record(frame, result)
        ui.show(result, f"took {result.latency_s:.1f}s; watching for changes", frame_time=frame.captured_at)
        if args.once:
            break
        # No sleep here: if the screen moved on during inference, the next pass catches it at once.
    return result


NO_CREDS_MSG = """error: no Anthropic credentials found.
Sign in with Anthropic's CLI (note: /usr/bin/ant is Apache Ant, a different tool):
  mkdir -p ~/.local/share/anthropic-cli
  curl -fsSL https://github.com/anthropics/anthropic-cli/releases/download/v2.18.0/ant_2.18.0_linux_amd64.tar.gz \\
    | tar -xz -C ~/.local/share/anthropic-cli ant
  ~/.local/share/anthropic-cli/ant auth login
or create a key at https://platform.claude.com/settings/keys and run:
  export ANTHROPIC_API_KEY=sk-ant-..."""


def has_credentials(client: anthropic.Anthropic) -> bool:
    return bool(client.api_key or client.auth_token or getattr(client, "credentials", None))


def main(argv=None) -> int:
    args = parse_args(argv)
    if not args.dry_run:
        client = anthropic.Anthropic(timeout=90.0)
        if not has_credentials(client):
            print(NO_CREDS_MSG, file=sys.stderr)
            return 3
    try:
        capturer = make_capturer(args.backend, source=args.source, monitor=args.monitor, directory=args.watch_dir)
    except CaptureError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    print(f"Starting capture via {capturer.name} backend...", file=sys.stderr)
    if capturer.name == "portal":
        print("A screen-share dialog will appear: choose the Catan Universe window.", file=sys.stderr)
    try:
        capturer.start()
    except CaptureError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if args.dry_run:
        try:
            frame = capturer.grab()
            frame.image.save("dry-run.png")
            print(f"Captured {frame.image.size[0]}x{frame.image.size[1]} frame -> dry-run.png")
            return 0
        finally:
            capturer.stop()

    analyzer = Analyzer(model=args.model, effort=args.effort, client=client, thinking=args.thinking)
    log = SessionLog(args.sessions_dir, save_frames=args.save_frames)
    stop = threading.Event()

    try:
        if args.overlay:
            from .ui.overlay import OverlayUI

            ui = OverlayUI()
            worker = threading.Thread(target=tutor_loop, args=(args, capturer, analyzer, ui, log, stop), daemon=True)
            worker.start()
            ui.run(on_close=stop.set)
            stop.set()
        else:
            from .ui.terminal import TerminalUI

            with TerminalUI() as ui:
                tutor_loop(args, capturer, analyzer, ui, log, stop)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        capturer.stop()
        log.close()
        print(f"Session saved to {log.dir} ({log.count} analyses)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
