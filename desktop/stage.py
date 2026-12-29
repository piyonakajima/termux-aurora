"""Optional left-hand window switcher. Never copy application contents off-screen."""
from layout import profile
from model import app_for
from ui import GdkPixbuf, GLib, Gtk, Pango, panel, reserve, style, tile


CSS = b"""
#stage, #stage scrolledwindow, #stage viewport {
    background: transparent; border: none; box-shadow: none;
}
#stage.solid { background: #303970; }
#stage button {
    background: linear-gradient(to bottom, rgba(54,60,111,.82), rgba(27,30,69,.89));
    border: 1px solid rgba(255,255,255,.38); border-radius: 15px;
    box-shadow: 0 2px 4px rgba(8,12,45,.22); padding: 3px 6px;
    min-width: 0; min-height: 0; margin: 0; text-shadow: none;
}
#stage button.current {
    background: linear-gradient(to bottom, #f8faff, #dfeaff);
    border-color: white; box-shadow: 0 2px 5px rgba(10,20,58,.28);
}
#stage button:hover { border-color: white; box-shadow: 0 0 0 2px #90d2ff; }
#stage button:active { opacity: .8; }
#stage label {
    color: white; font-family: "Noto Sans", "Noto Sans CJK JP", sans-serif;
    font-size: 12px; font-weight: 500;
}
#stage .current label { color: #142553; font-weight: 600; }
#stage .large label { font-size: 14px; }
#stage .minimized image { opacity: .62; }
#stage .marker { background: transparent; border-radius: 4px; }
#stage .current .marker { background: #1277e7; }
#stage .minimized .marker { background: #ffcd63; }
"""


def stage_available(width, height):
    return width >= 800 and height >= 480 and not profile(width, height, 110).cover


def geometry(width, height, top, bottom, dpi, count):
    """The rail hugs its cards, then scrolls between the menu bar and Dock."""
    rail = min(width // 7, max(108, min(164, round(128 * dpi / 110))))
    icon = min(60, round(rail * .36))
    card = icon + 38
    room = height - top - bottom
    length = min(room - 12, count * (card + 9) + 7)
    return rail, top + (room - length) // 2, length, icon, card


class Card:
    def __init__(self, win, box, focus, refresh):
        self.win = win
        self.button = btn = Gtk.Button()
        btn.set_can_focus(False)
        btn.connect("clicked", lambda _: focus(win))
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        body.set_valign(Gtk.Align.CENTER)
        self.image = Gtk.Image()
        overlay = Gtk.Overlay()
        overlay.add(self.image)
        self.marker = Gtk.Box()
        style(self.marker, "marker", True)
        self.marker.set_halign(Gtk.Align.START)
        self.marker.set_valign(Gtk.Align.START)
        overlay.add_overlay(self.marker)
        body.add(overlay)
        self.label = Gtk.Label()
        self.label.set_single_line_mode(True)
        self.label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        body.add(self.label)
        btn.add(body)
        box.pack_start(btn, False, False, 0)
        self.icon_size = 0
        self.handlers = [win.connect("name-changed", self.rename),
                         win.connect("icon-changed", self.icon),
                         win.connect("state-changed", refresh)]
        self.rename()

    def rename(self, *_):
        title = self.win.get_name() or self.win.get_class_group_name() or "ウインドウ"
        self.label.set_text(title)
        self.button.set_tooltip_text(title if len(title) <= 180 else title[:177] + "…")
        self.button.get_accessible().set_name(title)

    def icon(self, *_):
        app = app_for(self.win.get_class_group_name())
        size = self.icon_size
        if app:
            self.image.set_from_pixbuf(tile(app.icon, size))
        else:
            pix = self.win.get_icon()
            if pix:
                self.image.set_from_pixbuf(pix.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR))
            else:
                self.image.set_from_icon_name("application-x-executable", Gtk.IconSize.DND)
                self.image.set_pixel_size(size)

    def update(self, active, icon, height):
        if self.icon_size != icon:
            self.icon_size = icon
            self.icon()
            style(self.button, "large", icon >= 52)
            self.button.set_size_request(-1, height)
        minimized = self.win.is_minimized()
        style(self.button, "current", self.win == active)
        style(self.button, "minimized", minimized)
        self.marker.set_size_request(11 if minimized else 7, 3 if minimized else 7)

    def destroy(self):
        for handler in self.handlers:
            self.win.disconnect(handler)
        self.button.destroy()


class Stage:
    def __init__(self, wm, focus, schedule_fit, reserve_panel=reserve):
        self.wm, self.focus, self.schedule_fit = wm, focus, schedule_fit
        self.reserve_panel = reserve_panel
        self.enabled = False
        self.left = self.pending = 0
        self.cards = {}
        self.bounds = self.active = None
        self.window = panel("stage")
        self.window.set_title("Aurora Stage")
        screen = self.window.get_screen()
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(screen, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        screen.connect("composited-changed", self.compositor)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        self.box.set_border_width(8)
        self.scroll.add(self.box)
        self.window.add(self.scroll)
        for event in ("window-opened", "window-closed", "active-window-changed"):
            wm.connect(event, self.schedule)

    def compositor(self, screen):
        style(self.window, "solid", not screen.is_composited() or not screen.get_rgba_visual())

    def layout(self, enabled, width, height, top, bottom, dpi):
        if self.pending:
            GLib.source_remove(self.pending)
        self.enabled = enabled and stage_available(width, height)
        self.screen = width, height, top, bottom, dpi
        self.refresh()

    def schedule(self, *_):
        if self.enabled and not self.pending:
            self.pending = GLib.idle_add(self.refresh)

    def refresh(self):
        self.pending = 0
        # Keep cards in opening order, even when focusing a window changes the stacking order.
        wins = [w for w in self.wm.get_windows() if not w.is_skip_tasklist()] if self.enabled else []
        for win in self.cards.keys() - set(wins):
            self.cards.pop(win).destroy()
        if not wins:
            if self.left:
                self.window.hide()
                self.bounds = self.active = None
                self.left = 0
                self.schedule_fit()
            return False

        width, height, *_ = self.screen
        rail, y, length, icon, card = geometry(*self.screen, len(wins))
        active = self.wm.get_active_window()
        for win in wins:
            if win not in self.cards:
                self.cards[win] = Card(win, self.box, self.focus, self.schedule)
            self.cards[win].update(active, icon, card)

        self.box.show_all()
        bounds = width, height, rail, y, length
        if bounds != self.bounds:
            self.window.set_size_request(rail, length)
            self.window.resize(rail, length)
            self.window.move(0, y)
            self.window.show_all()
            self.window.move(0, y)
            if not self.bounds or bounds[:3] != self.bounds[:3]:
                self.left = rail
                self.reserve_panel(self.window, width, left=rail, height=height)
                self.schedule_fit()
        if active in self.cards and (active != self.active or bounds != self.bounds):
            GLib.idle_add(self.reveal)
        self.bounds, self.active = bounds, active
        return False

    def reveal(self):
        if self.active in self.cards:
            rect = self.cards[self.active].button.get_allocation()
            self.scroll.get_vadjustment().clamp_page(rect.y, rect.y + rect.height)
        return False
