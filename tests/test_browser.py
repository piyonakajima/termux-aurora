"""Run with plain Python, without GTK, Tk, a display or real browsers."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from browser import Browsers, START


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
                                       "MOZ_DISABLE_CONTENT_SANDBOX": "1",
                                       "MOZ_FAKE_NO_SANDBOX": "1"}):
            self.browser.open()
        cmd = self.spawn.call_args.args[0]
        env = self.spawn.call_args.kwargs["env"]
        self.assertEqual(cmd, ["firefox-esr", "--width", "1064", "--height", "716",
                               "--new-window", START])
        self.assertNotIn("MOZ_DISABLE_CONTENT_SANDBOX", env)
        self.assertNotIn("MOZ_FAKE_NO_SANDBOX", env)
        self.assertEqual(env["MOZ_X11_EGL"], "0")
        self.screen.browser.return_value = True
        self.tick()
        self.desktop.notice.assert_called_with("")
        self.firefox.poll.return_value = 0
        self.tick()
        self.assertFalse(self.timers or self.browser.processes or self.browser.pending)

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
        self.screen.browser.assert_called_with(False, raise_window=True)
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
        self.assertIs(self.browser.processes[False], self.firefox)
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
        self.screen.browser.side_effect = lambda light, **kw: light
        self.clock.return_value = 2
        self.tick()
        self.screen.browser.assert_called_with(True, raise_window=True)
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
