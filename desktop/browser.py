"""Browser launch/focus logic for the Tk desktop. All waits run on the event loop."""
import os
import subprocess
from time import monotonic

from model import BASE

START = (BASE / "start.html").as_uri()
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


class Browsers:
    def __init__(self, desktop):
        self.desktop = desktop
        self.pending = {}
        self.processes = {}

    def open(self, light=False):
        d = self.desktop
        if light:
            self.pending.pop(False, None)
        if d.screen and d.screen.browser(light, raise_window=True):
            return
        if light in self.pending:
            if not light:
                self.open(True)
            return
        if light in self.processes and self.processes[light].poll() is None:
            if not light:
                self.open(True)
            else:
                d.notice("軽量ブラウザは起動中です。")
            return
        width, height = max(300, min(1100, d.w - 36)), max(180, min(760, d.h - 184))
        env = os.environ.copy()
        if light:
            # Links' built-in bitmap fonts lack Japanese glyphs. Use the
            # Japanese face (index 0) of Debian's Noto CJK collections.
            args = ["links2", "-g", "-driver", "x", "-mode", f"{width}x{height}",
                    "-font", CJK, "-font-bold", CJK_BOLD,
                    "-font-monospaced", CJK, "-font-monospaced-bold", CJK_BOLD,
                    "-html-user-font-size", "18", START]
            d.notice("軽量ブラウザを開きます")
        else:
            # Use Firefox's regular sandbox and force software graphics on X11.
            for key in ("MOZ_FAKE_NO_SANDBOX", "MOZ_DISABLE_CONTENT_SANDBOX"):
                env.pop(key, None)
            env.update(MOZ_ENABLE_WAYLAND="0", LIBGL_ALWAYS_SOFTWARE="1", GDK_BACKEND="x11",
                       GIO_USE_VFS="local")
            args = ["dbus-run-session", "--", "firefox-esr", "--width", str(width),
                    "--height", str(height), "--new-window", START]
            d.notice("Firefox を起動中…  もう一度押すと軽量版", 11000)
        try:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, env=env)
        except OSError as exc:
            print(f"ブラウザを起動できませんでした。{exc}")
            self.failed(light)
            return
        self.processes[light] = proc
        self.pending[light] = monotonic()
        d.root.after(400, self.check, light)

    def check(self, light):
        d = self.desktop
        if light not in self.pending:
            return
        proc = self.processes[light]
        if d.screen and d.screen.browser(light):
            self.pending.pop(light)
            d.notice("")
            return
        elapsed = monotonic() - self.pending[light]
        status = proc.poll()
        if (status is not None and elapsed >= 1.5) or elapsed >= 12:
            self.pending.pop(light)
            print(f"{'Links' if light else 'Firefox'} のウインドウを確認できません。終了コード {status}")
            self.failed(light)
            return
        d.root.after(500, self.check, light)

    def failed(self, light):
        if light:
            self.desktop.notice("軽量版を確認できません。Termux のログをご覧ください。", 7000)
        else:
            self.open(True)
