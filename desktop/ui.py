"""Widgets for the X11 desktop, including the application picker."""
import datetime
from functools import lru_cache, partial
import subprocess
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkPixbuf, GdkX11, Gio, GLib, Gtk, Pango
from model import APPS, BASE, SEARCH_APPS, results


def svg(data, width, height):
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(width, height)
    loader.write(data)
    loader.close()
    return loader.get_pixbuf()


@lru_cache(maxsize=56)
def icon(name, size, day=None):
    data = (BASE / "icons" / (name + ".svg")).read_bytes()
    if day is not None:
        data = data.replace(b">29<", f">{day}<".encode())
    return svg(data, size, size)


def tile(name, size):
    day = datetime.date.today().day if name == "calendar" else None
    return icon(name, size, day)


def dock_glass(wall, x, y, width, height):
    """Precompose the capsule for X servers without transparent windows."""
    crop = wall.new_subpixbuf(x, y, width, height).copy()
    radius = min(height // 3, 26)
    shape = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">
      <defs><linearGradient id="g" x2="0" y2="1">
        <stop stop-color="#f5faff" stop-opacity=".46"/>
        <stop offset="1" stop-color="#d1e4ff" stop-opacity=".28"/>
      </linearGradient></defs>
      <rect x=".5" y=".5" width="{width-1}" height="{height-1}" rx="{radius}"
            fill="url(#g)" stroke="#fff" stroke-opacity=".56"/>
    </svg>"""
    svg(shape.encode(), width, height).composite(
        crop, 0, 0, width, height, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
    return crop


def style(widget, name, enabled):
    context = widget.get_style_context()
    if enabled:
        context.add_class(name)
    else:
        context.remove_class(name)


def background(window):
    screen = window.get_screen()
    visual = screen.get_rgba_visual()
    if visual:
        window.set_visual(visual)
    style(window, "solid", not visual or not screen.is_composited())


def panel(name, desktop=False):
    win = Gtk.Window(title="Aurora " + name)
    win.set_name(name)
    win.set_type_hint(Gdk.WindowTypeHint.DESKTOP if desktop else Gdk.WindowTypeHint.DOCK)
    win.set_decorated(False)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_accept_focus(False)
    win.set_focus_on_map(False)
    win.set_keep_above(not desktop)
    win.set_keep_below(desktop)
    win.stick()
    if not desktop:
        background(win)
    return win


def reserve(win, width, top=0, bottom=0, left=0, height=0):
    # Describe the available work area to Xfwm. A maximized editor stays
    # above the dock and below the menu bar.
    base = [left, 0, top, bottom]
    values = base + [0, max(0, height - 1), 0, 0, 0, width - 1, 0, width - 1]
    win.get_display().sync()
    xid = str(win.get_window().get_xid())
    args = ["xprop", "-id", xid]
    try:
        # xprop accepts a single -set per invocation.
        for key, data in [("_NET_WM_STRUT", base), ("_NET_WM_STRUT_PARTIAL", values)]:
            subprocess.run(args + ["-f", key, "32c", "-set", key, ", ".join(map(str, data))],
                           check=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        print(f"{win.get_title()} の表示領域を確保できません。最大化時に重なる場合があります。",
              file=sys.stderr)


def select_menu(anchor, entries, above=False):
    menu = Gtk.Menu()
    for entry in entries:
        if entry is None:
            item = Gtk.SeparatorMenuItem()
        else:
            label, action = entry
            item = Gtk.MenuItem.new_with_label(label)
            if action:
                item.connect("activate", lambda _, callback=action: callback())
            else:
                item.set_sensitive(False)
        menu.append(item)
    menu.show_all()
    anchor.popup = menu
    a, b = Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST
    menu.popup_at_widget(anchor, b if above else a, a if above else b, Gtk.get_current_event())


def message(text, details, confirm=False):
    dialog = Gtk.MessageDialog(text=text, message_type=Gtk.MessageType.QUESTION if confirm
                               else Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.NONE)
    dialog.format_secondary_text(details)
    if confirm:
        dialog.add_button("キャンセル", Gtk.ResponseType.CANCEL)
    dialog.add_button("ログアウト" if confirm else "OK", Gtk.ResponseType.OK)
    dialog.set_position(Gtk.WindowPosition.CENTER)
    dialog.set_keep_above(True)
    answer = dialog.run()
    dialog.destroy()
    return answer == Gtk.ResponseType.OK


class Picker:
    def __init__(self, launch):
        self.launch = launch
        self.window = win = Gtk.Window(title="Aurora Search")
        win.set_name("spot")
        win.set_keep_above(True)
        win.set_skip_taskbar_hint(True)
        win.set_decorated(False)
        win.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        background(win)
        win.connect("delete-event", lambda *_: win.hide_on_delete())
        win.connect("focus-out-event", lambda *_: win.hide())
        win.connect("key-press-event", self.key)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        body.set_border_width(12)
        self.entry = Gtk.Entry(placeholder_text="アプリケーションを検索")
        self.entry.set_width_chars(8)
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "edit-find-symbolic")
        self.entry.set_icon_activatable(Gtk.EntryIconPosition.PRIMARY, False)
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "window-close-symbolic")
        self.entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "検索を閉じる")
        self.entry.connect("icon-release", lambda *_: win.hide())
        self.changed_id = self.entry.connect("changed", self.refresh)
        body.pack_start(self.entry, False, False, 0)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_kinetic_scrolling(True)
        self.scroll.set_overlay_scrolling(False)
        self.scroll.add(self.rows)
        body.pack_start(self.scroll, True, True, 0)
        win.add(body)
        self.entries = []
        self.matches = []
        self.limit = 6
        self.scale = 1

    def toggle(self):
        if self.window.is_visible():
            self.window.hide()
            return
        self.entries = [(a.name, " ".join((a.name, a.icon, *a.command, a.keywords)).casefold(),
                         tile(a.icon, 32), partial(self.launch, a))
                        for a in SEARCH_APPS if a.icon != "search"]
        known = {a.command[0] for a in APPS if a.command}
        for app in sorted(Gio.AppInfo.get_all(), key=lambda a: a.get_display_name()):
            if not app.should_show() or (app.get_executable() or "").split("/")[-1] in known:
                continue
            label = app.get_display_name()
            key = (label + " " + (app.get_executable() or "")).casefold()
            self.entries.append((label, key, app.get_icon(), partial(self.start, app)))
        with self.entry.handler_block(self.changed_id):
            self.entry.set_text("")
        self.matches = self.entries
        self.index = 0
        self.position()
        self.window.present()
        self.entry.grab_focus()

    def position(self):
        width, height = self.viewport
        self.scale = min(self.scale, max(1, height / 490))
        self.limit = min(7, max(1, int((height - 150 * self.scale) / (44 * self.scale))))
        self.render()
        self.window.set_size_request(max(1, min(round(610 * self.scale), width - 36)), -1)
        self.window.set_resizable(False)
        self.window.show_all()
        # Use the new requisition; the previous allocation may be from the inner display.
        size, _ = self.window.get_preferred_size()
        self.window.move(max(0, (width - size.width) // 2), max(40, (height - size.height) // 3))

    def start(self, app):
        try:
            app.launch([], Gdk.Display.get_default().get_app_launch_context())
        except GLib.Error as exc:
            message("起動できませんでした", str(exc))

    def refresh(self, *_):
        self.matches = results(self.entries, self.entry.get_text())
        self.index = 0
        self.render()

    def render(self):
        for widget in self.rows.get_children():
            widget.destroy()
        height = round(44 * self.scale)
        self.scroll.set_min_content_height(height * max(1, min(len(self.matches), self.limit)))
        if not self.matches:
            empty = Gtk.Label(label="一致するアプリがありません")
            empty.set_name("empty")
            self.rows.add(empty)
        for i, (title, _, image, action) in enumerate(self.matches):
            row = Gtk.Button()
            row.set_can_focus(False)
            row.set_size_request(-1, height)
            box = Gtk.Box(spacing=10)
            size = round(32 * self.scale)
            if isinstance(image, GdkPixbuf.Pixbuf):
                pix = image.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR) if size != 32 else image
                pic = Gtk.Image.new_from_pixbuf(pix)
            elif image:
                pic = Gtk.Image.new_from_gicon(image, Gtk.IconSize.LARGE_TOOLBAR)
                pic.set_pixel_size(size)
            else:
                pic = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.DND)
            box.add(pic)
            label = Gtk.Label(label=title, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_max_width_chars(24)
            box.pack_start(label, True, True, 0)
            row.add(box)
            row.connect("clicked", lambda _, fn=action: self.choose(fn))
            style(row, "current", i == self.index)
            self.rows.add(row)
        self.rows.show_all()
        GLib.idle_add(self.reveal)

    def reveal(self):
        if self.matches and self.window.is_visible():
            rect = self.rows.get_children()[self.index].get_allocation()
            self.scroll.get_vadjustment().clamp_page(rect.y, rect.y + rect.height)
        return False

    def choose(self, action):
        self.window.hide()
        action()

    def key(self, _, event):
        if event.keyval == Gdk.KEY_Escape:
            self.window.hide()
        elif self.matches and event.keyval in (
                Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
            step = 1 if event.keyval in (Gdk.KEY_Down, Gdk.KEY_Page_Down) else -1
            rows = self.rows.get_children()
            style(rows[self.index], "current", False)
            if event.keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
                self.index = max(0, min(len(rows) - 1, self.index + step * self.limit))
            else:
                self.index = (self.index + step) % len(rows)
            style(rows[self.index], "current", True)
            self.reveal()
        elif event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.matches:
            self.choose(self.matches[self.index][3])
        else:
            return False
        return True
