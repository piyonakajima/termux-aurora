"""Read live X11 dimensions and find existing browser windows without GTK."""

from Xlib import X, Xatom, display, error, protocol


class Screen:
    def __init__(self):
        self.connection = display.Display()
        self.root = self.connection.screen().root
        self.clients = self.connection.intern_atom("_NET_CLIENT_LIST_STACKING")
        self.activate = self.connection.intern_atom("_NET_ACTIVE_WINDOW")

    def size(self):
        # ScreenOfDisplay (also used by Tk) can retain the cover display size.
        geom = self.root.get_geometry()
        return geom.width, geom.height

    def browser(self, lightweight=False, raise_window=False):
        clients = self.root.get_full_property(self.clients, Xatom.WINDOW)
        if clients is None:
            return False
        names = {"links", "links2", "xlinks", "xlinks2"} if lightweight else {"firefox", "firefox-esr"}
        for xid in reversed(clients.value):
            win = self.connection.create_resource_object("window", xid)
            try:
                classes = win.get_wm_class() or ()
                if not any(part.casefold() in names for part in classes):
                    continue
                if raise_window:
                    event = protocol.event.ClientMessage(window=win, client_type=self.activate,
                                                         data=(32, [2, X.CurrentTime, 0, 0, 0]))
                    self.root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
                    self.connection.flush()
                    return True
                if win.get_attributes().map_state == X.IsViewable:
                    return True
            except error.BadWindow:  # A client closed while we were looking at the list.
                continue
        return False
