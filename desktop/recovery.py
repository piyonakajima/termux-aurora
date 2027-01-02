#!/usr/bin/python3
"""Aurora's X11 recovery desktop. No GTK, Xfconf or session bus on startup."""
import calendar
from datetime import datetime
from functools import lru_cache
import os
import stat
import subprocess
import tkinter as tk
from tkinter import messagebox

from model import APPS, BASE, BY_ICON, CONFIG, SEARCH_APPS, app_for, dock_metrics, results, wallpaper
from layout import StableSize, profile
from browser import Browsers
from popover import show_menu
from startup import notify_ready
from traffic import TrafficMeter

FONT = "Noto Sans CJK JP"
DPI = int(os.getenv("AURORA_DPI", "110"))
XTERM = ("xterm", "-class", "XTerm", "-fa", "DejaVu Sans Mono", "-fs", "12",
         "-bg", "#191b2e", "-fg", "#ecefff", "-b", "12", "-geometry", "76x21")


def render(data, w, h):
    # Load only the SVG decoder, after Tk has mapped a usable desktop.
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(w, h)
    loader.write(data)
    loader.close()
    png = loader.get_pixbuf().save_to_bufferv("png", ["compression"], ["1"])[1]
    return tk.PhotoImage(data=png, format="png")


@lru_cache(maxsize=36)
def tile(name, size, day=0):
    data = (BASE / "icons" / f"{name}.svg").read_bytes()
    if day:
        data = data.replace(b">29<", f">{day}<".encode())
    return render(data, size, size)


class Desktop:
    def __init__(self):
        self.root = tk.Tk(className="Aurora")
        # Tk converts negative pixel sizes to points before handing them
        # to Xft. Match xrdb even when X11 reports a different physical DPI.
        self.root.tk.call("tk", "scaling", DPI / 72)
        self.android_pipe = os.environ.get("AURORA_ANDROID")
        self.android_available = bool(self.android_pipe)
        self.children = []
        self.menu = None
        self.bubble = None
        self.notice_timer = None
        self.paint_timer = None
        self.clients = None
        self.poll_failed = False
        self.screen = None
        try:
            from xscreen import Screen
            self.screen = Screen()
        except Exception as exc:
            print(f"X11 の画面サイズを直接取得できません。{exc}")
        self.browsers = Browsers(self)
        self.traffic = TrafficMeter()
        self.rates = ("…", "…")
        self.picker = None
        self.ready = False
        self.date = None
        self.sizes = StableSize()
        self.dimensions = None
        self.night = (CONFIG / "night").exists()
        self.compact = (CONFIG / "compact").exists()
        self.back = self.panel("desktop", "#3546a7")
        self.bar = self.panel("bar", "#303970")
        self.dock = self.panel("dock", "#a8b4df")
        self.bar.bind("<Button-1>", self.bar_click)
        self.dock.bind("<Button-1>", self.dock_click)
        self.dock.bind("<Button-3>", self.dock_click)
        self.root.bind_all("<Control-Alt-t>", lambda e: self.launch(BY_ICON["terminal"]))
        self.root.bind_all("<Control-Alt-space>", lambda e: self.search())
        self.root.after(1, self.tick)
        self.root.after(500, self.update_traffic)
        if self.screen:
            self.root.after(700, self.running_apps)
        self.root.mainloop()
        if self.screen:
            self.screen.connection.close()

    def panel(self, name, color):
        window = self.root if name == "desktop" else tk.Toplevel(self.root)
        window.title("Aurora " + name)
        window.wm_attributes("-type", "desktop" if name == "desktop" else "dock")
        window.protocol("WM_DELETE_WINDOW", self.logout)
        canvas = tk.Canvas(window, bg=color, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="both", expand=True)
        return canvas

    def tick(self):
        self.children = [p for p in self.children if p.poll() is None]
        now = datetime.now()
        dims = self.dimensions_now()
        if self.sizes.changed(dims):
            self.dimensions = dims
            self.layout()
        elif self.dimensions is None:
            self.root.after(350, self.tick)
            return
        elif self.date != now.date():
            self.layout()
        prefix = f"{now.month}月{now.day}日({'月火水木金土日'[now.weekday()]}) " if self.full_date else ""
        clock = prefix + now.strftime("%H:%M")
        if clock != self.clock_text:
            self.clock_text = clock
            self.bar.itemconfigure("clock", text=clock)
        self.root.after(350, self.tick)

    def dimensions_now(self):
        if self.screen:
            try:
                return self.screen.size()
            except Exception as exc:
                print(f"X11 の画面サイズを読み取れません。{exc}")
        return self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def update_traffic(self):
        rates = self.traffic.poll()
        if rates != self.rates:
            self.rates = rates
            if self.ready:
                self.draw_traffic()
        self.root.after(1000, self.update_traffic)

    def draw_traffic(self):
        for tag, arrow, value in zip(("rx", "tx"), ("↓", "↑"), self.rates):
            unit = "" if self.stack_rates or not value[:1].isdigit() else "bps"
            self.bar.itemconfigure(tag, text=f"{arrow}{value:>5}{unit}")

    def open_android(self, action):
        # The Termux listener accepts only fixed single-byte requests.
        # Never send URLs, page contents or the current clipboard.
        key = {"chrome": b"C", "youtube": b"Y"}[action]
        if action == "youtube":
            action = "youtube-android"
        if not self.android_available:
            self.notice(f"Termux で aurora {action} を実行してください。", 6500)
            return
        try:
            fd = os.open(self.android_pipe, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            try:
                if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                    raise OSError("Expected a named pipe")
                os.write(fd, key)
            finally:
                os.close(fd)
        except OSError:
            self.notice(f"Termux で aurora {action} を実行してください。", 6500)
            return
        self.notice(f"Chrome が開かない場合は Termux で aurora {action} を実行してください。", 6000)

    def fit_screen(self):
        dims = self.dimensions_now()
        if min(dims) < 120:
            return
        self.dimensions = dims
        self.sizes.reset(dims)
        self.layout()
        self.notice(f"現在の X11 画面   {self.w} × {self.h}")

    def notice(self, text, ms=3200):
        if self.notice_timer:
            self.root.after_cancel(self.notice_timer)
            self.notice_timer = None
        if self.bubble:
            self.bubble.destroy()
            self.bubble = None
        if text:
            win = self.bubble = tk.Toplevel(self.root)
            win.withdraw()
            win.overrideredirect(True)
            win.title("Aurora Status")
            label = tk.Label(win, text=text, bg="#222441", fg="white", font=(FONT, -round(14 * self.view.scale)),
                             padx=18, pady=10, wraplength=max(220, self.w-64))
            label.pack()
            label.bind("<Button-1>", lambda _: self.notice(""))
            win.update_idletasks()
            left = max(0, (self.w - win.winfo_reqwidth()) // 2)
            top = max(36, self.regions[-1][2] - win.winfo_reqheight() - 12)
            win.geometry(f"+{left}+{top}")
            win.deiconify()
            win.lift()
            self.notice_timer = self.root.after(ms, self.notice, "")

    def layout(self):
        old_menu = self.menu
        if old_menu:
            old_menu.close()
        if self.paint_timer:
            self.root.after_cancel(self.paint_timer)
        self.notice("")
        self.w, self.h = self.dimensions
        self.date = datetime.now().date()
        self.view = profile(self.w, self.h, DPI)
        self.size, self.cell, dw, dh = dock_metrics(self.w, self.h, self.view.dpi, self.compact)
        dx, dy = (self.w - dw) // 2, self.h - dh - 12
        self.regions = [(self.back, 0, 0, self.w, self.h),
                        (self.bar, 0, 0, self.w, self.view.bar), (self.dock, dx, dy, dw, dh)]
        for canvas, x, y, width, height in self.regions:
            canvas.delete("all")
            canvas.master.maxsize(self.w, self.h)
            canvas.master.geometry(f"{width}x{height}+{x}+{y}")
        # Leave enough space between touch targets, including at high native
        # resolutions where Tk's default pixel sizes are hard to tap.
        scale = min(self.view.scale, self.w / 300)
        mid = self.view.bar // 2
        self.full_date = self.w >= 620 * scale
        # Reserve enough space for the widest clock before placing buttons.
        # Xft can substitute a different font depending on the device.
        clock_font = (FONT, -round(14 * scale))
        sample = "12月28日(水) 23:59" if self.full_date else "23:59"
        clock_width = int(self.bar.tk.call("font", "measure", clock_font, sample))
        self.spacing = round(44 * scale)
        padding = round((214 if self.full_date else 124) * scale)
        self.find_x = self.w - max(padding, clock_width + round(78 * scale))
        self.control_x = self.find_x + self.spacing
        # Reserve fixed slots so a burst of traffic never shifts tap targets.
        # Place the two counters vertically on the cover screen.
        self.stack_rates = self.w < 740 * scale
        right = self.find_x - self.spacing // 2
        rate_width = round((60 if self.stack_rates else 166) * scale)
        self.rate_bounds = (right - rate_width, right)
        rate_scale = min(scale, self.view.bar / 32) if self.stack_rates else scale
        face = ("DejaVu Sans Mono", -round((11 if self.stack_rates else 13) * rate_scale), "bold")
        for index, (tag, color) in enumerate((("rx", "#a2f9e6"), ("tx", "#c3dfff"))):
            x = right - rate_width // 2
            y = mid
            if self.stack_rates:
                y += (-1 if index == 0 else 1) * round(7 * rate_scale)
            else:
                x += (-1 if index == 0 else 1) * (rate_width // 4)
            self.bar.create_text(x, y, tags=tag, fill=color, font=face)
        self.draw_traffic()
        self.home_end = round((108 if self.stack_rates else 122) * scale)
        if self.home_end > self.rate_bounds[0]:
            self.home_end = round(44 * scale)
        else:
            self.bar.create_text(round(48 * scale), mid, anchor="w", text="Aurora", fill="white",
                                 font=(FONT, -round(15 * scale), "bold"))
        self.clock_text = datetime.now().strftime("%H:%M")
        self.bar.create_text(self.w - round(12 * scale), mid, anchor="e",
                             text=self.clock_text, tags="clock",
                             fill="white", font=clock_font)
        self.shortcuts = []
        x = self.home_end
        browser_label = "Chrome" if self.android_available else "ブラウザ"
        for label, key in [("ファイル", "files"), (browser_label, "browser"), ("ターミナル", "terminal")]:
            pad = 18 if self.stack_rates else 24
            width = round(((60 if label == "Chrome" else len(label) * 15) + pad) * scale)
            if x + width >= self.rate_bounds[0]:
                break
            self.bar.create_text(x + width//2, mid, text=label, fill="white",
                                 font=(FONT, -round(14 * scale)))
            self.shortcuts.append((x, x + width, BY_ICON[key]))
            x += width
        self.icons = [(self.bar, round(23 * scale), mid, "home", round(22 * scale), "△"),
                      (self.bar, self.find_x, mid, "find", round(18 * scale), "検索"),
                      (self.bar, self.control_x, mid, "control", round(19 * scale), "設定")]
        for index, app in enumerate(APPS):
            x = 10 + index * self.cell + self.cell // 2
            if app.icon == "trash":
                self.dock.create_line(x - self.cell // 2 + 6, 13, x - self.cell // 2 + 6, dh - 13, fill="#52629f")
                x += 12
            self.icons.append((self.dock, x, dh // 2 - 2, app.icon, self.size, app.name[:2]))
        for canvas, x, y, name, size, text in self.icons:
            canvas.create_text(x, y, text=text, tags=name, font=(FONT, -13), fill="white")
        if self.picker and self.picker.winfo_exists():
            # Android may change the X screen when the software keyboard opens.
            # Resize the existing picker so its entry keeps the query and focus.
            self.fit_search()
        if old_menu:
            # Preserve a menu through a Fold/IME resize, but discard any
            # press in flight so a moved item cannot be launched on release.
            menu = show_menu(self, tile, old_menu.controls)
            menu.highlight(old_menu.selected)
        self.root.update_idletasks()
        if self.screen:
            self.clients = None
            self.workarea(dh + 18)
        if not self.ready:
            self.ready = True
            print("[4/4] セーフモードの画面を作成しました。Termux:X11 を開いてください。", flush=True)
            notify_ready()
            if os.environ.pop("AURORA_OPEN_YOUTUBE", None) == "1":
                self.root.after(500, self.browsers.open, Browsers.YOUTUBE)
            elif os.environ.pop("AURORA_OPEN_DEV", None) == "1":
                self.root.after(500, self.launch, BY_ICON["dev"])
            elif os.environ.pop("AURORA_OPEN_CLUSTER", None) == "1":
                self.root.after(500, self.launch, BY_ICON["cluster"])
            elif os.environ.pop("AURORA_OPEN_QWEN", None) == "1":
                self.root.after(500, self.launch, BY_ICON["qwen"])
            elif os.environ.pop("AURORA_OPEN_DRAW", None) == "1":
                self.root.after(500, self.launch, BY_ICON["draw"])
            elif os.environ.pop("AURORA_OPEN_WORLD", None) == "1":
                self.root.after(500, self.launch, BY_ICON["world"])
        print(f"X11   {self.w} × {self.h}", flush=True)
        self.paint_timer = self.root.after(120, self.paint)

    def workarea(self, bottom):
        # Tk's winfo_id() names the inner client, not the outer window that
        # Openbox manages. Struts belong to the outer wrapper on X11.
        try:
            for window, edge in ((self.bar, {"top": self.view.bar}), (self.dock, {"bottom": bottom})):
                inner = self.screen.connection.create_resource_object("window", window.master.winfo_id())
                wrapper = inner.query_tree().parent
                self.screen.reserve(wrapper.id, self.w, **edge)
            self.screen.fit_windows(self.w, self.h, self.view.bar, bottom)
        except Exception as exc:
            print(f"ウインドウの配置を調整できません。{exc}")

    def running_apps(self):
        # Only request WM_CLASS when the list of clients actually changes.
        # No polling subprocesses and no dependency on the GTK session.
        try:
            from Xlib import Xatom, error
            prop = self.screen.root.get_full_property(self.screen.clients, Xatom.WINDOW)
            clients = tuple(prop.value) if prop else ()
            if self.clients != clients and self.dimensions:
                if self.clients is not None and set(clients) - set(self.clients):
                    self.screen.fit_windows(self.w, self.h, self.view.bar, self.regions[-1][4] + 18)
                running = set()
                for xid in clients:
                    try:
                        win = self.screen.connection.create_resource_object("window", xid)
                        names = win.get_wm_class() or ()
                    except error.BadWindow:
                        continue
                    for name in names:
                        app = app_for(name)
                        if app:
                            running.add(app.icon)
                        elif name.casefold() == "xterm":
                            running.add("terminal")
                        elif name.casefold() in ("links", "links2", "xlinks", "xlinks2"):
                            running.add("browser")
                self.clients = clients
                self.dock.delete("running")
                for canvas, x, _, key, _, _ in self.icons:
                    if canvas == self.dock and key in running:
                        y = self.regions[-1][4] - 6
                        self.dock.create_oval(x-3, y-3, x+3, y+3, fill="#ffffff", width=0, tags="running")
        except Exception as exc:
            # A temporary X11 error during a fold must not stop Dock updates.
            if not self.poll_failed:
                print(f"起動中のアプリを確認できません。再試行します。{exc}")
            self.poll_failed = True
            self.clients = None
            self.root.after(3000, self.running_apps)
            return
        self.poll_failed = False
        self.root.after(1200, self.running_apps)

    def paint(self):
        self.paint_timer = None
        _, _, _, w, h = self.regions[-1]
        try:
            # Composite glass against the wallpaper, even without a compositor.
            coast = wallpaper(self.night).decode().replace('width="1920" height="1280"', 'width="100%" height="100%"')
            source = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}">
              {coast}
              <rect width="100%" height="{self.view.bar}" fill="#101335" opacity=".26"/>
            </svg>"""
            self.wall = render(source.encode(), self.w, self.h)
            for canvas, left, top, _, _ in self.regions:
                canvas.delete("wall")
                canvas.create_image(-left, -top, anchor="nw", image=self.wall, tags="wall")
                canvas.tag_lower("wall")
            # Keep the glass in the Dock window. Baking it into the desktop
            # leaves an exposed strip when the window manager moves the Dock.
            glass = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">
              <defs><linearGradient id="glass" x2="0" y2="1">
                <stop stop-color="#f5faff" stop-opacity=".44"/>
                <stop offset="1" stop-color="#d1e4ff" stop-opacity=".26"/>
              </linearGradient></defs>
              <rect x="1" y="1" width="{w-2}" height="{h-2}" rx="{min(round(21 * self.view.scale), h // 3)}"
                    fill="url(#glass)" stroke="white" stroke-opacity=".55"/>
            </svg>"""
            self.glass = render(glass.encode(), w, h)
            self.dock.delete("glass")
            self.dock.create_image(0, 0, anchor="nw", image=self.glass, tags="glass")
            self.dock.tag_raise("glass", "wall")
            for canvas, px, py, name, size, _ in self.icons:
                photo = tile(name, size, self.date.day if name == "calendar" else 0)
                canvas.delete(name)
                canvas.create_image(px, py, image=photo, tags=name)
        except Exception as exc:
            print(f"画像を読み込めませんでした。簡易表示で続けます。{exc}", flush=True)

    def bar_click(self, event):
        previous = self.menu
        if previous:
            self.menu.close()
        if self.rate_bounds[0] <= event.x < self.rate_bounds[1]:
            return self.notice(self.traffic.detail(), 6500)
        for left, right, app in self.shortcuts:
            if left <= event.x < right:
                return self.launch_shortcut(app)
        if abs(event.x - self.find_x) <= self.spacing // 2:
            return self.search()
        if event.x > self.control_x + self.spacing // 2:
            return self.launch(BY_ICON["calendar"])
        controls = abs(event.x - self.control_x) <= self.spacing // 2
        if controls or event.x < self.home_end:
            if not previous or previous.controls != controls:
                show_menu(self, tile, controls=controls)

    def toggle(self, option="night"):
        value = not getattr(self, option)
        setattr(self, option, value)
        if option == "night":
            self.paint()
        else:
            self.layout()
        try:
            flag = CONFIG / option
            if value:
                CONFIG.mkdir(parents=True, exist_ok=True)
                flag.touch()
            else:
                flag.unlink(missing_ok=True)
        except OSError:
            self.notice("設定を保存できませんでした。このセッションだけ変更します。")

    def dock_click(self, event):
        for canvas, x, y, key, _, _ in self.icons:
            if canvas == self.dock and abs(event.x - x) <= self.cell // 2:
                if self.menu:
                    self.menu.close()
                # Animate the tapped icon only, with no idle animation loop.
                icon = self.dock.find_withtag(key)
                if icon:
                    self.dock.coords(icon[0], x, y - 5)
                    self.root.after(150, self.dock.coords, icon[0], x, y)
                if key == "browser" and event.num == 3:
                    return self.browsers.open(Browsers.LINKS)
                return self.launch_shortcut(BY_ICON[key])

    def launch_shortcut(self, app):
        # The named Firefox entry in the menu and search stays in Debian.
        if app.icon == "browser" and self.android_available:
            return self.open_android("chrome")
        return self.launch(app)

    def focus_existing(self, app):
        # Read the live stack even if a second tap precedes the next Dock poll.
        if self.screen:
            try:
                from Xlib import Xatom, error
                clients = self.screen.root.get_full_property(self.screen.clients, Xatom.WINDOW)
                for xid in reversed(clients.value if clients else ()):
                    win = self.screen.connection.create_resource_object("window", xid)
                    try:
                        names = win.get_wm_class() or ()
                        if any(app_for(name) == app for name in names):
                            self.screen._activate(win)
                            return True
                    except error.BadWindow:
                        continue
            except Exception as exc:
                # The application also enforces a single instance without Xlib.
                print(f"{app.name}のウインドウを確認できません。{exc}")
        return False

    def launch(self, app):
        if app.icon == "youtube":
            return self.browsers.open(Browsers.YOUTUBE)
        if app.icon == "browser":
            return self.browsers.open()
        if app.icon == "search":
            return self.search()
        if app.icon == "calendar":
            now = datetime.now()
            return messagebox.showinfo("カレンダー", calendar.month(now.year, now.month), parent=self.bar.master)
        if app.icon in ("cluster", "qwen", "draw", "world", "piyoband") and self.focus_existing(app):
            return
        argv = XTERM if app.icon == "terminal" else ("dbus-run-session", "--", *app.command)
        try:
            self.children.append(subprocess.Popen(argv, stdin=subprocess.DEVNULL))
        except OSError as exc:
            messagebox.showerror("起動できませんでした", str(exc), parent=self.bar.master)

    def fit_search(self):
        win = self.picker
        # A software keyboard can leave a narrow strip above the Dock.
        # Keep the query and at least one result accessible in that strip.
        room = self.regions[-1][2] - self.view.bar
        scale = min(self.view.scale, max(.75, room / 175))
        width = min(round(480 * scale), self.w - 32)
        top = self.view.bar + min(36, max(0, room - 120))
        height = min(round(340 * scale), self.h - top, max(86, self.regions[-1][2] - top - 10))
        y = max(top, min((self.h-height)//3, self.regions[-1][2] - height))
        win.geometry(f"{width}x{height}+{(self.w-width)//2}+{y}")
        win.pressed = win.origin = None
        win.close_button.configure(font=(FONT, -round(22 * scale)))
        win.entry.configure(font=(FONT, -round(21 * scale)))
        win.rows.configure(font=(FONT, -round(20 * scale)))
        selected = win.rows.curselection()
        if selected:
            win.rows.see(selected[0])

    def search(self):
        if self.picker and self.picker.winfo_exists():
            self.picker.lift()
            self.picker.entry.focus_force()
            return
        win = self.picker = tk.Toplevel(self.root, bg="#f7f7fc")
        win.title("Aurora Search")

        def close(_=None):
            win.query.trace_remove("write", trace_id)
            self.picker = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close)
        header = tk.Frame(win, bg="#f7f7fc")
        header.pack(fill="x")
        win.close_button = tk.Button(header, text="×", command=close, relief="flat", bd=0, takefocus=False,
                                     highlightthickness=0, bg="#f7f7fc", fg="#505a76", padx=14, pady=4)
        win.close_button.pack(side="right")
        win.query = tk.StringVar(win)
        entry = win.entry = tk.Entry(header, textvariable=win.query, relief="flat", bg="#f7f7fc", fg="#171a25",
                                    highlightthickness=0, insertbackground="#1376ff")
        entry.pack(side="left", expand=True, fill="x", padx=(18, 0), pady=8, ipady=5)
        tk.Frame(win, bg="#d5d8e4", height=1).pack(fill="x", padx=12)
        rows = win.rows = tk.Listbox(win, bd=0, highlightthickness=0, activestyle="none",
                                     exportselection=False, selectbackground="#1576ec",
                                     selectforeground="white", bg="#f7f7fc", fg="#171a25")
        rows.pack(fill="both", expand=True, padx=12, pady=5)
        self.fit_search()
        entries = [(a.name, " ".join((a.name, a.keywords, a.icon, *a.command)).casefold(), a)
                   for a in SEARCH_APPS if a.icon != "search"]

        def refresh(*_):
            win.pressed = win.origin = None
            rows.delete(0, "end")
            rows.items = results(entries, win.query.get())
            for name, _, _ in rows.items:
                rows.insert("end", "  " + name)
            if rows.items:
                rows.selection_set(0)
                rows.see(0)
            else:
                rows.insert("end", "  見つかりません")

        def move(event):
            if rows.items:
                step = 1 if event.keysym == "Down" else -1
                index = ((rows.curselection() or (0,))[0] + step) % len(rows.items)
                rows.selection_clear(0, "end")
                rows.selection_set(index)
                rows.see(index)
            return "break"

        def choose(_=None):
            if rows.items and rows.curselection():
                app = rows.items[rows.curselection()[0]][2]
                close()
                self.launch(app)
            return "break"

        def hit(event):
            # Tk's nearest() also returns the last item below the list.
            if not rows.items or not 0 <= event.x < rows.winfo_width():
                return None
            index = rows.nearest(event.y)
            box = rows.bbox(index)
            if box and box[1] <= event.y < box[1] + box[3]:
                return index

        def press(event):
            win.pressed = hit(event)
            win.origin = event.x, event.y
            win.scroll_y = event.y
            if win.pressed is not None:
                rows.selection_clear(0, "end")
                rows.selection_set(win.pressed)
            return "break"

        def drag(event):
            if win.origin is None:
                return "break"
            dx, dy = event.x - win.origin[0], event.y - win.origin[1]
            if max(abs(dx), abs(dy)) > 8 * self.view.scale:
                win.pressed = None
            box = rows.bbox(rows.nearest(0))
            if box and abs(event.y - win.scroll_y) >= box[3]:
                steps = int((win.scroll_y - event.y) / box[3])
                rows.yview_scroll(steps, "units")
                win.scroll_y -= steps * box[3]
            return "break"

        def release(event):
            drag(event)
            index, win.pressed = win.pressed, None
            win.origin = None
            if index is not None and hit(event) == index:
                choose()
            return "break"

        entry.bind("<Up>", move)
        entry.bind("<Down>", move)
        trace_id = win.query.trace_add("write", refresh)
        rows.bind("<Button-1>", press)
        rows.bind("<B1-Motion>", drag)
        rows.bind("<ButtonRelease-1>", release)
        win.bind("<Return>", choose)
        win.bind("<KP_Enter>", choose)
        win.bind("<Escape>", close)
        refresh()
        entry.focus_force()

    def logout(self):
        if messagebox.askokcancel("ログアウト", "作業を保存しましたか？ Linux のアプリを終了します。", parent=self.bar.master):
            self.root.destroy()


if __name__ == "__main__":
    Desktop()
