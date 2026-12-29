#!/usr/bin/python3
"""Aurora's X11 desktop. A second activation opens the application picker."""
import datetime
import faulthandler
from functools import partial
import os
import sys
import time

if __name__ == "__main__":
    # Print the Python call site of a stalled boot, without dumping app data.
    faulthandler.dump_traceback_later(25)

from model import APPS, BASE, BY_ICON, CONFIG, FOLDERS, HOME, WALLS
from model import app_for, dock_metrics, wallpaper
from ui import Gdk, GLib, Gtk, Pango, Picker, message, panel, reserve, select_menu
from ui import style, svg, tile
import gi
gi.require_version("Wnck", "3.0")
from gi.repository import Wnck

DPI = int(os.environ.get("AURORA_DPI", "110"))
LITE = os.environ.get("AURORA_LITE") == "1"


def timestamp():
    return Gtk.get_current_event_time() or Gdk.CURRENT_TIME


def active_app(win):
    return app_for(win.get_class_group_name()) if win else None


def title(win):
    if win and win.get_pid() == os.getpid():
        return "Aurora"
    app = active_app(win)
    if app:
        return "Thunar" if app.icon == "files" else app.name
    return (win.get_class_group_name() or win.get_name() or "Aurora") if win else "Aurora"


def spawn(*argv):
    try:
        # GLib reaps the child after it exits. Never interpret file names as code.
        GLib.spawn_async(list(argv), flags=GLib.SpawnFlags.SEARCH_PATH)
    except GLib.Error as exc:
        message("アプリを起動できませんでした", str(exc))


class Desktop:
    def __init__(self, application):
        self.application = application
        CONFIG.mkdir(exist_ok=True, parents=True)
        self.night = (CONFIG / 'night').exists()
        self.compact = (CONFIG / 'compact').exists()
        self.pending = 0
        self.screen = Gdk.Screen.get_default()
        print("  ウインドウの一覧を取得します。")
        self.wm = Wnck.Screen.get_default()
        self.wm.force_update()
        print("  壁紙、メニューバー、Dock を作成します。")
        self.desktop = panel("desktop", desktop=True)
        self.picture = Gtk.Image()
        self.desktop.add(self.picture)
        self.bar = panel("bar")
        self.dock = panel("dock")
        self.picker = Picker(self.launch)
        self.last_launch = {}
        self.clock_day = 0
        self.current = None
        self.dots = {}
        self.make_bar()
        self.layout()
        self.screen.connect("size-changed", self.schedule)
        self.screen.connect("composited-changed", self.compositor)
        for event in ("active-window-changed", "window-opened", "window-closed"):
            self.wm.connect(event, self.update)
        GLib.timeout_add_seconds(5, self.clock)
        self.update()

    def compositor(self, *_):
        for win in (self.bar, self.dock, self.picker.window):
            style(win, "solid", not self.screen.is_composited() or not self.screen.get_rgba_visual())

    def schedule(self, *_):
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(180, self.layout)

    def paint(self):
        width, height = self.width, self.height
        # Render the full SVG into the current X screen without distorting it.
        data = wallpaper(self.night).replace(b'width="1920" height="1280"',
                                              f'width="{width}" height="{height}"'.encode())
        self.picture.set_from_pixbuf(svg(data, width, height))
        self.place(self.desktop, 0, 0, width, height)

    @staticmethod
    def place(win, x, y, w, h):
        win.set_size_request(w, h)
        win.resize(w, h)
        win.move(x, y)
        win.show_all()
        win.move(x, y)

    def layout(self):
        self.pending = 0
        self.width, self.height = self.screen.get_width(), self.screen.get_height()
        self.picker.window.hide()
        self.paint()
        self.clock()
        w = self.width
        style(self.bar, "narrow", w < 720)
        for minimum, widget in self.menus:
            widget.set_visible(w >= minimum)
        self.current.set_max_width_chars(11 if w >= 800 else 6)
        self.current.set_visible(w >= 425)
        h = max(34, min(50, round(DPI * .31)))
        self.place(self.bar, 0, 0, w, h)
        reserve(self.bar, w, top=h)
        self.make_dock()
        return False

    def make_bar(self):
        bar = Gtk.Box()
        bar.set_margin_start(7)
        bar.set_margin_end(7)
        self.bar.add(bar)
        self.menus = []

        def button(label, name, callback, end=False, minimum=0):
            btn = Gtk.Button()
            btn.set_can_focus(False)
            if name:
                btn.add(Gtk.Image.new_from_pixbuf(tile(name, 22 if name == "home" else 18)))
                btn.set_tooltip_text(label)
            else:
                btn.set_label(label)
            if end:
                bar.pack_end(btn, False, False, 0)
            else:
                bar.pack_start(btn, False, False, 0)
            btn.connect("clicked", callback)
            btn.show_all()
            if minimum:
                btn.set_no_show_all(True)
                self.menus.append((minimum, btn))
            return btn

        button("Aurora", "home", lambda b: select_menu(b, self.main_menu()))
        app = button("Aurora", None, lambda b: select_menu(b, self.window_menu()))
        app.set_name("app")
        self.current = app.get_child()
        self.current.set_ellipsize(Pango.EllipsizeMode.END)
        self.current.set_no_show_all(True)
        button("ファイル", None, lambda b: select_menu(b, self.file_menu()), minimum=635)
        button("移動", None, lambda b: select_menu(b, self.places()), minimum=740)
        button("表示", None, lambda b: select_menu(b, self.options()), minimum=800)
        button("ウインドウ", None, lambda b: select_menu(b, self.window_menu()), minimum=540)
        button("ヘルプ", None, lambda b: select_menu(b, [("使い方", self.help),
                                                        ("Aurora について", self.about)]), minimum=865)
        self.date = button("00:00", None, self.calendar, end=True)
        button("表示設定", "control", lambda b: select_menu(b, self.options()), end=True)
        button("検索", "find", lambda _: self.picker.toggle(), end=True)

    def make_dock(self):
        if self.dock.get_child():
            self.dock.get_child().destroy()
        size, cell, width, height = dock_metrics(self.width, self.height, DPI, self.compact)
        row = Gtk.Box()
        row.set_halign(Gtk.Align.CENTER)
        self.dock.add(row)
        self.dots.clear()
        for app in APPS:
            if app.icon == "trash":
                divider = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
                divider.set_name("line")
                divider.set_margin_top(12)
                divider.set_margin_bottom(12)
                row.pack_start(divider, False, False, 5)
            button = Gtk.Button()
            button.set_can_focus(False)
            button.set_tooltip_text(app.name)
            button.set_size_request(cell, -1)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            img = Gtk.Image.new_from_pixbuf(tile(app.icon, size))
            box.pack_start(img, True, True, 0)
            dot = Gtk.Box()
            dot.set_size_request(5, 5)
            dot.set_margin_bottom(3)
            dot.set_halign(Gtk.Align.CENTER)
            dot.set_name("dot")
            self.dots[app.icon] = dot
            box.pack_end(dot, False, False, 0)
            button.add(box)
            button.connect("clicked", lambda _, item=app: self.launch(item))
            button.connect("button-press-event", self.context, app)
            if not LITE:
                button.connect("enter-notify-event", self.zoom, img, app.icon, min(size + 9, cell))
                button.connect("leave-notify-event", self.zoom, img, app.icon, size)
            row.pack_start(button, False, False, 0)
        self.place(self.dock, (self.width - width) // 2, self.height - height - 12, width, height)
        reserve(self.dock, self.width, bottom=height + 18)
        self.update()

    @staticmethod
    def zoom(_, event, image, name, size):
        if event.detail != Gdk.NotifyType.INFERIOR:
            image.set_from_pixbuf(tile(name, size))
        return False

    def context(self, button, event, app):
        if event.button != 3 or not app.command:
            return False
        entries = [("新しく開く", partial(spawn, *app.command))]
        entries.extend((w.get_name(), partial(self.focus, w)) for w in self.windows(app))
        select_menu(button, entries, above=True)
        return True

    def windows(self, app=None):
        return [win for win in reversed(self.wm.get_windows_stacked())
                if not win.is_skip_tasklist() and (app is None or active_app(win) == app)]

    @staticmethod
    def focus(window):
        if window.is_minimized():
            window.unminimize(timestamp())
        window.activate(timestamp())

    def launch(self, app):
        if app.icon == "search":
            self.picker.toggle()
        elif app.icon == "calendar":
            self.calendar(self.date)
        elif self.windows(app):
            self.focus(self.windows(app)[0])
        elif time.monotonic() - self.last_launch.get(app.icon, -10) > 1:
            self.last_launch[app.icon] = time.monotonic()
            spawn(*app.command)

    def update(self, *_):
        win = self.wm.get_active_window()
        self.current.set_text(title(win))
        running = {active_app(w) for w in self.windows()}
        for name, dot in self.dots.items():
            dot.set_opacity(1 if BY_ICON[name] in running else 0)

    def clock(self):
        now = datetime.datetime.now()
        prefix = f"{now.month}月{now.day}日({'月火水木金土日'[now.weekday()]}) " if self.width >= 505 else ""
        self.date.set_label(prefix + now.strftime("%H:%M"))
        if self.clock_day and now.day != self.clock_day:
            self.make_dock()
        self.clock_day = now.day
        return True

    def calendar(self, btn):
        popover = Gtk.Popover.new(btn)
        widget = Gtk.Calendar()
        widget.set_border_width(10)
        popover.add(widget)
        btn.calendar = popover
        popover.show_all()
        popover.popup()

    def switch(self, option):
        flag = CONFIG / option
        value = not getattr(self, option)
        if value:
            flag.touch()
        else:
            flag.unlink(missing_ok=True)
        setattr(self, option, value)
        if option == "night":
            self.paint()
        else:
            self.make_dock()

    def main_menu(self):
        return [("Aurora について", self.about), None,
                ("設定…", partial(self.launch, BY_ICON["settings"])),
                ("アプリを検索…", self.picker.toggle),
                ("タスクマネージャー…", partial(spawn, "xfce4-taskmanager")),
                ("ターミナル", partial(self.launch, BY_ICON["terminal"])),
                ("使い方", self.help), None, ("ログアウト…", self.logout)]

    def file_menu(self):
        return [("新しいウインドウ", partial(spawn, "thunar", str(HOME))),
                ("新しいメモ", partial(spawn, "mousepad")),
                ("新しいターミナル", partial(spawn, "xfce4-terminal")),
                None, ("ゴミ箱を開く", partial(spawn, "thunar", "trash:///"))]

    def places(self):
        return [("ホーム", partial(spawn, "thunar", str(HOME)))] + [
            (f, partial(spawn, "thunar", str(HOME / f))) for f in FOLDERS]

    def options(self):
        return [(f"壁紙を「{WALLS[int(not self.night)]}」に変更", partial(self.switch, "night")),
                ("Dock を大きく" if self.compact else "Dock を小さく", partial(self.switch, "compact")),
                ("デスクトップを表示", lambda: self.wm.toggle_showing_desktop(
                    not self.wm.get_showing_desktop())),
                None, ("外観…", partial(spawn, "xfce4-appearance-settings")),
                ("ディスプレイ…", partial(spawn, "xfce4-display-settings"))]

    def window_menu(self):
        win = self.wm.get_active_window()
        windows = self.windows()
        items = []
        if win and win in windows:
            items += [("最小化", win.minimize),
                      ("元に戻す" if win.is_maximized() else "最大化",
                       win.unmaximize if win.is_maximized() else win.maximize),
                      ("閉じる", lambda: win.close(timestamp())), None]
        return items + [(w.get_name()[:52], partial(self.focus, w)) for w in windows] or [
            ("ウインドウがありません", None)]

    def about(self):
        message("Aurora", f"Termux で動く Linux デスクトップ\nDebian 13   /   Xfwm 4\n"
                f"{self.width} × {self.height}   {DPI} dpi\n\ngithub.com/piyonakajima/termux-aurora")

    def help(self):
        message("Aurora の使い方", "虫眼鏡か Super + Space でアプリを検索。\n"
                "Dock を右クリックすると別のウインドウを開けます。\n"
                "右上のスイッチで壁紙と Dock のサイズを変更。\n"
                "終了は左上の山のアイコンから「ログアウト」を選びます。")

    def logout(self):
        if message("ログアウトしますか？", "Linux のアプリがすべて終了します。先に作業を保存してください。", True):
            self.application.quit()


def activate(app):
    if hasattr(app, "desktop"):
        app.desktop.picker.toggle()
        return
    css = Gtk.CssProvider()
    css.load_from_path(str(BASE / "shell.css"))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    app.desktop = Desktop(app)
    app.hold()
    GLib.idle_add(ready)


def ready():
    Gdk.Display.get_default().sync()
    faulthandler.cancel_dump_traceback_later()
    print("[4/4] デスクトップを作成しました。Termux:X11 を開いてください。", flush=True)
    return False


if __name__ == "__main__":
    print("  GTK を読み込みました。Aurora を起動します。")
    GLib.set_application_name("Aurora")
    GLib.set_prgname("Aurora")
    app = Gtk.Application(application_id="io.github.piyonakajima.TermuxAurora")
    app.connect("activate", activate)
    sys.exit(app.run(sys.argv))
