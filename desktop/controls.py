"""Aurora controls. Every tile operates on the desktop, never on Android settings."""
from functools import lru_cache
from ui import Gdk, Gtk, background, style, svg

SYMBOLS = {
    "night": '<path d="M24 20a9 9 0 0 1-11-12 9 9 0 1 0 11 12" fill="white" stroke="none"/>',
    "dock": '<rect x="5" y="11" width="22" height="11" rx="4"/><path d="M11 16v1m5-1v1m5-1v1" stroke-width="3.5"/>',
    "stage": '<rect x="13" y="8" width="13" height="16" rx="2"/><path d="M6 10h2m-2 6h2m-2 6h2" stroke-width="3.5"/>',
    "fit": '<path d="M7 13V8h6m6 0h6v5m0 6v5h-6m-6 0H7v-5"/><rect x="12" y="13" width="8" height="6" rx="1"/>',
    "display": '<rect x="5" y="8" width="22" height="15" rx="3"/><path d="M12 26h8"/>',
}


@lru_cache(maxsize=24)
def badge(key, color, size):
    data = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">
      <circle cx="16" cy="16" r="16" fill="{color}"/>
      <g fill="none" stroke="white" stroke-width="1.8" stroke-linecap="round">{SYMBOLS[key]}</g>
    </svg>"""
    return svg(data.encode(), size, size)


class Controls:
    def __init__(self, desktop):
        self.d = desktop
        self.window = win = Gtk.Window(title="Aurora Control Center")
        win.set_name("controls")
        win.set_decorated(False)
        win.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        win.set_skip_taskbar_hint(True)
        win.set_skip_pager_hint(True)
        win.set_keep_above(True)
        win.set_resizable(False)
        background(win)
        win.connect("focus-out-event", lambda *_: win.hide())
        win.connect("delete-event", lambda *_: win.hide_on_delete())
        win.connect("key-press-event", self.key)

    def key(self, win, event):
        if event.keyval == Gdk.KEY_Escape:
            win.hide()
            return True
        return False

    def toggle(self, *_):
        win, d = self.window, self.d
        if win.get_visible():
            win.hide()
            return
        if win.get_child():
            win.get_child().destroy()
        factor = min(d.profile.scale, (d.width - 20) / 316, (d.height - d.profile.bar - 20) / 284)
        self.scale = max(.76, factor)
        style(win, "short", factor < .98)
        pad = round(12 * self.scale)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=pad)
        box.set_border_width(pad)
        win.add(box)
        info = Gtk.Box(spacing=pad)
        info.set_margin_start(4)
        info.pack_start(Gtk.Image.new_from_pixbuf(badge("display", "#5364d5", round(34*self.scale))), False, False, 0)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        title = Gtk.Label(label="コントロールセンター", xalign=0)
        title.set_name("heading")
        labels.add(title)
        labels.add(Gtk.Label(label=f"{d.profile.mode}    {d.width} × {d.height}", xalign=0))
        info.add(labels)
        box.add(info)
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True,
                        column_spacing=pad, row_spacing=pad)
        box.add(grid)
        self.grid = grid
        self.add("night", "夜の壁紙", d.night, lambda: d.switch("night"), 0, 0)
        self.add("dock", "小さい Dock", d.compact, lambda: d.switch("compact"), 1, 0)
        self.add("stage", "ステージ", d.staging, lambda: d.switch("staging"), 0, 1,
                 "展開時に表示" if d.staging and not d.stage_possible() else None)
        self.add("fit", "画面に合わせる", None, d.fit_screen, 1, 1, "再調整")
        win.set_size_request(round(316 * self.scale), -1)
        win.show_all()
        w, h = win.get_size()
        win.move(max(0, d.width - w - pad), max(0, min(d.profile.bar + 7, d.height - h - 4)))
        win.present()

    def add(self, key, text, active, action, x, y, detail=None):
        btn = Gtk.Button()
        btn.set_can_focus(True)
        btn.set_size_request(-1, round(88 * self.scale))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        content.set_valign(Gtk.Align.CENTER)
        icon = badge(key, "#1479f4" if active else "#687995" if active is None else "#939bb2",
                     round(30 * self.scale))
        content.add(Gtk.Image.new_from_pixbuf(icon))
        content.add(Gtk.Label(label=text))
        state = Gtk.Label(label=detail or ("オン" if active else "オフ"))
        state.set_name("state")
        content.add(state)
        style(btn, "selected", bool(active))
        btn.add(content)
        def perform(_):
            self.window.hide()
            action()
        btn.connect("clicked", perform)
        self.grid.attach(btn, x, y, 1, 1)
