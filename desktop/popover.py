"""A keyboard- and touch-friendly menu for Aurora's Tk desktop."""
from functools import lru_cache, partial
import tkinter as tk

from browser import Browsers
from model import BY_ICON

FONT = "Noto Sans CJK JP"
INK = "#1e2333"


def rasterize(xml):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.write(xml.encode())
    loader.close()
    return tk.PhotoImage(data=loader.get_pixbuf().save_to_bufferv("png", [], [])[1], format="png")


@lru_cache(maxsize=2)
def glass(width, height):
    # Tk on X11 has no per-pixel window transparency. Composite the softly
    # shaded panel over a matching slice of the wallpaper in the same canvas.
    xml = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">
      <defs>
        <filter id="shadow" x="-25%" y="-25%" width="150%" height="150%">
          <feGaussianBlur stdDeviation="4"/>
        </filter>
        <linearGradient id="frost" x2=".25" y2="1">
          <stop stop-color="#fcfdff"/><stop offset="1" stop-color="#ebeffb"/>
        </linearGradient>
      </defs>
      <rect x="9" y="8" width="{width-18}" height="{height-16}" rx="15" fill="#101537"
            opacity=".33" filter="url(#shadow)"/>
      <rect x="8" y="4" width="{width-16}" height="{height-16}" rx="15" fill="url(#frost)"
            fill-opacity=".95" stroke="#fff" stroke-opacity=".85"/>
    </svg>"""
    return rasterize(xml)


@lru_cache(maxsize=9)
def symbol(name, size):
    paths = {
        "chrome": """<circle cx="13" cy="13" r="12" fill="#087df1"/>
          <g fill="none" stroke="white" stroke-width="1.4">
            <circle cx="13" cy="13" r="8.5"/><ellipse cx="13" cy="13" rx="3.6" ry="8.5"/>
            <path d="M5.5 10h15m-15 6h15"/></g>""",
        "youtube": """<rect y="4" width="26" height="18" rx="5" fill="#f42d42"/>
          <path d="M10 8.5v9l8-4.5z" fill="white"/>""",
    }
    return rasterize(f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
                     f'viewBox="0 0 26 26">{paths[name]}</svg>')


class Menu:
    def __init__(self, desktop, tile, controls):
        self.controls = controls
        self.desktop = desktop
        self.selected = None
        self.items = []
        self.images = []
        self.window = win = tk.Toplevel(desktop.root)
        win.withdraw()
        win.title("Aurora Control Center" if controls else "Aurora Menu")
        win.overrideredirect(True)
        def launch(key):
            return partial(desktop.launch, BY_ICON[key])

        actions = [
            ("search", "アプリを検索", desktop.search),
            ("files", "ファイル", launch("files")),
            ("browser", "Firefox", launch("browser")),
            ("browser", "Firefox（互換）", partial(desktop.browsers.open, Browsers.COMPAT)),
            ("browser", "軽量ブラウザ（Links2）", partial(desktop.browsers.open, Browsers.LINKS)),
            ("youtube", "YouTube（Aurora 内）", launch("youtube")),
            ("terminal", "ターミナル", launch("terminal")),
            ("dev", "AI 開発", launch("dev")),
            ("settings", "画面に合わせる", desktop.fit_screen),
            ("photos", "昼の壁紙に変更" if desktop.night else "夜の壁紙に変更", desktop.toggle),
            ("cast", "テレビに映す…", launch("cast")),
            ("cluster", BY_ICON["cluster"].name, launch("cluster")),
            ("qwen", BY_ICON["qwen"].name, launch("qwen")),
            ("draw", BY_ICON["draw"].name, launch("draw")),
            ("world", BY_ICON["world"].name, launch("world")),
            (None, "ログアウト…", desktop.logout),
        ]
        if controls:
            actions = [
                ("settings", "画面に合わせる", desktop.fit_screen),
                ("photos", "夜の壁紙", desktop.toggle),
                ("search", "小さい Dock", partial(desktop.toggle, "compact")),
                ("cast", "テレビに映す…", launch("cast")),
            ]
        elif getattr(desktop, "android_available", False):
            # Keep the Android shortcuts before Cast even when new apps are added.
            cast_index = next(i for i, (key, _, _) in enumerate(actions) if key == "cast")
            actions[cast_index:cast_index] = [
                ("chrome", "Chrome（Android）", partial(desktop.open_android, "chrome")),
                ("youtube", "YouTube（Android）", partial(desktop.open_android, "youtube")),
            ]
        separators = set(range(1, len(actions))) if controls else {8, 10, len(actions) - 1}
        inset = 19 + 12 * len(separators)
        top = desktop.view.bar
        scale = min(desktop.view.scale, (desktop.w - 4) / 298)
        width = min(round(298 * scale), desktop.w - 4)
        left = desktop.w - width if controls else 0
        available = desktop.h - top
        if controls:
            header = min(round(85 * scale), max(45, available // 3))
        else:
            header = round(54 * scale) if available >= 330 * scale else 11
        # Reclaim divider gaps before scrolling, e.g. on a 320px-high display.
        if header + 22 * len(actions) + inset > available:
            separators.clear()
            inset = 13
        # A keyboard can leave less space than even the smallest readable
        # rows. Allow scrolling instead of clipping the last actions.
        # At 320px high the 15 main actions still fit with 17px rows.
        minimum = 22 if controls else 17
        # The new World entry must not shrink or shift the existing touch targets.
        # Allow the final row to scroll on shorter displays instead.
        layout_count = len(actions) if controls else len(actions) - 1
        row = self.row = max(minimum, min(round((56 if controls else 44) * scale),
                                         (available - header - inset) // layout_count))
        content = self.content = header + row * len(actions) + inset
        height = self.height = min(available, content)
        win.geometry(f"{width}x{height}+{left}+{top}")
        c = self.canvas = tk.Canvas(win, bg="#f4f6fc", highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        try:
            if getattr(desktop, "wall", None):
                c.create_image(-left, -top, image=desktop.wall, anchor="nw")
            self.images.append(glass(width, content))
            c.create_image(0, 0, anchor="nw", image=self.images[-1])
        except Exception:
            c.create_rectangle(8, 4, width - 8, content - 12, fill="#f4f6fc", width=0)
        icon_x = round(38 * scale)
        label_x = round(61 * scale)
        if controls:
            title_size = min(round(16 * scale), header // 3)
            c.create_text(26, header * .37, text="コントロールセンター",
                          font=(FONT, -title_size, "bold"), fill=INK, anchor="w")
            c.create_text(26, header * .70, text=f"{desktop.view.mode}   {desktop.w} × {desktop.h}",
                          font=(FONT, -min(round(13 * scale), header // 4)), fill="#505a76", anchor="w")
        elif header > 11:
            center = header // 2
            size = round(26 * scale)
            r = size // 2
            c.create_oval(icon_x-r, center-r, icon_x+r, center+r, fill="#4169e6", width=0)
            self.picture(tile, "home", round(size * .72), icon_x, center)
            c.create_text(label_x, center, text="Aurora", anchor="w", fill=INK,
                          font=(FONT, -round(16 * scale), "bold"))
            c.create_text(width - 26, center, text="セーフモード", anchor="e",
                          fill="#616983", font=(FONT, -round(12 * scale)))
        y = header
        for i, (key, title, callback) in enumerate(actions):
            if i == 0 or i in separators:
                if i:
                    y += 12
                c.create_line(24, y - 6, width - 24, y - 6, fill="#cdd2e0")
            center = y + row // 2
            right, bottom = width - 14, y + row - 1
            shade = c.create_polygon(
                14, y+10, 14, y+1, 23, y+1, right-9, y+1, right, y+1,
                right, y+10, right, bottom-9, right, bottom, right-9, bottom,
                23, bottom, 14, bottom, 14, bottom-9,
                smooth=True, fill="#1674ed", state="hidden")
            if key:
                icon = symbol if key in ("chrome", "youtube") else tile
                self.picture(icon, key, min(round(26 * scale), row - 3), icon_x, center)
            else:
                r = min(round(11 * scale), (row - 2) // 2)
                c.create_oval(icon_x-r, center-r, icon_x+r, center+r, fill="#ee5656", width=0)
                r = round(r * .56)
                c.create_arc(icon_x-r, center-r, icon_x+r, center+r, start=125, extent=290,
                             style="arc", width=2, outline="white")
                c.create_line(icon_x, center-r-1, icon_x, center, width=2, fill="white")
            if controls and i in (1, 2):
                self.switch(width - round(26 * scale), center, min(round(11 * scale), (row - 3) // 2),
                            desktop.night if i == 1 else desktop.compact)
            label = c.create_text(label_x, center, text=title, anchor="w", fill=INK,
                                  font=(FONT, -min(round(15 * scale), row - 3)))
            self.items.append((y, shade, label, callback))
            y += row
        c.bind("<Motion>", self.point)
        c.bind("<Leave>", lambda _: self.highlight(None))
        if content > height:
            c.configure(scrollregion=(0, 0, width, content))
            c.bind("<Button-4>", lambda _: c.yview_scroll(-1, "units"))
            c.bind("<Button-5>", lambda _: c.yview_scroll(1, "units"))
            c.bind("<Button-1>", self.press)
            c.bind("<B1-Motion>", self.drag)
            c.bind("<ButtonRelease-1>", self.release)
            self.origin = None
        else:
            c.bind("<Button-1>", self.choose)
        win.bind("<KeyPress>", self.key)
        win.bind("<FocusOut>", lambda _: self.close())
        # An override-redirect menu cannot take keyboard focus until X11
        # has actually mapped it. The first idle callback can run too early.
        win.bind("<Map>", lambda event: win.focus_force() if event.widget is win else None)
        win.deiconify()
        win.lift()

    def switch(self, right, y, r, enabled):
        c = self.canvas
        on, off = right - r, right - 3 * r
        c.create_line(off, y, on, y, width=2*r, capstyle="round",
                      fill="#34bb69" if enabled else "#a5abc1")
        x = on if enabled else off
        r -= 2
        c.create_oval(x-r, y-r, x+r, y+r, fill="white", width=0)

    def picture(self, tile, name, size, x, y):
        try:
            self.images.append(tile(name, size))
            self.canvas.create_image(x, y, image=self.images[-1])
        except Exception:
            pass  # The text actions still work if the image decoder is missing.

    def press(self, event):
        self.origin = event.y, self.canvas.canvasy(0)
        self.dragged = False
        self.point(event)

    def drag(self, event):
        if self.origin is not None:
            delta = self.origin[0] - event.y
            if abs(delta) > 6 or self.dragged:
                self.dragged = True
                self.highlight(None)
                self.canvas.yview_moveto((self.origin[1] + delta) / self.content)

    def release(self, event):
        if self.origin is not None:
            self.drag(event)
            self.origin = None
            if not self.dragged:
                self.choose(event)

    def point(self, event):
        pos = self.canvas.canvasy(event.y) if self.content > self.height else event.y
        self.highlight(next((i for i, (y, *_) in enumerate(self.items)
                             if y <= pos < y + self.row), None), reveal=False)

    def highlight(self, chosen, reveal=True):
        if reveal and chosen is not None and self.content > self.height:
            y = self.items[chosen][0]
            top = self.canvas.canvasy(0)
            if y < top or y + self.row > top + self.height:
                self.canvas.yview_moveto((y - (self.height - self.row) // 2) / self.content)
        if chosen == self.selected:
            return
        self.selected = chosen
        for i, (_, shade, label, _) in enumerate(self.items):
            self.canvas.itemconfigure(shade, state="normal" if i == chosen else "hidden")
            self.canvas.itemconfigure(label, fill="white" if i == chosen else INK)

    def choose(self, event=None):
        if event:
            self.point(event)
        if self.selected is not None:
            callback = self.items[self.selected][-1]
            self.close()
            callback()

    def key(self, event):
        key = event.keysym
        if key == "Escape":
            self.close()
        elif key in ("Return", "KP_Enter", "space"):
            self.choose()
        elif key in ("Up", "Down", "Home", "End"):
            n = len(self.items)
            if self.selected is None or key in ("Home", "End"):
                self.highlight(n - 1 if key in ("Up", "End") else 0)
            else:
                self.highlight((self.selected + (1 if key == "Down" else -1)) % n)

    def close(self):
        if self.desktop.menu is self:
            self.desktop.menu = None
        if self.window.winfo_exists():
            self.window.destroy()


def show_menu(desktop, tile, controls=False):
    if desktop.menu:
        desktop.menu.close()
    # A passive listener keeps the first click available to the Dock.
    if not getattr(desktop, "_popover_bound", False):
        def outside(event):
            if desktop.menu and event.widget not in (desktop.bar, desktop.menu.canvas):
                desktop.menu.close()
        desktop.root.bind_all("<Button-1>", outside, add="+")
        desktop._popover_bound = True
    desktop.menu = Menu(desktop, tile, controls)
    return desktop.menu
