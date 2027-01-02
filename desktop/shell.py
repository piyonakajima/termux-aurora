#!/usr/bin/python3
"""Aurora's X11 desktop. A second activation opens the application picker."""
import datetime
import traceback
from functools import partial
import os
import signal
import sys
import time

from model import APPS, BASE, BY_ICON, CONFIG, FOLDERS, HOME, WALLS
from model import app_for, dock_metrics, wallpaper
from startup import notify_ready

if __name__ == "__main__":
    # Gdk.init_check runs inside the import and can block in native code.
    # The default SIGALRM action works even when Python cannot run handlers.
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(15)
from ui import Gdk, GLib, Gtk, Pango, Picker, message, panel, reserve, select_menu
from ui import dock_glass, style, svg, tile
if __name__ == "__main__":
    # Keep the native watchdog armed through Wnck, panel creation and X sync.
    signal.alarm(25)
    if Gdk.Display.get_default() is None:
        sys.exit(75)
from browser import Browsers
from controls import Controls
from layout import StableSize, profile, split_rect
from traffic import TrafficMeter
from stage import Stage, stage_available
from xscreen import Screen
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
        try:
            CONFIG.mkdir(exist_ok=True, parents=True)
        except OSError:
            print("設定フォルダーを作成できません。今回の変更は保存できない場合があります。")
        self.night = (CONFIG / 'night').exists()
        self.compact = (CONFIG / 'compact').exists()
        self.staging = (CONFIG / "staging").exists()
        self.pending = self.fit_timer = self.notice_timer = 0
        self.zoom_timer = 0
        self.sizes = StableSize()
        self.tiles = {}
        self.screen = Gdk.Screen.get_default()
        print("  ウインドウの一覧を取得します。")
        self.wm = Wnck.Screen.get_default()
        self.wm.force_update()
        try:
            self.xscreen = Screen()
        except Exception as exc:
            print(f"X11 に直接接続できません。GTK の画面情報を使います。{exc}")
            self.xscreen = None
        self.browsers = Browsers(self, after=GLib.timeout_add, screen=self.xscreen)
        self.metrics = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.screen, self.metrics,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        print("  壁紙、メニューバー、Dock を作成します。")
        self.desktop = panel("desktop", desktop=True)
        self.picture = Gtk.Image()
        self.desktop.add(self.picture)
        self.bar = panel("bar")
        self.dock = panel("dock")
        self.dock_bg = None
        self.picker = Picker(self.launch)
        self.controls = Controls(self)
        self.stage = Stage(self.wm, self.focus, self.schedule_fit, self.reserve_panel)
        self.toast = panel("notice")
        self.toast_label = Gtk.Label()
        self.toast_label.set_line_wrap(True)
        self.toast.add(self.toast_label)
        self.bar_icons = []
        self.last_launch = {}
        self.clock_day = 0
        self.current = None
        self.dots = {}
        self.traffic = TrafficMeter()
        self.rates = ("…", "…")
        self.make_bar()
        self.layout()
        self.screen.connect("size-changed", self.schedule)
        # Termux:X11 can resize its root without a corresponding GDK notification.
        GLib.timeout_add(700, self.watch_size)
        self.screen.connect("composited-changed", self.compositor)
        for event in ("active-window-changed", "window-opened", "window-closed"):
            self.wm.connect(event, self.update)
        self.wm.connect("window-opened", self.opened)
        GLib.timeout_add_seconds(5, self.clock)
        GLib.timeout_add(1000, self.update_traffic)
        self.update()

    def compositor(self, *_):
        for win in (self.bar, self.dock, self.picker.window, self.controls.window, self.toast):
            style(win, "solid", not self.screen.is_composited() or not self.screen.get_rgba_visual())

        self.make_dock()

    def dimensions(self):
        if self.xscreen:
            try:
                return self.xscreen.size()
            except Exception as exc:
                print(f"X11 の画面サイズを読み取れません。{exc}")
        return self.screen.get_width(), self.screen.get_height()

    def watch_size(self):
        size = self.dimensions()
        if self.sizes.changed(size):
            self.layout(size)
        elif size == self.sizes.current and self.tiles and not (self.pending or self.fit_timer):
            self.update_tiles()
        return True

    def schedule(self, *_):
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(160, self.settle)

    def settle(self):
        self.pending = 0
        self.watch_size()
        return False

    def fit_screen(self):
        self.layout()
        self.notice(f"{self.profile.mode}    {self.width} × {self.height}")

    def opened(self, _, win):
        if not win.is_skip_tasklist():
            # Some apps request their initial window size in CSS pixels.
            # Constrain the mapped frame after the WM has applied its hints.
            self.schedule_fit()

    def schedule_fit(self, *_):
        if self.fit_timer:
            GLib.source_remove(self.fit_timer)
        self.fit_timer = GLib.timeout_add(220, self.fit_windows)

    def fit_windows(self):
        self.fit_timer = 0
        if self.xscreen:
            self.xscreen.fit_windows(self.width, self.height, self.profile.bar,
                                     self.bottom, self.stage.left)
        if self.tiles:
            self.update_tiles(observe=False)
        return False

    def reserve_panel(self, win, width, **edges):
        # Avoid spawning two xprop processes per panel on every Fold resize.
        if self.xscreen:
            try:
                win.get_display().sync()
                self.xscreen.reserve(win.get_window().get_xid(), width, **edges)
                return
            except Exception as exc:
                print(f"表示領域を xprop で設定します。{exc}")
        reserve(win, width, **edges)

    def notice(self, text, ms=3200):
        if self.notice_timer:
            GLib.source_remove(self.notice_timer)
            self.notice_timer = 0
        self.toast.hide()
        if text:
            self.toast_label.set_max_width_chars(max(12, (self.width - 72) // 16))
            self.toast_label.set_text(text)
            self.toast.set_resizable(False)
            self.toast.show_all()
            w, h = self.toast.get_size()
            self.toast.move(max(0, (self.width - w) // 2), max(0, self.height - self.bottom - h - 12))
            self.notice_timer = GLib.timeout_add(ms, self.clear_notice)

    def clear_notice(self):
        self.notice_timer = 0
        self.toast.hide()
        return False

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

    def layout(self, size=None):
        self.width, self.height = size or self.dimensions()
        self.sizes.reset((self.width, self.height))
        self.profile = profile(self.width, self.height, DPI)
        self.picker.viewport = self.width, self.height
        self.picker.scale = min(self.profile.scale, max(1, self.height / 490))
        self.controls.window.hide()
        self.notice("")
        self.paint()
        self.clock()
        scale = self.profile.scale
        w, h = self.width, self.profile.bar
        logical = w / scale
        narrow = logical < 720 or self.profile.cover
        style(self.bar, "narrow", narrow)
        self.stack_rates = logical < 740
        rate_room = 64 if self.stack_rates else 180
        rate_font = round(11 * min(scale, h / 32) if self.stack_rates else 13 * scale)
        self.rate_button.set_visible(logical >= 260)
        self.draw_traffic()
        for minimum, widget in self.menus:
            widget.set_visible(logical >= minimum + rate_room and not self.profile.cover)
        self.current.set_max_width_chars(14 if logical >= 390 + rate_room else 8)
        self.app_button.set_visible(logical >= 315 + rate_room)
        for img, name in self.bar_icons:
            img.set_from_pixbuf(tile(name, round((22 if name == "home" else 18) * scale)))
        font = round((13 if narrow else 14) * scale)
        pad = round((8 if narrow else 10) * scale)
        control = max(11, round(14 * min(scale, (w - 20) / 316, (self.height - h - 20) / 284)))
        self.metrics.load_from_data(f"""
            #bar button label {{ font-size: {font}px; }}
            #bar button {{ padding: 0 {pad}px; }}
            #bar #traffic label {{
                font-family: "DejaVu Sans Mono", monospace;
                font-size: {rate_font}px;
                font-weight: 700;
            }}
            #spot entry {{ font-size: {round(21 * self.picker.scale)}px; }}
            #spot label {{ font-size: {round(15 * self.picker.scale)}px; }}
            #controls label {{ font-size: {control}px; }}
            #controls #heading {{ font-size: {control+2}px; }}
            #controls #state {{ font-size: {control-2}px; }}
        """.encode())
        if self.picker.window.is_visible():
            self.picker.position()
        self.place(self.bar, 0, 0, w, h)
        self.reserve_panel(self.bar, w, top=h)
        self.make_dock()
        print(f"X11   {w} × {self.height}   {self.profile.mode}", flush=True)

    def stage_possible(self):
        return stage_available(self.width, self.height)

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
                self.bar_icons.append((btn.get_child(), name))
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
        self.app_button = app
        app.set_no_show_all(True)
        button("ファイル", None, lambda b: select_menu(b, self.file_menu()), minimum=635)
        button("移動", None, lambda b: select_menu(b, self.places()), minimum=740)
        button("表示", None, lambda b: select_menu(b, self.options()), minimum=800)
        button("ウインドウ", None, lambda b: select_menu(b, self.window_menu()), minimum=540)
        button("ヘルプ", None, lambda b: select_menu(b, [("使い方", self.help),
                                                        ("Aurora について", self.about)]), minimum=865)
        self.date = button("00:00", None, self.calendar, end=True)
        button("コントロールセンター", "control", self.controls.toggle, end=True)
        button("検索", "find", lambda _: self.picker.toggle(), end=True)
        self.rate_button = button("通信速度", None, lambda _: self.notice(self.traffic.detail(), 6500), end=True)
        self.rate_button.set_name("traffic")
        self.rate_button.set_no_show_all(True)
        self.rate_button.set_tooltip_text("通信速度　↓ 受信　↑ 送信")

    def update_traffic(self):
        rates = self.traffic.poll()
        if rates != self.rates:
            self.rates = rates
            self.draw_traffic()
        return True

    def draw_traffic(self):
        rows = []
        for arrow, color, value in zip(("↓", "↑"), ("#a2f9e6", "#c3dfff"), self.rates):
            unit = "" if self.stack_rates else ("bps" if value[:1].isdigit() else "   ")
            text = GLib.markup_escape_text(f"{arrow}{value:>5}{unit}")
            rows.append(f'<span foreground="{color}">{text}</span>')
        self.rate_button.get_child().set_markup(("\n" if self.stack_rates else "  ").join(rows))

    def make_dock(self):
        if self.zoom_timer:
            GLib.source_remove(self.zoom_timer)
            self.zoom_timer = 0
        self.zoom_items = []
        self.hover = None
        if self.dock.get_child():
            self.dock.get_child().destroy()
        size, cell, width, height = dock_metrics(self.width, self.height, self.profile.dpi, self.compact)
        row = Gtk.Box()
        row.set_halign(Gtk.Align.CENTER)
        x = (self.width - width) // 2
        y = self.height - height - 12
        self.dock_bg = None
        if (not self.screen.is_composited() or not self.screen.get_rgba_visual()) and min(x, y) >= 0:
            stack = Gtk.Overlay()
            self.dock_bg = Gtk.Image()
            self.dock_bg.set_from_pixbuf(dock_glass(self.picture.get_pixbuf(), x, y, width, height))
            stack.add(self.dock_bg)
            stack.add_overlay(row)
            self.dock.add(stack)
        else:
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
                i = len(self.zoom_items)
                self.zoom_items.append([img, app.icon, size, min(size + 9, cell), size])
                button.connect("enter-notify-event", self.zoom, i)
                button.connect("leave-notify-event", self.zoom, None)
            row.pack_start(button, False, False, 0)
        self.place(self.dock, x, y, width, height)
        self.bottom = height + 18
        self.reserve_panel(self.dock, self.width, bottom=self.bottom)
        self.stage.layout(self.staging, self.width, self.height, self.profile.bar, self.bottom, self.profile.dpi)
        self.schedule_fit()
        self.update()

    def zoom(self, _, event, index):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.hover = index
            if not self.zoom_timer:
                self.zoom_timer = GLib.timeout_add(20, self.animate)
        return False

    def animate(self):
        moving = False
        for index, item in enumerate(self.zoom_items):
            image, name, size, largest, current = item
            distance = abs(self.hover - index) if self.hover is not None else 2
            target = (largest if not distance else (size + largest) // 2 if distance == 1 else size)
            if current != target:
                item[4] += max(-2, min(2, target - current))
                image.set_from_pixbuf(tile(name, item[4]))
                moving |= item[4] != target
        if not moving:
            self.zoom_timer = 0
        return moving

    def context(self, button, event, app):
        if event.button != 3 or not app.command:
            return False
        if app.icon == "browser":
            entries = [("新しいウインドウ", partial(self.browsers.open, new_window=True)),
                       ("Firefox（互換）", partial(self.browsers.open, Browsers.COMPAT)),
                       ("軽量ブラウザで開く", partial(self.browsers.open, Browsers.LINKS))]
        else:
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
        elif app.icon == "browser":
            self.browsers.open()
        elif app.icon == "youtube":
            self.browsers.open(Browsers.YOUTUBE)
        elif self.windows(app):
            self.focus(self.windows(app)[0])
        elif time.monotonic() - self.last_launch.get(app.icon, -10) > 1:
            self.last_launch[app.icon] = time.monotonic()
            spawn(*app.command)

    def update(self, *_):
        win = self.wm.get_active_window()
        self.current.set_text(title(win))
        if win and win in self.windows() and self.profile.cover:
            self.schedule_fit()
        running = {active_app(w) for w in self.windows()}
        for name, dot in self.dots.items():
            dot.set_opacity(1 if BY_ICON[name] in running else 0)

    def clock(self):
        now = datetime.datetime.now()
        prefix = f"{now.month}月{now.day}日({'月火水木金土日'[now.weekday()]}) " if self.width / self.profile.scale >= 620 else ""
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
        try:
            if value:
                flag.touch()
            else:
                flag.unlink(missing_ok=True)
        except OSError:
            self.notice("設定を保存できません。今回の起動中だけ変更します。")
        setattr(self, option, value)
        if option == "night":
            self.paint()
            if self.dock_bg is not None:
                self.make_dock()
        else:
            self.make_dock()

    def main_menu(self):
        return [("Aurora について", self.about), None,
                ("設定…", partial(self.launch, BY_ICON["settings"])),
                ("アプリを検索…", self.picker.toggle),
                ("画面に合わせる", self.fit_screen),
                ("テレビに映す…", partial(self.launch, BY_ICON["cast"])),
                ("YouTube", partial(self.launch, BY_ICON["youtube"])),
                (BY_ICON["piyoband"].name, partial(self.launch, BY_ICON["piyoband"])),
                ("AI 開発", partial(self.launch, BY_ICON["dev"])),
                ("タスクマネージャー…", partial(spawn, "xfce4-taskmanager")),
                ("ターミナル", partial(self.launch, BY_ICON["terminal"])),
                (BY_ICON["cluster"].name, partial(self.launch, BY_ICON["cluster"])),
                (BY_ICON["qwen"].name, partial(self.launch, BY_ICON["qwen"])),
                (BY_ICON["draw"].name, partial(self.launch, BY_ICON["draw"])),
                (BY_ICON["world"].name, partial(self.launch, BY_ICON["world"])),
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
        return [("コントロールセンター", self.controls.toggle),
                ("画面に合わせる", self.fit_screen),
                ("テレビに映す…", partial(self.launch, BY_ICON["cast"])),
                ("ステージを隠す" if self.staging else "ステージを表示", partial(self.switch, "staging")),
                (f"壁紙を「{WALLS[int(not self.night)]}」に変更", partial(self.switch, "night")),
                ("Dock を大きく" if self.compact else "Dock を小さく", partial(self.switch, "compact")),
                ("デスクトップを表示", lambda: self.wm.toggle_showing_desktop(
                    not self.wm.get_showing_desktop())),
                None, ("外観…", partial(spawn, "xfce4-appearance-settings")),
                ("ディスプレイ…", partial(spawn, "xfce4-display-settings"))]

    def tile_window(self, win, second):
        if win.is_maximized():
            win.unmaximize()
            GLib.timeout_add(180, self.tile_frame, win, second)
        else:
            self.tile_frame(win, second)

    def split_target(self, second):
        return split_rect(self.width, self.height, self.profile.bar, self.bottom,
                          self.stage.left, second)

    def update_tiles(self, observe=True):
        # Xfwm can move windows before we receive the final size of a fold.
        # Sample manual moves only on a stable display. Clients (e.g. terminals)
        # can round a requested size to their grid, so remember their actual frame.
        opened = set(self.windows())
        for win, (second, target, observed, after) in list(self.tiles.items()):
            if win not in opened or win.is_maximized() or win.is_fullscreen():
                del self.tiles[win]
            elif win.is_minimized():
                continue
            elif self.split_target(second) != target:
                self.tile_frame(win, second)
            elif observe and time.monotonic() >= after:
                frame = tuple(win.get_geometry())
                if observed is None:
                    self.tiles[win] = second, target, frame, after
                elif frame != observed:
                    del self.tiles[win]

    def tile_frame(self, win, second):
        if win not in self.windows() or win.is_fullscreen():
            return False
        target = self.split_target(second)
        if self.xscreen:
            self.xscreen.place_frame(win.get_xid(), target)
        else:
            flags = Wnck.WindowMoveResizeMask
            win.set_geometry(Wnck.WindowGravity.STATIC, flags.X | flags.Y | flags.WIDTH | flags.HEIGHT,
                             *target)
        self.tiles[win] = second, target, None, time.monotonic() + .25
        return False

    def window_menu(self):
        win = self.wm.get_active_window()
        windows = self.windows()
        items = []
        if win and win in windows:
            if not win.is_fullscreen():
                side = self.width - self.stage.left >= self.height - self.bottom - self.profile.bar
                items += [("左半分に配置" if side else "上半分に配置", partial(self.tile_window, win, False)),
                          ("右半分に配置" if side else "下半分に配置", partial(self.tile_window, win, True)), None]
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
                "右上で壁紙、Dock、ステージと画面の表示を調整。\n"
                "終了は左上の山のアイコンから「ログアウト」を選びます。")

    def logout(self):
        if message("ログアウトしますか？", "Linux のアプリがすべて終了します。先に作業を保存してください。", True):
            self.application.quit()


def activate(app):
    if hasattr(app, "desktop"):
        app.desktop.picker.toggle()
        return
    try:
        css = Gtk.CssProvider()
        css.load_from_path(str(BASE / "shell.css"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        app.desktop = Desktop(app)
    except Exception:
        # GTK catches exceptions in signal handlers and may otherwise exit 0.
        traceback.print_exc()
        app.start_failed = True
        app.quit()
        return
    app.hold()
    GLib.idle_add(ready)
    if os.environ.pop("AURORA_OPEN_CLUSTER", None) == "1":
        GLib.timeout_add(500, app.desktop.launch, BY_ICON["cluster"])
    elif os.environ.pop("AURORA_OPEN_QWEN", None) == "1":
        GLib.timeout_add(500, app.desktop.launch, BY_ICON["qwen"])
    elif os.environ.pop("AURORA_OPEN_DRAW", None) == "1":
        GLib.timeout_add(500, app.desktop.launch, BY_ICON["draw"])
    elif os.environ.pop("AURORA_OPEN_WORLD", None) == "1":
        GLib.timeout_add(500, app.desktop.launch, BY_ICON["world"])


def ready():
    Gdk.Display.get_default().sync()
    signal.alarm(0)
    print("[4/4] デスクトップを作成しました。Termux:X11 を開いてください。", flush=True)
    notify_ready()
    return False


if __name__ == "__main__":
    print("  GTK を読み込みました。Aurora を起動します。")
    GLib.set_application_name("Aurora")
    GLib.set_prgname("Aurora")
    app = Gtk.Application(application_id="io.github.piyonakajima.TermuxAurora")
    app.connect("activate", activate)
    status = app.run(sys.argv)
    sys.exit(75 if getattr(app, "start_failed", False) else status)
