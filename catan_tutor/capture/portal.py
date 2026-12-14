"""Wayland capture through the xdg-desktop-portal ScreenCast API + PipeWire.

Flow: CreateSession -> SelectSources (GNOME shows a picker: choose the Catan Universe
window or a monitor) -> Start -> OpenPipeWireRemote -> GStreamer pipewiresrc -> appsink.
The portal hands back a restore token so the picker is skipped on later runs.
"""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from PIL import Image

from .base import CaptureError, Capturer, Frame

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENCAST_IFACE = "org.freedesktop.portal.ScreenCast"
REQUEST_IFACE = "org.freedesktop.portal.Request"

SOURCE_MONITOR = 1
SOURCE_WINDOW = 2
CURSOR_HIDDEN = 1
PERSIST_UNTIL_REVOKED = 2

TOKEN_FILE = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "catan-tutor" / "portal.json"


class PortalCapturer(Capturer):
    name = "portal"

    def __init__(self, source: str = "window", timeout_s: float = 120.0):
        self.source_types = {"window": SOURCE_WINDOW, "monitor": SOURCE_MONITOR}.get(
            source, SOURCE_WINDOW | SOURCE_MONITOR
        )
        self.timeout_s = timeout_s
        self._pipeline = None
        self._sink = None
        self._session = None
        self._bus = None

    # -- D-Bus handshake -------------------------------------------------
    def _call_and_wait(self, method, *args, options: dict):
        """Call a portal method that returns a Request object and wait for its Response signal."""
        import dbus
        from gi.repository import GLib

        token = "ct" + secrets.token_hex(6)
        options = dict(options)
        options["handle_token"] = token
        sender = self._bus.get_unique_name()[1:].replace(".", "_")
        expected = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

        result: dict = {}
        loop = GLib.MainLoop()

        def on_response(code, results, path=None):
            result["code"] = int(code)
            result["results"] = results
            loop.quit()

        match = self._bus.add_signal_receiver(
            on_response, "Response", REQUEST_IFACE, PORTAL_BUS, expected
        )
        try:
            request_path = method(*args, dbus.Dictionary(options, signature="sv"))
            if str(request_path) != expected:
                # Older portals return a different handle path; listen on that one too.
                self._bus.add_signal_receiver(
                    on_response, "Response", REQUEST_IFACE, PORTAL_BUS, str(request_path)
                )
            GLib.timeout_add(int(self.timeout_s * 1000), lambda: (loop.quit(), False)[1])
            loop.run()
        finally:
            match.remove()

        if "code" not in result:
            raise CaptureError("Timed out waiting for the screen-share dialog")
        if result["code"] != 0:
            raise CaptureError(
                "Screen share was cancelled or denied" if result["code"] == 1 else "Portal request failed"
            )
        return result["results"]

    def _load_token(self) -> str | None:
        try:
            return json.loads(TOKEN_FILE.read_text()).get("restore_token")
        except (OSError, ValueError):
            return None

    def _save_token(self, token: str) -> None:
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(json.dumps({"restore_token": token}))

    def start(self) -> None:
        try:
            import dbus
            import dbus.mainloop.glib
            import gi

            gi.require_version("Gst", "1.0")
            from gi.repository import Gst
        except (ImportError, ValueError) as e:
            raise CaptureError(
                "Portal capture needs python3-dbus, python3-gobject and GStreamer "
                "(use a venv created with --system-site-packages)"
            ) from e

        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self._bus = dbus.SessionBus()
        portal = self._bus.get_object(PORTAL_BUS, PORTAL_PATH)
        sc = dbus.Interface(portal, SCREENCAST_IFACE)

        session_token = "ct" + secrets.token_hex(6)
        res = self._call_and_wait(sc.CreateSession, options={"session_handle_token": session_token})
        self._session = str(res["session_handle"])

        opts = {
            "types": dbus.UInt32(self.source_types),
            "multiple": False,
            "cursor_mode": dbus.UInt32(CURSOR_HIDDEN),
            "persist_mode": dbus.UInt32(PERSIST_UNTIL_REVOKED),
        }
        token = self._load_token()
        if token:
            opts["restore_token"] = token
        self._call_and_wait(sc.SelectSources, self._session, options=opts)

        res = self._call_and_wait(sc.Start, self._session, "", options={})
        if "restore_token" in res:
            self._save_token(str(res["restore_token"]))
        streams = res.get("streams") or []
        if not streams:
            raise CaptureError("Portal returned no streams")
        node_id = int(streams[0][0])

        fd_obj = sc.OpenPipeWireRemote(self._session, dbus.Dictionary({}, signature="sv"))
        fd = fd_obj.take()

        Gst.init(None)
        desc = (
            f"pipewiresrc fd={fd} path={node_id} do-timestamp=true ! "
            "videoconvert ! video/x-raw,format=RGB ! "
            "appsink name=sink max-buffers=1 drop=true sync=false"
        )
        self._pipeline = Gst.parse_launch(desc)
        self._sink = self._pipeline.get_by_name("sink")
        self._Gst = Gst
        self._pipeline.set_state(Gst.State.PLAYING)
        ret, state, _ = self._pipeline.get_state(10 * Gst.SECOND)
        if ret == Gst.StateChangeReturn.FAILURE:
            raise CaptureError("GStreamer pipeline failed to start (is pipewire-gstreamer installed?)")

    def grab(self) -> Frame:
        if self._sink is None:
            raise CaptureError("Capturer not started")
        Gst = self._Gst
        sample = self._sink.emit("try-pull-sample", 5 * Gst.SECOND)
        if sample is None:
            raise CaptureError("No frame from PipeWire (window minimized or share revoked?)")
        caps = sample.get_caps().get_structure(0)
        width, height = caps.get_value("width"), caps.get_value("height")
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            raise CaptureError("Could not map video buffer")
        try:
            # Rows may be padded; compute stride from the buffer size.
            stride = len(info.data) // height
            img = Image.frombuffer("RGB", (width, height), bytes(info.data), "raw", "RGB", stride, 1)
            img = img.copy()
        finally:
            buf.unmap(info)
        return Frame(image=img, source=self.name)

    def stop(self) -> None:
        if self._pipeline is not None:
            self._pipeline.set_state(self._Gst.State.NULL)
            self._pipeline = None
        if self._session and self._bus:
            try:
                import dbus

                obj = self._bus.get_object(PORTAL_BUS, self._session)
                dbus.Interface(obj, "org.freedesktop.portal.Session").Close()
            except Exception:
                pass
        self._session = None
