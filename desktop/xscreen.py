"""Read live X11 dimensions and find existing browser windows without GTK."""

from browser import Browsers
from layout import fit_rect
from Xlib import X, Xatom, display, error, protocol


class Screen:
    def __init__(self):
        self.connection = display.Display()
        self.root = self.connection.screen().root
        self.clients = self.connection.intern_atom("_NET_CLIENT_LIST_STACKING")
        self.atoms = {key: self.connection.intern_atom("_NET_" + key) for key in (
            "WM_STRUT", "WM_STRUT_PARTIAL", "WM_WINDOW_TYPE", "WM_WINDOW_TYPE_NORMAL",
            "WM_STATE", "WM_STATE_MAXIMIZED_VERT", "WM_STATE_MAXIMIZED_HORZ",
            "WM_STATE_FULLSCREEN", "WM_STATE_HIDDEN", "FRAME_EXTENTS", "MOVERESIZE_WINDOW")}
        self.activate = self.connection.intern_atom("_NET_ACTIVE_WINDOW")
        self.fitted = {}

    def size(self):
        # ScreenOfDisplay (also used by Tk) can retain the cover display size.
        geom = self.root.get_geometry()
        return geom.width, geom.height

    def browser(self, kind=Browsers.FIREFOX, raise_window=False):
        clients = self.root.get_full_property(self.clients, Xatom.WINDOW)
        if clients is None:
            return False
        names = {
            Browsers.LINKS: {"links", "links2", "xlinks", "xlinks2"},
            Browsers.FIREFOX: {"firefox", "firefox-esr"},
            Browsers.COMPAT: {Browsers.COMPAT},
            Browsers.YOUTUBE: {Browsers.YOUTUBE},
        }[kind]
        minimized = None
        for xid in reversed(clients.value):
            win = self.connection.create_resource_object("window", xid)
            try:
                classes = win.get_wm_class() or ()
                classes = {part.casefold() for part in classes}
                if kind == Browsers.FIREFOX and classes.intersection({Browsers.COMPAT, Browsers.YOUTUBE}):
                    continue
                if not classes.intersection(names):
                    continue
                # Firefox dialogs, PiP and utility windows can share WM_CLASS
                # with the browser. Prefer a visible top-level browser frame.
                types = win.get_full_property(self.atoms["WM_WINDOW_TYPE"], Xatom.ATOM)
                if types and self.atoms["WM_WINDOW_TYPE_NORMAL"] not in types.value:
                    continue
                if win.get_wm_transient_for():
                    continue
                if win.get_attributes().map_state == X.IsViewable:
                    if raise_window:
                        self._activate(win)
                    return True
                if minimized is None:
                    state = win.get_full_property(self.atoms["WM_STATE"], Xatom.ATOM)
                    if state and self.atoms["WM_STATE_HIDDEN"] in state.value:
                        minimized = win
            except (error.BadWindow, error.BadDrawable):
                continue
        if minimized is not None:
            if raise_window:
                self._activate(minimized)
            return True
        return False

    def _activate(self, win):
        event = protocol.event.ClientMessage(window=win, client_type=self.activate,
                                             data=(32, [2, X.CurrentTime, 0, 0, 0]))
        self.root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        self.connection.flush()

    def reserve(self, xid, width, top=0, bottom=0, left=0, height=0):
        win = self.connection.create_resource_object("window", int(xid))
        base = [left, 0, top, bottom]
        ext = [0, max(0, height - 1), 0, 0, 0, width - 1, 0, width - 1]
        for key, values in (("WM_STRUT", base), ("WM_STRUT_PARTIAL", base + ext)):
            win.change_property(self.atoms[key], Xatom.CARDINAL, 32, values)
        self.connection.flush()

    def margins(self, win):
        data = win.get_full_property(self.atoms["FRAME_EXTENTS"], Xatom.CARDINAL)
        return data.value if data and len(data.value) == 4 else (0, 0, 0, 0)

    def frame(self, win):
        l, r, t, b = self.margins(win)
        pos = self.root.translate_coords(win, 0, 0)
        geom = win.get_geometry()
        return pos.x - l, pos.y - t, geom.width + l + r, geom.height + t + b

    def place_frame(self, xid, target):
        # Explicit placements (for example, a split) supersede automatic fits.
        self.fitted.pop(xid, None)
        win = self.connection.create_resource_object("window", xid)
        try:
            l, r, t, b = self.margins(win)
            x, y, w, h = target
            # Xfwm uses the decorated origin but expects the undecorated
            # client size for NorthWestGravity. Count the title bar only once.
            values = [X.NorthWestGravity | (15 << 8) | (2 << 12),
                      x, y, max(1, w - l - r), max(1, h - t - b)]
            event = protocol.event.ClientMessage(window=win, client_type=self.atoms["MOVERESIZE_WINDOW"],
                                                  data=(32, values))
            self.root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            self.connection.flush()
        except (error.BadWindow, error.BadDrawable):
            pass

    def fit_windows(self, width, height, top, bottom, left=0):
        """Fit floating windows and restore unchanged ones as the viewport grows."""
        clients = self.root.get_full_property(self.clients, Xatom.WINDOW)
        # Forget closed, hidden, maximized or transient clients on each pass.
        previous, self.fitted = self.fitted, {}
        if not clients:
            return
        atoms = self.atoms
        skip = {atoms["WM_STATE_" + key] for key in
                ("MAXIMIZED_VERT", "MAXIMIZED_HORZ", "FULLSCREEN", "HIDDEN")}

        def prop(win, name):
            data = win.get_full_property(atoms[name], Xatom.ATOM)
            return list(data.value) if data else []

        for xid in clients.value:
            win = self.connection.create_resource_object("window", xid)
            try:
                kinds = prop(win, "WM_WINDOW_TYPE")
                if kinds and atoms["WM_WINDOW_TYPE_NORMAL"] not in kinds:
                    continue
                if skip.intersection(prop(win, "WM_STATE")) or win.get_wm_transient_for():
                    continue
                if win.get_attributes().map_state != X.IsViewable:
                    continue
                frame = self.frame(win)
                # Keep the pre-fold frame through intermediate keyboard sizes.
                # A manual move or a client's own resize cancels restoration.
                old = previous.get(xid)
                original = old[0] if old and frame == old[1] else frame
                target = fit_rect(original, width, height, top, bottom, left)
                if frame != target:
                    self.place_frame(xid, target)
                if target != original:
                    self.fitted[xid] = original, target
            except (error.BadWindow, error.BadDrawable):
                continue
        self.connection.flush()
