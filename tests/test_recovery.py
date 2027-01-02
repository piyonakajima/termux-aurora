"""Exercise the recovery desktop without a live X server or a user profile."""
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from browser import Browsers
from model import APPS, CLUSTER, DRAW, QWEN, WORLD, SEARCH_APPS, app_for, results
from popover import Menu
from recovery import Desktop


class TestRecovery(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("recovery.tk.Tk"))
        self.enterContext(patch("recovery.tk.Toplevel", side_effect=lambda *a, **kw: Mock()))
        self.enterContext(patch("recovery.tk.Canvas", side_effect=lambda *a, **kw: Mock()))
        self.meter = self.enterContext(patch("recovery.TrafficMeter")).return_value
        self.enterContext(patch("popover.glass", return_value=Mock()))
        self.enterContext(patch("recovery.DPI", 110))
        self.enterContext(patch("builtins.print"))
        cfg = self.enterContext(tempfile.TemporaryDirectory())
        self.cfg = Path(cfg)
        self.enterContext(patch("recovery.CONFIG", self.cfg))
        with patch.dict(sys.modules, {"xscreen": None}):
            self.desktop = Desktop()
        self.desktop.bar.tk.call.return_value = 38

    def test_panels_fit(self):
        d = self.desktop
        for w, h in ((320, 640), (662, 800), (1280, 800), (1920, 320),
                     (1080, 2400), (2208, 1768)):
            with self.subTest(width=w, height=h):
                d.dimensions = (w, h)
                d.layout()
                self.assertLess(d.home_end, d.find_x - d.spacing // 2)
                start, end = d.rate_bounds
                self.assertGreaterEqual(start, d.home_end)
                self.assertLessEqual(end, d.find_x - d.spacing // 2)
                self.assertTrue(all(right <= start for _, right, _ in d.shortcuts))
                for _, x, y, width, height in d.regions:
                    self.assertGreaterEqual(min(x, y), 0)
                    self.assertLessEqual(x + width, w)
                    self.assertLessEqual(y + height, h)
                for controls in (False, True):
                    menu = Menu(d, Mock(), controls)
                    self.assertLess(menu.items[-1][0] + menu.row, h - d.view.bar)
                    menu.close()

    def test_live_rates_keep_tap_region_and_do_not_repaint_unchanged_values(self):
        d = self.desktop
        d.dimensions = (1080, 2400)
        d.layout()
        bounds = d.rate_bounds
        self.meter.poll.return_value = ("1.24M", "125k")
        d.bar.itemconfigure.reset_mock()
        d.update_traffic()
        d.update_traffic()
        self.assertEqual(d.bar.itemconfigure.call_args_list,
                         [call("rx", text="↓1.24M"), call("tx", text="↑ 125k")])
        d.root.after.assert_called_with(1000, d.update_traffic)
        self.assertEqual(bounds, d.rate_bounds)
        self.meter.detail.return_value = "受信 1.24 Mbps　送信 125 kbps"
        with patch.object(d, "notice") as notice:
            d.bar_click(Mock(x=sum(bounds) // 2))
            notice.assert_called_once_with(self.meter.detail.return_value, 6500)
        d.dimensions = (1280, 800)
        d.layout()
        d.bar.itemconfigure.assert_any_call("rx", text="↓1.24Mbps")
        d.bar.itemconfigure.assert_any_call("tx", text="↑ 125kbps")

    def test_native_clock_reserves_room_for_fallback_fonts(self):
        d = self.desktop
        d.root.tk.call.assert_called_with("tk", "scaling", 110 / 72)
        d.dimensions = (2048, 1800)
        d.bar.tk.call.return_value = 350
        d.layout()
        clock_left = d.w - round(12 * d.view.scale) - 350
        self.assertLessEqual(d.control_x + d.spacing // 2, clock_left)
        self.assertLess(d.shortcuts[-1][1], d.find_x - d.spacing // 2)

    def test_dock_poll_recovers_after_temporary_x11_failure(self):
        d = self.desktop
        d.dimensions = (1080, 2038)
        d.layout()
        d.screen = Mock()
        d.screen.root.get_full_property.side_effect = [OSError("resize"), Mock(value=(123,))]
        d.screen.connection.create_resource_object.return_value.get_wm_class.return_value = ("xterm",)
        d.root.after.reset_mock()
        with patch.dict(sys.modules, {"Xlib": Mock()}):
            d.running_apps()
            d.root.after.assert_called_once()
            retry = d.root.after.call_args.args[1]
            retry()
        self.assertEqual(d.clients, (123,))
        d.dock.create_oval.assert_called_once()
        d.root.after.assert_called_with(1200, d.running_apps)

    def test_control_center_persists_flags(self):
        d = self.desktop
        d.dimensions = (1280, 800)
        d.layout()
        original = d.size
        with patch.object(d, "paint"):
            for i, key in ((1, "night"), (2, "compact")):
                for expected in (True, False):
                    menu = Menu(d, Mock(), controls=True)
                    menu.highlight(i)
                    menu.choose()
                    self.assertEqual((self.cfg / key).exists(), expected)
                    if key == "compact":
                        self.assertEqual(d.size < original, expected)

    def test_browser_shortcuts_and_named_firefox_entry(self):
        d = self.desktop
        d.dimensions = (1080, 2400)
        d.layout()
        d.dock.find_withtag.return_value = ()
        compass = next(x for canvas, x, _, key, *_ in d.icons if canvas == d.dock and key == "browser")
        left, right, _ = next(row for row in d.shortcuts if row[2].icon == "browser")
        d.open_android = Mock()
        d.browsers.open = Mock()
        for android in (False, True):
            with self.subTest(android=android):
                d.android_available = android
                d.open_android.reset_mock()
                d.browsers.open.reset_mock()
                d.dock_click(Mock(x=compass, num=1))
                d.bar_click(Mock(x=(left + right) // 2))
                d.dock_click(Mock(x=compass, num=3))
                with patch("popover.symbol"):
                    menu = Menu(d, Mock(), controls=False)
                    menu.highlight(2)  # Firefox
                    menu.choose()
                    menu = Menu(d, Mock(), controls=False)
                    menu.highlight(4)  # Links, even with a live Firefox or Android bridge
                    menu.choose()
                self.assertEqual(d.open_android.call_args_list, [call("chrome")] * (2 if android else 0))
                defaults = [] if android else [call(), call()]
                self.assertEqual(d.browsers.open.call_args_list,
                                 defaults + [call(Browsers.LINKS), call(), call(Browsers.LINKS)])

    def test_video_stays_inside_even_with_android_bridge(self):
        d = self.desktop
        d.android_available = True
        d.open_android = Mock()
        d.browsers.open = Mock()
        d.dock.find_withtag.return_value = ()
        for dims in [(1080, 2400), (2208, 1768)]:
            d.dimensions = dims
            d.layout()
            x = next(x for canvas, x, _, key, *_ in d.icons if canvas == d.dock and key == "youtube")
            d.dock_click(Mock(x=x, num=1))
            with patch("popover.symbol"):
                menu = Menu(d, Mock(), controls=False)
                menu.highlight(5)
                menu.choose()
        self.assertEqual(d.browsers.open.call_args_list, [call(Browsers.YOUTUBE)] * 4)
        d.open_android.assert_not_called()

    def test_piyo_dock_launch_and_focus(self):
        d = self.desktop
        d.dock.find_withtag.return_value = ()
        with patch("recovery.subprocess.Popen") as start, patch.object(d, "focus_existing") as focus:
            focus.return_value = False
            for dims in [(320, 640), (1080, 2400), (2208, 1768)]:
                d.dimensions = dims
                d.layout()
                _, x, _, _, size, _ = next(
                    item for item in d.icons if item[0] == d.dock and item[3] == "piyoband")
                self.assertGreaterEqual(size, 24)
                self.assertLessEqual(x + size // 2, d.regions[-1][3])
                d.dock_click(Mock(x=x, num=1))
                focus.assert_called_with(app_for("PiyoBandPlayer"))
                start.assert_called_once()
                self.assertEqual(start.call_args.args[0],
                                 ("dbus-run-session", "--", "/opt/aurora/piyo-band-player"))
                focus.return_value = True

    def test_picker_survives_keyboard_resize(self):
        d = self.desktop
        d.screen = Mock()
        d.screen.size.side_effect = [(1080, 2300), (1080, 400), (1080, 1300), (1080, 1300)]
        d.tick()
        d.picker = Mock()
        d.picker.rows.curselection.return_value = (2,)
        d.tick()
        d.tick()
        self.assertEqual(d.h, 2300)
        d.tick()
        self.assertEqual(d.h, 1300)
        d.picker.destroy.assert_not_called()
        d.picker.geometry.assert_called_once()
        d.picker.rows.see.assert_called_once_with(2)
        d.screen.fit_windows.assert_called_with(d.w, d.h, d.view.bar, d.regions[-1][-1] + 18)

    def test_picker_touch_swipe_blank_tap_and_launch(self):
        d = self.desktop
        d.dimensions = (420, 860)
        d.layout()
        d.launch = Mock()
        widgets = {name: self.enterContext(patch("recovery.tk." + name))
                   for name in ("Listbox", "Frame", "Button", "Entry", "StringVar")}
        rows = widgets["Listbox"].return_value
        rows.curselection.return_value = ()
        rows.winfo_width.return_value = 300
        rows.bbox.return_value = (0, 0, 130, 32)
        rows.nearest.return_value = 0
        widgets["StringVar"].return_value.get.return_value = "terminal"
        d.search()
        events = {key: callback for key, callback in (args.args for args in rows.bind.call_args_list)}
        rows.curselection.return_value = (0,)
        tap = Mock(x=15, y=20)
        blank = Mock(x=15, y=140)
        query = widgets["StringVar"].return_value
        refresh = query.trace_add.call_args.args[1]
        query.get.return_value = "no such app"
        refresh()
        events["<Button-1>"](tap)
        events["<ButtonRelease-1>"](tap)
        d.launch.assert_not_called()
        query.get.return_value = "terminal"
        refresh()
        events["<Button-1>"](blank)
        events["<ButtonRelease-1>"](blank)
        events["<Button-1>"](tap)
        events["<B1-Motion>"](blank)
        events["<ButtonRelease-1>"](tap)
        rows.yview_scroll.assert_called()
        d.launch.assert_not_called()
        events["<Button-1>"](tap)
        # Cancelling an in-flight press on resize prevents a spurious launch.
        d.dimensions = (720, 205)
        d.layout()
        events["<ButtonRelease-1>"](tap)
        d.launch.assert_not_called()
        geom = d.picker.geometry.call_args.args[0]
        w, h, x, y = map(int, re.findall(r'\d+', geom))
        self.assertLessEqual(x + w, d.w)
        self.assertLessEqual(y + h, d.regions[-1][2])
        events["<Button-1>"](tap)
        events["<ButtonRelease-1>"](tap)
        self.assertEqual(d.launch.call_args.args[0].icon, "terminal")
        self.assertIsNone(d.picker)
        query.trace_remove.assert_called_once_with("write", query.trace_add.return_value)

    def test_last_control_opens_cast_with_keyboard(self):
        d = self.desktop
        d.dimensions = (1280, 800)
        d.layout()
        d.launch = Mock()
        d.menu = menu = Menu(d, Mock(), controls=True)
        menu.key(Mock(keysym="End"))
        d.launch.assert_not_called()
        menu.key(Mock(keysym="Return"))
        d.launch.assert_called_once()
        self.assertEqual(d.launch.call_args.args[0].command, ("python3", "/opt/aurora/cast.py"))

    def test_cluster_search_and_menu(self):
        self.assertEqual(app_for("AuroraCluster"), CLUSTER)
        self.assertEqual(CLUSTER.name, "クラスタ管理")
        self.check_search_and_menu(CLUSTER, ("GPU", "cluster", "クラスタ管理", "クラスター"), 4)

    def test_qwen_search_and_menu(self):
        self.assertEqual(app_for("AuroraQwen"), QWEN)
        self.assertEqual(QWEN.name, "ローカルAI（Qwen）")
        self.check_search_and_menu(QWEN, ("Qwen", "LLM", "ローカルAI", "チャット"), 3)

    def test_draw_search_and_menu(self):
        self.assertEqual(app_for("AuroraDraw"), DRAW)
        self.check_search_and_menu(DRAW, ("画像生成", "Hassaku", "draw", "イラスト"), 2)

    def test_world_search_and_menu(self):
        self.assertEqual(app_for("AuroraWorld"), WORLD)
        self.check_search_and_menu(WORLD, ("ダンジョン", "住人", "world", "ミカ"), 1)

    def test_world_starts_once_and_raises_existing_window(self):
        self.check_single_instance(WORLD, "WORLD", "AuroraWorld", "/opt/aurora/world.py")

    def test_draw_starts_once_and_raises_existing_window(self):
        self.check_single_instance(DRAW, "DRAW", "AuroraDraw", "/opt/aurora/draw.py")

    def check_search_and_menu(self, app, queries, steps_from_end):
        self.assertNotIn(app, APPS)
        entries = [(a.name, f"{a.name} {a.icon} {a.keywords}".casefold(), a) for a in SEARCH_APPS]
        for query in queries:
            self.assertEqual(results(entries, query)[0][2], app)
        d = self.desktop
        d.launch = Mock()
        for dims, android in [((1280, 800), False), ((420, 860), True), ((640, 180), True)]:
            d.dimensions = dims
            d.android_available = android
            d.layout()
            with patch("popover.symbol"):
                d.menu = menu = Menu(d, Mock(), controls=False)
            menu.canvas.canvasy.side_effect = lambda y: y
            menu.key(Mock(keysym="End"))
            for _ in range(steps_from_end):
                menu.key(Mock(keysym="Up"))
            menu.key(Mock(keysym="Return"))
            d.launch.assert_called_once_with(app)
            d.launch.reset_mock()

    def test_cluster_starts_once_and_raises_existing_window(self):
        self.check_single_instance(CLUSTER, "CLUSTER", "AuroraCluster", "/opt/aurora/cluster.py")

    def test_qwen_starts_once_and_raises_existing_window(self):
        self.check_single_instance(QWEN, "QWEN", "AuroraQwen", "/opt/aurora/qwen.py")

    def check_single_instance(self, app, key, wm_class, script):
        d = self.desktop
        flag, bridge = f"AURORA_OPEN_{key}", f"AURORA_{key}"
        with patch.dict(os.environ, {flag: "1", bridge: "/tmp/test"}):
            for dims in ((420, 860), (1080, 2400)):
                d.dimensions = dims
                d.layout()
            self.assertEqual(d.root.after.call_args_list.count(call(500, d.launch, app)), 1)
            self.assertNotIn(flag, os.environ)
            self.assertEqual(os.environ[bridge], "/tmp/test")
        with patch("recovery.subprocess.Popen") as start, patch.dict(sys.modules, {"Xlib": Mock()}):
            d.screen = Mock()
            d.screen.root.get_full_property.return_value.value = [123]
            win = d.screen.connection.create_resource_object.return_value
            win.get_wm_class.return_value = ("AuroraQwen" if app == CLUSTER else "AuroraCluster",)
            d.launch(app)
            start.assert_called_once()
            self.assertEqual(start.call_args.args[0][-2:], ("python3", script))
            win.get_wm_class.return_value = ("tk", wm_class)
            d.launch(app)
            d.screen._activate.assert_called_once_with(win)
            start.assert_called_once()

    def test_menu_scroll_and_fold_do_not_select_an_action(self):
        d = self.desktop
        d.dimensions = (640, 180)
        d.android_available = True
        d.layout()
        d.launch = Mock()
        d.logout = Mock()
        with patch("popover.symbol"), patch("recovery.tile"):
            d.menu = menu = Menu(d, Mock(), controls=False)
            menu.canvas.canvasy.side_effect = lambda y: y
            self.assertGreater(menu.content, menu.height)
            menu.press(Mock(y=120))
            menu.release(Mock(y=25))
            menu.canvas.yview_moveto.assert_called()
            menu.key(Mock(keysym="End"))
            self.assertEqual(menu.selected, len(menu.items) - 1)
            d.dimensions = (1080, 2400)
            d.layout()
            menu.window.destroy.assert_called_once()
            self.assertEqual(d.menu.selected, len(menu.items) - 1)
            self.assertEqual(d.menu.content, d.menu.height)
        d.launch.assert_not_called()
        d.logout.assert_not_called()

    def test_ready_is_once_even_before_first_paint(self):
        d = self.desktop
        with patch("recovery.notify_ready") as ready:
            for dims in [(1080, 2400), (1080, 1040), (2208, 1768)]:
                d.dimensions = dims
                d.layout()
            ready.assert_called_once()


if __name__ == "__main__":
    unittest.main()
