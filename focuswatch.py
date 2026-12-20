#!/usr/bin/env python3
# This file is part of spacepilot-pro-lcd. License: GPL-3.0 (see LICENSE).
"""Active-window tracking for automatic profile switching (KDE Plasma).

Wayland gives no client a way to ask which window has the focus, so the
compositor has to tell us. A small KWin script (kwin/spacepilot-lcd-focus)
calls the D-Bus method below every time a window is activated:

    service   org.spacepilotlcd.Focus   (owned by this daemon)
    path      /Focus
    interface org.spacepilotlcd.Focus
    method    WindowActivated(s resourceClass, s desktopFileName, s resourceName)

This module owns that name on the session bus (with jeepney, a pure-Python
D-Bus library) and keeps the latest window. When it starts it asks KWin to
reload the script, so the window that already has the focus is reported at
once instead of at the next switch.
"""

import sys
import threading

try:
    from jeepney import DBusAddress, HeaderFields, MessageType, new_error, \
        new_method_call, new_method_return
    from jeepney.bus_messages import message_bus
    from jeepney.io.blocking import open_dbus_connection
except ImportError:          # optional dependency
    open_dbus_connection = None

BUS_NAME = "org.spacepilotlcd.Focus"
OBJECT_PATH = "/Focus"
INTERFACE = "org.spacepilotlcd.Focus"
KWIN_SCRIPT_ID = "spacepilot-lcd-focus"


class FocusWatcher:
    """Background D-Bus service. poll() returns the identifiers of a newly
    activated window (a tuple of lower-case strings), or None."""

    def __init__(self):
        self.error = None
        self._lock = threading.Lock()
        self._pending = None
        self._stop = threading.Event()
        if open_dbus_connection is None:
            self.error = "jeepney not installed (pip install jeepney)"
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def poll(self):
        with self._lock:
            ids, self._pending = self._pending, None
        return ids

    def stop(self):
        self._stop.set()

    def _run(self):
        try:
            conn = open_dbus_connection(bus="SESSION")
        except Exception as err:
            self.error = f"session bus unavailable: {err}"
            print(f"Auto profile: {self.error}", file=sys.stderr)
            return
        try:
            # Flag 4 = DO_NOT_QUEUE: a second daemon must not wait in line.
            reply = conn.send_and_get_reply(
                message_bus.RequestName(BUS_NAME, 4), timeout=5)
            if reply.body[0] not in (1, 4):   # primary owner / already owner
                self.error = f"{BUS_NAME} is owned by another process"
                print(f"Auto profile: {self.error}", file=sys.stderr)
                return
            print(f"Auto profile: listening as {BUS_NAME}", file=sys.stderr)
            self._resync_kwin(conn)
            while not self._stop.is_set():
                try:
                    msg = conn.receive(timeout=1.0)
                except TimeoutError:
                    continue
                self._handle(conn, msg)
        except Exception as err:
            self.error = str(err)
            print(f"Auto profile stopped: {err}", file=sys.stderr)
        finally:
            conn.close()

    def _handle(self, conn, msg):
        if msg.header.message_type != MessageType.method_call:
            return
        fields = msg.header.fields
        member = fields.get(HeaderFields.member)
        if (fields.get(HeaderFields.path) == OBJECT_PATH
                and member == "WindowActivated"):
            ids = tuple(str(v).strip().lower() for v in msg.body
                        if isinstance(v, str) and v.strip())
            with self._lock:
                self._pending = ids
            if not int(getattr(msg.header, "flags", 0)) & 1:  # reply wanted
                conn.send(new_method_return(msg))
        elif member == "Ping":
            conn.send(new_method_return(msg))
        else:
            conn.send(new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod",
                                "s", (f"No method {member}",)))

    @staticmethod
    def _resync_kwin(conn):
        """Reload the KWin script so it reports the current window now.

        Sent without waiting for the replies: the reloaded script calls us
        back at once, and that call must reach the receive loop (replies
        and errors are ignored there)."""
        scripting = DBusAddress("/Scripting", bus_name="org.kde.KWin",
                                interface="org.kde.kwin.Scripting")
        try:
            conn.send(new_method_call(scripting, "unloadScript", "s",
                                      (KWIN_SCRIPT_ID,)))
            conn.send(new_method_call(scripting, "start"))
        except Exception as err:     # not on KWin, or script not installed
            print(f"Auto profile: KWin resync skipped ({err})", file=sys.stderr)
