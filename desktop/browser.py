"""Nonblocking browser launch and window reuse for the GTK and Tk desktops."""
import os
import subprocess
from time import monotonic

from model import BASE

START = (BASE / "start.html").as_uri()
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


class Browsers:
    def __init__(self, desktop, *, after=None, screen=None):
        self.desktop = desktop
        # GTK supplies GLib.timeout_add and the X11 client. The recovery
        # desktop has neither a GTK dependency nor a session bus.
        self.gtk = after is not None
        self.after = after if self.gtk else desktop.root.after
        self.screen = screen if self.gtk else desktop.screen
        self.pending = {}
        self.processes = {}

    def window(self, light, focus=False):
        if self.screen:
            try:
                return self.screen.browser(light, raise_window=focus)
            except Exception as exc:
                # An unavailable Xlib probe is not evidence of a failed launch.
                print(f"ブラウザのウインドウを確認できません。{exc}")
                self.screen = None
        return None

    def open(self, light=False, *, new_window=False):
        d = self.desktop
        if light and self.pending.pop(False, None) is not None:
            d.notice("")
        # Activating also unminimizes an existing window. A visibility
        # check alone would mistake a minimized Firefox for a stalled one.
        existing = self.window(light, focus=True)
        if existing:
            if self.pending.pop(light, None) is not None:
                d.notice("")
            if not new_window:
                return
        elif light in self.pending or (light in self.processes and self.processes[light].poll() is None):
            if not light:
                self.open(True)
            else:
                d.notice("軽量ブラウザは起動中です。")
            return
        w, h = (d.width, d.height) if self.gtk else (d.w, d.h)
        scale = max(1, int(os.environ.get("AURORA_DPI", "110")) / 110)
        width = max(280, min(round(1100 * scale), w - 36))
        height = max(160, min(round(760 * scale), h - round(184 * scale)))
        env = os.environ.copy()
        if light:
            # Links' built-in bitmap fonts lack Japanese glyphs. Use the
            # Japanese face (index 0) of Debian's Noto CJK collections.
            args = ["links2", "-g", "-driver", "x", "-mode", f"{width}x{height}",
                    "-font", CJK, "-font-bold", CJK_BOLD,
                    "-font-monospaced", CJK, "-font-monospaced-bold", CJK_BOLD,
                    "-html-user-font-size", str(round(18 * scale)), START]
            d.notice("軽量ブラウザを開きます")
        else:
            # Keep the user's regular profile and sandbox. Prefer software
            # rendering on X11; accelerated EGL surfaces can show up blank.
            for key in ("MOZ_FAKE_NO_SANDBOX", "MOZ_DISABLE_CONTENT_SANDBOX"):
                env.pop(key, None)
            env.update(MOZ_ENABLE_WAYLAND="0", MOZ_X11_EGL="0", LIBGL_ALWAYS_SOFTWARE="1",
                       GDK_BACKEND="x11", GIO_USE_VFS="local")
            args = ["firefox-esr", "--width", str(width), "--height", str(height), "--new-window", START]
            if not env.get("DBUS_SESSION_BUS_ADDRESS"):
                args = ["dbus-run-session", "--", *args]
            if not existing:
                d.notice("Firefox を起動中…  もう一度押すと軽量版", 11000)
        try:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, env=env)
        except OSError as exc:
            print(f"ブラウザを起動できませんでした。{exc}")
            self.failed(light)
            return
        # A request for another Firefox window usually exits immediately
        # after forwarding the command to the primary process.
        if not existing:
            self.processes[light] = proc
            self.pending[light] = monotonic()
        self.after(400, self.watch, light, proc)

    def watch(self, light, proc):
        # Only the matching process may trigger fallback. Continue to reap
        # even a late Firefox after the user chose Links, without killing it.
        if self.processes.get(light) is proc:
            self.check(light)
            if light in self.pending:
                self.after(500, self.watch, light, proc)
                return False
        if proc.poll() is None:
            self.after(4000, self.watch, light, proc)
        elif self.processes.get(light) is proc:
            del self.processes[light]
        return False  # GLib timers are one-shot, like Tk's after().

    def check(self, light):
        if light not in self.pending:
            return
        shown = self.window(light)
        elapsed = monotonic() - self.pending[light]
        status = self.processes[light].poll()
        if shown or (shown is None and status in (None, 0) and elapsed >= 1.5):
            self.pending.pop(light)
            self.desktop.notice("")
        elif (status is not None and elapsed >= 1.5) or elapsed >= 12:
            self.pending.pop(light)
            print(f"{'Links' if light else 'Firefox'} のウインドウを確認できません。終了コード {status}")
            self.failed(light)

    def failed(self, light):
        if light:
            self.desktop.notice("軽量版を確認できません。Termux のログをご覧ください。", 7000)
        else:
            self.open(True)
