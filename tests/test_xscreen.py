"""Exercise browser focus against a synthetic X11 stacking list."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from browser import Browsers

# No X server or Python Xlib installation is needed.
with patch.dict(sys.modules, {"Xlib": SimpleNamespace(
        X=SimpleNamespace(IsViewable=2), Xatom=SimpleNamespace(WINDOW=1, ATOM=2),
        display=None, protocol=None, error=SimpleNamespace(BadWindow=LookupError, BadDrawable=LookupError))}):
    sys.modules.pop("xscreen", None)
    from xscreen import Screen


class TestBrowserFocus(unittest.TestCase):
    def setUp(self):
        s = self.screen = Screen.__new__(Screen)
        s.root, s.connection, s.clients, s._activate = Mock(), Mock(), 1, Mock()
        s.atoms = dict(WM_WINDOW_TYPE=1, WM_WINDOW_TYPE_NORMAL=2, WM_STATE=3, WM_STATE_HIDDEN=4)
        self.clients = []
        s.root.get_full_property.return_value = SimpleNamespace(value=self.clients)
        s.connection.create_resource_object.side_effect = lambda _, win: win

    def add(self, name, *, minimized=False, dialog=False):
        win = Mock()
        win.get_wm_class.return_value = ("firefox", name)
        win.get_wm_transient_for.return_value = dialog
        win.get_attributes.return_value.map_state = 0 if minimized else 2
        win.get_full_property.side_effect = lambda atom, _: SimpleNamespace(
            value=[2] if atom == 1 else ([4] if minimized else []))
        self.clients.append(win)
        return win

    def test_select_visible_main_of_correct_profile(self):
        normal = self.add("Firefox-esr")
        video = self.add(Browsers.YOUTUBE)
        self.add(Browsers.COMPAT)
        self.add(Browsers.YOUTUBE, minimized=True)
        self.add(Browsers.YOUTUBE, dialog=True)
        self.add(Browsers.YOUTUBE).get_wm_class.side_effect = LookupError
        self.assertTrue(self.screen.browser(Browsers.YOUTUBE, raise_window=True))
        self.screen._activate.assert_called_once_with(video)
        self.assertTrue(self.screen.browser(Browsers.FIREFOX, raise_window=True))
        self.screen._activate.assert_called_with(normal)

    def test_minimized_video_counts_as_started_but_only_explicit_tap_restores(self):
        video = self.add(Browsers.YOUTUBE, minimized=True)
        self.assertTrue(self.screen.browser(Browsers.YOUTUBE))
        self.assertFalse(self.screen.browser(Browsers.FIREFOX))
        self.screen._activate.assert_not_called()
        self.assertTrue(self.screen.browser(Browsers.YOUTUBE, raise_window=True))
        self.screen._activate.assert_called_once_with(video)
