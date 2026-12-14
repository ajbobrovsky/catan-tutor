"""Small GTK4 window showing the latest advice, meant to sit next to the game."""

from __future__ import annotations

import threading

from ..analyzer import AnalysisResult

CSS = b"""
window { background: rgba(20, 20, 24, 0.95); }
label { color: #eaeaea; }
.headline { font-size: 20px; font-weight: bold; }
.urgent { color: #ff6b6b; }
.normal { color: #7bd88f; }
.info { color: #7fc8ff; }
.dim { color: #9a9a9a; font-size: 11px; }
"""


class OverlayUI:
    """Runs the GTK main loop in the calling thread; show() is thread-safe."""

    def __init__(self, title: str = "Catan Tutor"):
        import gi

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gdk, GLib, Gtk

        self.GLib, self.Gtk = GLib, Gtk
        self.app = Gtk.Application(application_id="dev.catan_tutor.overlay")
        self.app.connect("activate", self._on_activate)
        self.title = title
        self._on_close = None
        self._ready = threading.Event()
        self._css = Gtk.CssProvider()
        self._css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self._css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _on_activate(self, app):
        Gtk = self.Gtk
        self.win = Gtk.ApplicationWindow(application=app, title=self.title)
        self.win.set_default_size(420, 360)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.headline = Gtk.Label(label="Waiting for the first frame...", wrap=True, xalign=0)
        self.headline.add_css_class("headline")
        self.reasoning = Gtk.Label(label="", wrap=True, xalign=0)
        self.extra = Gtk.Label(label="", wrap=True, xalign=0)
        self.status = Gtk.Label(label="", wrap=True, xalign=0)
        self.status.add_css_class("dim")
        for w in (self.headline, self.reasoning, self.extra, self.status):
            box.append(w)
        self.win.set_child(box)
        self.win.connect("close-request", lambda *_: (self._on_close() if self._on_close else None, False)[1])
        self.win.present()
        self._ready.set()

    def run(self, on_close=None) -> None:
        self._on_close = on_close
        self.app.run(None)

    def quit(self) -> None:
        self.GLib.idle_add(self.app.quit)

    def show(self, result: AnalysisResult | None, status: str, frame_time: float | None = None) -> None:
        def update():
            self.status.set_text(status)
            if result is not None:
                adv = result.analysis.advice
                for cls in ("urgent", "normal", "info"):
                    self.headline.remove_css_class(cls)
                self.headline.add_css_class(adv.priority)
                self.headline.set_text(adv.headline)
                self.reasoning.set_text(adv.reasoning)
                lines = []
                if adv.alternatives:
                    lines.append("Alternatives: " + " | ".join(adv.alternatives))
                if adv.watch_out:
                    lines.append("Watch out: " + " | ".join(adv.watch_out))
                if adv.strategy:
                    lines.append("Plan: " + adv.strategy)
                self.extra.set_text("\n".join(lines))
            return False

        self.GLib.idle_add(update)

    def preview(self, headline: str) -> None:
        def update():
            for cls in ("urgent", "normal", "info"):
                self.headline.remove_css_class(cls)
            self.headline.set_text(headline)
            self.reasoning.set_text("")
            self.extra.set_text("")
            self.status.set_text("finishing analysis...")
            return False

        self.GLib.idle_add(update)
