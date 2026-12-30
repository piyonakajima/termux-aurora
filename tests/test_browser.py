"""Run with plain Python, without GTK, Tk, a display or real browsers."""
import io
from pathlib import Path
import subprocess
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from browser import Browsers, START, LINKS_START, CJK_MONO, compatibility_profile, report_firefox_errors


class TestBrowsers(unittest.TestCase):
    def setUp(self):
        self.timers = []
        self.screen = Mock()
        self.screen.browser.return_value = False
        self.desktop = SimpleNamespace(width=1100, height=900, notice=Mock())
        self.browser = Browsers(self.desktop, after=self.schedule, screen=self.screen)
        self.firefox, self.links = Mock(), Mock()
        self.firefox.poll.return_value = self.links.poll.return_value = None
        self.spawn = self.enterContext(patch("browser.subprocess.Popen",
                                              side_effect=[self.firefox, self.links]))
        self.clock = self.enterContext(patch("browser.monotonic", return_value=0))

    def schedule(self, ms, callback, *args):
        self.timers.append((ms, callback, args))

    def tick(self):
        _, callback, args = self.timers.pop(0)
        self.assertFalse(callback(*args))  # GLib must not repeat automatically.

    def test_normal_launch_and_exit(self):
        with patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/test",
                                       "MOZ_X11_EGL": "1",
                                       "MOZ_DISABLE_CONTENT_SANDBOX": "1",
                                       "MOZ_FAKE_NO_SANDBOX": "1"}, clear=True):
            self.browser.open()
        cmd = self.spawn.call_args.args[0]
        env = self.spawn.call_args.kwargs["env"]
        self.assertEqual(cmd, ["firefox-esr", "--width", "1064", "--height", "716",
                               "--new-window", START])
        self.assertNotIn("MOZ_DISABLE_CONTENT_SANDBOX", env)
        self.assertNotIn("MOZ_FAKE_NO_SANDBOX", env)
        self.assertNotIn("MOZ_X11_EGL", env)
        self.assertEqual(env["GDK_GL"], "disable")
        self.screen.browser.return_value = True
        self.tick()
        self.desktop.notice.assert_called_with("")
        self.firefox.poll.return_value = 0
        self.tick()
        self.assertFalse(self.timers or self.browser.processes or self.browser.pending)

    def test_stock_firefox_keeps_its_profile_and_explicit_gtk_settings(self):
        for mode, gtk, expected in (("0", None, None), ("1", "software-draw", "software-draw")):
            env = {"AURORA_FIREFOX_SPEED": mode}
            if gtk:
                env["GDK_GL"] = gtk
            with patch.dict("os.environ", env, clear=True), patch("browser.compatibility_profile") as seed:
                Browsers(self.desktop, after=self.schedule, screen=self.screen).open()
                seed.assert_not_called()
            self.assertNotIn("--profile", self.spawn.call_args.args[0])
            child = self.spawn.call_args.kwargs["env"]
            self.assertNotIn("AURORA_FIREFOX_SPEED", child)
            self.assertEqual(child.get("GDK_GL"), expected)

    def test_lightweight_search_does_not_require_javascript(self):
        from html.parser import HTMLParser
        from urllib.parse import urlparse
        self.browser.open(Browsers.LINKS)
        cmd = self.spawn.call_args.args[0]
        self.assertEqual(cmd[-1], LINKS_START)
        for flag in ("-font-monospaced", "-font-monospaced-bold"):
            self.assertEqual(cmd[cmd.index(flag) + 1], CJK_MONO)
        self.assertNotEqual(START, LINKS_START)
        self.assertEqual(urlparse(LINKS_START).scheme, "file")
        tags = []
        parser = HTMLParser()
        parser.handle_starttag = lambda tag, attrs: tags.append((tag, dict(attrs)))
        parser.feed(Path(urlparse(LINKS_START).path).read_text())
        self.assertEqual([(a["method"], a["action"]) for t, a in tags if t == "form"],
                         [("get", "https://lite.duckduckgo.com/lite/")])
        self.assertTrue(any(t == "input" and a.get("name") == "q" for t, a in tags))
        self.assertFalse(any(t == "script" or "src" in a for t, a in tags))

    def test_compat_does_not_reuse_regular_profile_or_relax_sandbox(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        self.screen.browser.side_effect = lambda kind, **kw: kind == Browsers.FIREFOX
        self.browser.open()
        self.spawn.assert_not_called()
        with patch.dict("os.environ", {"MOZ_X11_EGL": "0"}):
            self.browser.open(Browsers.COMPAT)
        cmd = self.spawn.call_args.args[0]
        env = self.spawn.call_args.kwargs["env"]
        self.assertNotIn("MOZ_X11_EGL", env)
        self.assertEqual(env["GDK_GL"], "disable")
        self.assertIn("--new-instance", cmd)
        self.assertEqual(cmd[cmd.index("--class") + 1], Browsers.COMPAT)
        path = Path(cmd[cmd.index("--profile") + 1])
        self.assertEqual(path, root / "firefox-compat")
        prefs = (path / "user.js").read_text()
        self.assertIn('user_pref("gfx.webrender.software", true)', prefs)
        self.assertIn('user_pref("gfx.x11-egl.force-disabled", true)', prefs)
        self.assertIn('user_pref("widget.dmabuf.enabled", false)', prefs)
        self.assertIn('user_pref("dom.ipc.processPrelaunch.enabled", false)', prefs)
        self.assertNotIn("sandbox", prefs)
        self.assertNotIn("fission", prefs)
        self.browser.open(Browsers.COMPAT)
        self.assertEqual(self.spawn.call_count, 1)
        self.screen.browser.side_effect = None
        self.screen.browser.return_value = True
        self.tick()
        self.assertFalse(self.browser.pending)

    def test_upgrade_stock_compat_once_preserving_scale_and_custom_edits(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        prefs = compatibility_profile(144) / "user.js"
        fresh = prefs.read_bytes()
        old = fresh.split(b'user_pref("gfx.x11-egl.force-disabled"')[0]
        self.assertIn(b'"1.50"', old)
        prefs.write_bytes(old)
        for _ in range(2):
            compatibility_profile(110)
            self.assertEqual(prefs.read_bytes(), fresh)
        custom = old.replace(b'Count", 2', b'Count", 4')
        self.assertNotEqual(old, custom)
        prefs.write_bytes(custom)
        compatibility_profile(144)
        self.assertEqual(prefs.read_bytes(), custom)
        prefs.rename(root / "custom")
        (root / "custom").write_bytes(old)
        prefs.symlink_to(root / "custom")
        compatibility_profile(144)
        self.assertEqual(prefs.read_bytes(), old)

    def test_video_is_an_independent_x11_window_with_audio(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        self.screen.browser.side_effect = lambda kind, **kw: kind != Browsers.YOUTUBE
        with patch.dict("os.environ", {"PULSE_SERVER": "unix:/test/native", "PULSE_COOKIE": "/test/cookie",
                                       "AURORA_ANDROID": "/test/pipe", "AURORA_CAST": "/test/cast",
                                       "MOZ_X11_EGL": "1"}, clear=True):
            self.browser.open(Browsers.YOUTUBE)
            self.browser.open(Browsers.YOUTUBE)
        self.spawn.assert_called_once()
        cmd = self.spawn.call_args.args[0]
        env = self.spawn.call_args.kwargs["env"]
        self.assertEqual(cmd[:3], ["dbus-run-session", "--", "firefox-esr"])
        self.assertEqual(cmd[-1], "https://www.youtube.com/")
        self.assertEqual(cmd[cmd.index("--class") + 1], Browsers.YOUTUBE)
        self.assertEqual(Path(cmd[cmd.index("--profile") + 1]), root / "firefox-youtube")
        self.assertNotIn("MOZ_X11_EGL", env)
        self.assertNotIn("AURORA_ANDROID", env)
        self.assertNotIn("AURORA_CAST", env)
        self.assertEqual(env["MOZ_SHM_NO_SEALS"], "1")
        self.assertEqual(env["PULSE_SERVER"], "unix:/test/native")
        self.assertEqual(env["PULSE_COOKIE"], "/test/cookie")
        prefs = (root / "firefox-youtube" / "user.js").read_text()
        self.assertIn('user_pref("media.av1.enabled", false)', prefs)
        self.assertNotIn("sandbox", prefs)
        self.assertNotIn("fission", prefs)
        self.clock.return_value = 13
        self.tick()
        self.spawn.assert_called_once()
        self.assertIn("YouTube", self.desktop.notice.call_args.args[0])
        self.browser.open(Browsers.YOUTUBE)
        self.assertNotIn("起動中", self.desktop.notice.call_args.args[0])
        self.spawn.assert_called_once()

    def test_youtube_recovery_is_explicit_and_does_not_edit_other_profiles(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        usual = compatibility_profile(144, youtube=True) / "user.js"
        original = usual.read_bytes()
        self.assertNotIn(b"baselinejit", original)
        usual.write_bytes(original + b"// keep\n")
        self.firefox.stdout = io.BytesIO(b"")
        with patch.dict("os.environ", AURORA_YOUTUBE_COMPAT="1", AURORA_FIREFOX_SPEED="0"):
            self.browser.open(Browsers.YOUTUBE)
        cmd = self.spawn.call_args.args[0]
        self.assertEqual(cmd[-1], "https://www.youtube.com/")
        self.assertEqual(self.spawn.call_args.kwargs["stderr"], subprocess.STDOUT)
        self.assertEqual(self.spawn.call_args.kwargs["stdout"], subprocess.PIPE)
        profile = Path(cmd[cmd.index("--profile") + 1])
        self.assertEqual(profile, root / "firefox-youtube-compat")
        prefs = (profile / "user.js").read_text()
        self.assertIn('user_pref("gfx.e10s.font-list.shared", false);', prefs)
        self.assertNotIn(b"font-list.shared", original)
        for opt in ("baselinejit", "ion", "native_regexp", "jithints", "self_hosted.use_shared_memory"):
            self.assertIn(f'user_pref("javascript.options.{opt}", false);', prefs)
        for disabled in ("sandbox", "fission", "javascript.enabled"):
            self.assertNotIn(disabled, prefs)
        self.assertEqual(usual.read_bytes(), original + b"// keep\n")

    def test_desktop_recovery_uses_matching_settings_in_separate_profiles(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        self.firefox.stdout, self.links.stdout = io.BytesIO(), io.BytesIO()
        with patch.dict("os.environ", {"AURORA_FIREFOX_COMPAT": "1",
                                       "DBUS_SESSION_BUS_ADDRESS": "unix:path=/test"}, clear=True):
            self.browser.open()
            self.browser.open(Browsers.YOUTUBE)
        self.assertEqual(self.spawn.call_count, 2)
        for call, kind, profile, url in (
                (self.spawn.call_args_list[0], Browsers.FIREFOX, "firefox-desktop-compat", START),
                (self.spawn.call_args_list[1], Browsers.YOUTUBE, "firefox-youtube-compat", "https://www.youtube.com/")):
            cmd, env = call.args[0], call.kwargs["env"]
            self.assertEqual(cmd[0], "firefox-esr")
            self.assertEqual(cmd[-1], url)
            self.assertIn("--new-instance", cmd)
            self.assertEqual(cmd[cmd.index("--profile") + 1], str(root / profile))
            self.assertEqual(cmd[cmd.index("--class") + 1], kind)
            self.assertEqual(env["GDK_GL"], "disable")
            self.assertNotIn("AURORA_FIREFOX_COMPAT", env)
            self.assertEqual(call.kwargs["stdout"], subprocess.PIPE)
        prefs = (root / "firefox-desktop-compat" / "user.js").read_text()
        self.assertEqual(prefs, (root / "firefox-youtube-compat" / "user.js").read_text())
        self.assertIn('user_pref("gfx.e10s.font-list.shared", false);', prefs)
        self.assertIn('user_pref("media.av1.enabled", false);', prefs)
        for opt in ("baselinejit", "ion", "native_regexp"):
            self.assertIn(f'user_pref("javascript.options.{opt}", true);', prefs)
        for opt in ("jithints", "self_hosted.use_shared_memory"):
            self.assertIn(f'user_pref("javascript.options.{opt}", false);', prefs)
        for key in ("sandbox", "fission", "security."):
            self.assertNotIn(key, prefs)
        self.assertFalse((root / "firefox-compat").exists())

    def test_switch_exact_recovery_seeds_in_place_and_back(self):
        from firefox_probe import NO_SHARED_LIST
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        for youtube in (False, True):
            with self.subTest(youtube=youtube):
                profile = compatibility_profile(144, youtube=youtube, recovery=True)
                prefs = profile / "user.js"
                prefs.chmod(0o600)
                legacy = prefs.read_bytes()
                cookies = profile / "cookies.sqlite"
                cookies.write_bytes(b"keep")
                for prior in (legacy, legacy.removesuffix(NO_SHARED_LIST.encode()),
                              legacy.split(b'user_pref("gfx.x11-egl.force-disabled"')[0]):
                    prefs.write_bytes(prior)
                    self.assertEqual(compatibility_profile(110, youtube=youtube, recovery=True,
                                                           speed=True), profile)
                    fast = prefs.read_bytes()
                    self.assertIn(b'"1.50"', fast)
                    self.assertIn(b'"javascript.options.ion", true', fast)
                    self.assertIn(NO_SHARED_LIST.encode(), fast)
                    self.assertEqual(prefs.stat().st_mode & 0o777, 0o600)
                    with patch("browser.os.replace") as replace:
                        compatibility_profile(110, youtube=youtube, recovery=True, speed=True)
                        replace.assert_not_called()
                    compatibility_profile(110, youtube=youtube, recovery=True, speed=False)
                    self.assertEqual(prefs.read_bytes(), legacy)
                    self.assertEqual(cookies.read_bytes(), b"keep")

    def test_speed_change_protects_custom_read_only_and_linked_profiles(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        for fast in (False, True):
            prefs = compatibility_profile(144, recovery=True, speed=fast) / "user.js"
            original = prefs.read_bytes()
            def switch():
                compatibility_profile(144, recovery=True, speed=not fast)
            custom = original.replace(b'Count", 2', b'Count", 3')
            self.assertNotEqual(original, custom)
            prefs.write_bytes(custom)
            switch()
            self.assertEqual(prefs.read_bytes(), custom)
            prefs.write_bytes(original)
            prefs.chmod(0o400)
            switch()
            self.assertEqual(prefs.read_bytes(), original)
            prefs.chmod(0o600)
            linked = root / "other"
            linked.hardlink_to(prefs)
            switch()
            self.assertTrue(prefs.samefile(linked))
            prefs.unlink()
            prefs.symlink_to(linked)
            switch()
            self.assertTrue(prefs.is_symlink())
            self.assertEqual(linked.read_bytes(), original)
            prefs.unlink()
            linked.unlink()

    def test_failed_seed_switch_keeps_working_profile(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        prefs = compatibility_profile(144, recovery=True) / "user.js"
        old = prefs.read_bytes()
        with patch("browser.os.replace", side_effect=OSError()), self.assertRaises(OSError):
            compatibility_profile(144, recovery=True, speed=True)
        self.assertEqual(prefs.read_bytes(), old)
        self.assertEqual(list(prefs.parent.iterdir()), [prefs])

    def test_tk_recovery_reuses_compass_profile_for_extra_window(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        self.firefox.stdout, self.links.stdout = io.BytesIO(), io.BytesIO()
        tk = SimpleNamespace(w=662, h=800, screen=self.screen, root=SimpleNamespace(after=self.schedule),
                             notice=Mock())
        browser = Browsers(tk)
        with patch.dict("os.environ", {"AURORA_FIREFOX_COMPAT": "1"}, clear=True):
            browser.open()
            self.screen.browser.return_value = True
            browser.open()
            self.spawn.assert_called_once()
            browser.open(new_window=True)
        cmd = self.spawn.call_args.args[0]
        self.assertEqual(cmd[:3], ["dbus-run-session", "--", "firefox-esr"])
        self.assertNotIn("--new-instance", cmd)
        self.assertEqual(cmd[cmd.index("--profile") + 1], str(root / "firefox-desktop-compat"))
        self.assertEqual(cmd[-2:], ["--new-window", START])
        self.assertIs(browser.processes[Browsers.FIREFOX], self.firefox)

    def test_youtube_only_option_does_not_change_compass_or_second_tap(self):
        with patch.dict("os.environ", {"AURORA_YOUTUBE_COMPAT": "1"}, clear=True):
            self.browser.open()
        self.assertNotIn("--profile", self.spawn.call_args.args[0])
        with patch.dict("os.environ", {"AURORA_FIREFOX_COMPAT": "1"}, clear=True):
            self.browser.open()
        self.assertEqual(self.spawn.call_args.args[0][0], "links2")
        self.assertNotIn("AURORA_FIREFOX_COMPAT", self.spawn.call_args.kwargs["env"])

    def test_recovery_appends_font_pref_only_to_stock_predecessor(self):
        from firefox_probe import NO_SHARED_LIST
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        prefs = compatibility_profile(144, youtube=True, recovery=True) / "user.js"
        new = prefs.read_text()
        old = new.removesuffix(NO_SHARED_LIST)
        self.assertNotEqual(new, old)
        prefs.write_text(old)
        for _ in range(2):
            compatibility_profile(110, youtube=True, recovery=True)
            self.assertEqual(prefs.read_text(), new)
        custom = old.replace('Count", 2', 'Count", 4')
        self.assertNotEqual(custom, old)
        prefs.write_text(custom)
        compatibility_profile(144, youtube=True, recovery=True)
        self.assertEqual(prefs.read_text(), custom)
        prefs.write_text(old)
        (root / "backup").hardlink_to(prefs)
        compatibility_profile(144, youtube=True, recovery=True)
        self.assertEqual(prefs.read_text(), old)

    def test_diagnostics_exclude_raw_logs_and_deduplicate_signals(self):
        stream = io.BytesIO(b"unrelated private path\n"
                            b"[Parent] process 123 exited on signal 11: private URL\n" * 2 +
                            b"IPDL protocol error: Shared memory PlatformHandle is not safe to map\n"
                            b'Sandbox: seccomp sandbox violation: private\n'
                            b'error: expected absolute path: "--shm-helper"\n'
                            + b'[GFX1]: no fonts - init: 1 fonts: 247 loader: 0 private\n' * 3)
        with patch("sys.stdout", new=io.StringIO()) as out:
            report_firefox_errors(stream)
        self.assertTrue(stream.closed)
        self.assertNotIn("private", out.getvalue())
        self.assertEqual(out.getvalue().count("SIGNAL 11"), 1)
        self.assertEqual(out.getvalue().count("FONT"), 1)
        self.assertEqual(out.getvalue().count("SYSVIPC"), 1)
        self.assertIn("SHM", out.getvalue())
        self.assertIn("SECCOMP", out.getvalue())

    def test_video_in_gtk_reuses_dedicated_window(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        with patch.dict("os.environ", {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/test"}):
            self.browser.open(Browsers.YOUTUBE)
        self.assertEqual(self.spawn.call_args.args[0][0], "firefox-esr")
        self.screen.browser.return_value = True
        self.browser.open(Browsers.YOUTUBE)
        self.screen.browser.assert_called_with(Browsers.YOUTUBE, raise_window=True)
        self.spawn.assert_called_once()

    def test_retry_video_before_failed_process_timer_runs(self):
        with tempfile.TemporaryDirectory() as tmp, patch("browser.CONFIG", Path(tmp)):
            self.browser.open(Browsers.YOUTUBE)
            self.firefox.poll.return_value = -9
            self.browser.open(Browsers.YOUTUBE)
            self.assertEqual(self.spawn.call_count, 2)
            self.tick()  # obsolete callback for the exited process
            self.assertIn(Browsers.YOUTUBE, self.browser.pending)
            self.screen.browser.return_value = True
            self.browser.open(Browsers.YOUTUBE, new_window=True)
            self.assertNotIn(Browsers.YOUTUBE, self.browser.pending)
            self.assertEqual(self.spawn.call_count, 2)

    def test_slow_firefox_cannot_launch_links_over_youtube(self):
        with tempfile.TemporaryDirectory() as tmp, patch("browser.CONFIG", Path(tmp)):
            self.browser.open()
            self.browser.open(Browsers.YOUTUBE)
            self.desktop.notice.reset_mock()
            self.clock.return_value = 13
            self.tick()
            self.assertEqual(self.spawn.call_count, 2)
            self.desktop.notice.assert_not_called()
            self.firefox.kill.assert_not_called()

    def test_transient_x11_failure_recovers_and_preserves_newer_notice(self):
        self.screen.browser.side_effect = [RuntimeError("temporary"), True, True]
        self.desktop.notice_timer = 1
        self.browser.open()
        self.desktop.notice.reset_mock()
        self.desktop.notice_timer = 2
        self.tick()
        self.assertFalse(self.browser.pending)
        self.desktop.notice.assert_not_called()
        self.browser.open()
        self.spawn.assert_called_once()

    def test_live_screen_before_cover_resize_and_stage_reflow(self):
        self.screen.size.return_value = (420, 860)
        self.desktop.stage = SimpleNamespace(left=128)
        self.assertEqual(self.browser.dimensions(144)[0], 384)
        self.screen.size.return_value = (1080, 2400)
        self.assertGreater(self.browser.dimensions(144)[1], 1500)
        self.screen.size.return_value = (1440, 960)
        self.assertLessEqual(self.browser.dimensions(144)[0], 1440 - 128)
        self.screen.size.return_value = (660, 190)
        tk = SimpleNamespace(w=1440, h=960, screen=self.screen, root=Mock())
        self.assertLess(Browsers(tk).dimensions(144)[1], 160)
        self.screen.size.return_value = (0, 0)
        self.assertEqual(Browsers(tk).dimensions(144)[0], 1404)

    def test_compat_preserves_edited_preferences(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("browser.CONFIG", root))
        path = root / "firefox-compat"
        path.mkdir()
        (path / "user.js").write_text("// kept")
        self.browser.open(Browsers.COMPAT)
        self.assertEqual((path / "user.js").read_text(), "// kept")

    def test_second_tap_during_resize(self):
        self.browser.open()
        self.desktop.width = 420
        self.browser.open()
        self.assertIn("384x716", self.spawn.call_args.args[0])
        self.clock.return_value = 20
        self.screen.browser.return_value = True
        self.tick()  # Late primary timer cannot launch Links again.
        self.tick()
        self.browser.open()
        self.screen.browser.assert_called_with(Browsers.FIREFOX, raise_window=True)
        self.assertEqual(self.spawn.call_count, 2)
        self.firefox.kill.assert_not_called()
        self.firefox.terminate.assert_not_called()

    def test_extra_window_does_not_replace_primary(self):
        self.browser.open()
        self.screen.browser.return_value = True
        self.tick()
        self.browser.open(new_window=True)
        self.assertEqual(self.spawn.call_count, 2)
        self.assertIn("--new-window", self.spawn.call_args.args[0])
        self.assertIs(self.browser.processes[Browsers.FIREFOX], self.firefox)
        self.assertFalse(self.browser.pending)

    def test_tk_without_bus_or_probe(self):
        tk = SimpleNamespace(w=662, h=800, screen=None, root=SimpleNamespace(after=self.schedule),
                             notice=Mock())
        browser = Browsers(tk)
        with patch.dict("os.environ", {}, clear=True):
            browser.open()
        self.assertEqual(self.spawn.call_args.args[0][:3], ["dbus-run-session", "--", "firefox-esr"])
        self.clock.return_value = 13
        self.tick()
        self.assertEqual(self.spawn.call_count, 1)
        browser.open()
        self.assertEqual(self.spawn.call_args.args[0][0], "links2")

    def test_failure_reuses_running_links(self):
        self.browser.open()
        self.firefox.poll.return_value = 1
        self.screen.browser.side_effect = lambda kind, **kw: kind == Browsers.LINKS
        self.clock.return_value = 2
        self.tick()
        self.screen.browser.assert_called_with(Browsers.LINKS, raise_window=True)
        self.assertEqual(self.spawn.call_count, 1)
        self.assertFalse(self.timers)

    def test_both_commands_missing(self):
        self.spawn.side_effect = FileNotFoundError()
        self.browser.open()
        self.assertEqual(self.spawn.call_count, 2)
        self.assertIn("Termux", self.desktop.notice.call_args.args[0])
        self.assertFalse(self.timers or self.browser.pending)


if __name__ == "__main__":
    unittest.main()
