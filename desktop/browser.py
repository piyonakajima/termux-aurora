"""Nonblocking browser launch and window reuse for the GTK and Tk desktops."""
import os
import stat
import subprocess
from time import monotonic

from model import BASE, CONFIG

START = (BASE / "start.html").as_uri()
YOUTUBE_HOME = "https://www.youtube.com/"
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def _original_prefs(dpi):
    return ('user_pref("gfx.webrender.software", true);\n'
            'user_pref("media.hardware-video-decoding.enabled", false);\n'
            'user_pref("media.ffvpx-hw.enabled", false);\n'
            'user_pref("dom.ipc.processCount", 2);\n'
            'user_pref("dom.ipc.processCount.webIsolated", 1);\n'
            'user_pref("javascript.options.wasm_disable_huge_memory", true);\n'
            f'user_pref("layout.css.devPixelsPerPx", "{max(1.25, dpi / 96):.2f}");\n').encode()


def compatibility_profile(dpi, *, youtube=False):
    """Use an independent profile, leaving the regular Firefox profile untouched."""
    profile = CONFIG / ("firefox-youtube" if youtube else "firefox-compat")
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    prefs = profile / "user.js"
    # Keep site isolation and the content sandbox. Avoid preallocating idle
    # web processes and relying on GPU buffer sharing in the container.
    extra = (b'user_pref("gfx.x11-egl.force-disabled", true);\n'
             b'user_pref("widget.dmabuf.enabled", false);\n'
             b'user_pref("dom.ipc.processPrelaunch.enabled", false);\n')
    if youtube:
        # Prefer VP9 or H.264 over AV1 on a CPU-only PRoot display.
        extra += (b'user_pref("media.av1.enabled", false);\n'
                  b'user_pref("browser.shell.checkDefaultBrowser", false);\n'
                  b'user_pref("browser.aboutwelcome.enabled", false);\n'
                  b'user_pref("browser.tabs.warnOnClose", true);\n')
    try:
        with prefs.open("xb") as out:
            out.write(_original_prefs(dpi) + extra)
    except FileExistsError:
        # Only upgrade an exact Aurora seed, retaining the original scale
        # even if the user now launches at a different DPI.
        info = prefs.lstat()
        if (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
                info.st_size == len(_original_prefs(dpi)) and os.access(prefs, os.W_OK)):
            with prefs.open("a+b") as out:
                out.seek(0)
                old = out.read(info.st_size + 1)
                if any(old == _original_prefs(n) for n in range(90, 193)):
                    out.write(extra)
    return profile


class Browsers:
    FIREFOX = "firefox"
    LINKS = "links"
    COMPAT = "aurora-compat"
    YOUTUBE = "aurora-youtube"

    def __init__(self, desktop, *, after=None, screen=None):
        self.desktop = desktop
        # GTK supplies GLib.timeout_add and the X11 client. The recovery
        # desktop has neither a GTK dependency nor a session bus.
        self.gtk = after is not None
        self.after = after if self.gtk else desktop.root.after
        self.screen = screen if self.gtk else desktop.screen
        self.pending = {}
        self.processes = {}

    def window(self, kind, focus=False):
        if self.screen:
            try:
                return self.screen.browser(kind, raise_window=focus)
            except Exception as exc:
                # An unavailable Xlib probe is not evidence of a failed launch.
                print(f"ブラウザのウインドウを確認できません。{exc}")
                self.screen = None
        return None

    def open(self, kind=FIREFOX, *, new_window=False):
        d = self.desktop
        if kind == self.LINKS and self.pending.pop(self.FIREFOX, None) is not None:
            d.notice("")
        # Activating also unminimizes an existing window. A visibility
        # check alone would mistake a minimized Firefox for a stalled one.
        existing = self.window(kind, focus=True)
        if existing:
            if self.pending.pop(kind, None) is not None:
                d.notice("")
            if not new_window:
                return
        elif kind in self.pending or (kind in self.processes and self.processes[kind].poll() is None):
            if kind == self.FIREFOX:
                self.open(self.LINKS)
            elif kind == self.YOUTUBE:
                d.notice("YouTube を起動中です。")
            elif kind == self.COMPAT:
                d.notice("Firefox（互換）は起動中です。")
            else:
                d.notice("軽量ブラウザは起動中です。")
            return
        w, h = (d.width, d.height) if self.gtk else (d.w, d.h)
        dpi = int(os.environ.get("AURORA_DPI", "110"))
        scale = max(1, dpi / 110)
        width = max(280, min(round(1100 * scale), w - 36))
        height = max(160, min(round(760 * scale), h - round(184 * scale)))
        env = os.environ.copy()
        if kind == self.LINKS:
            # Links' built-in bitmap fonts lack Japanese glyphs. Use the
            # Japanese face (index 0) of Debian's Noto CJK collections.
            args = ["links2", "-g", "-driver", "x", "-mode", f"{width}x{height}",
                    "-font", CJK, "-font-bold", CJK_BOLD,
                    "-font-monospaced", CJK, "-font-monospaced-bold", CJK_BOLD,
                    "-html-user-font-size", str(round(18 * scale)), START]
            d.notice("軽量ブラウザを開きます")
        else:
            # Firefox treats any nonempty MOZ_X11_EGL (including "0") as
            # force-enable, overriding even the compatibility profile.
            for key in ("MOZ_FAKE_NO_SANDBOX", "MOZ_DISABLE_CONTENT_SANDBOX", "MOZ_X11_EGL"):
                env.pop(key, None)
            env.update(MOZ_ENABLE_WAYLAND="0", LIBGL_ALWAYS_SOFTWARE="1",
                       GDK_BACKEND="x11", GIO_USE_VFS="local")
            video = kind == self.YOUTUBE
            args = ["firefox-esr", "--width", str(width), "--height", str(height),
                    "--new-window", YOUTUBE_HOME if video else START]
            if kind == self.COMPAT or video:
                env["GDK_GL"] = "disable"
                try:
                    profile = compatibility_profile(dpi, youtube=video)
                except OSError as exc:
                    print(f"Firefox の互換プロファイルを作成できません。{exc}")
                    self.failed(kind)
                    return
                args[1:1] = ["--new-instance", "--profile", str(profile), "--class", kind]
            if not env.get("DBUS_SESSION_BUS_ADDRESS"):
                args = ["dbus-run-session", "--", *args]
            if video:
                d.notice("Aurora 内で YouTube を開きます", 11000)
            elif kind == self.COMPAT:
                d.notice("Firefox（互換）を別のプロファイルで開きます", 11000)
            elif not existing:
                d.notice("Firefox を起動中…  もう一度押すと軽量版", 11000)
        try:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, env=env)
        except OSError as exc:
            print(f"ブラウザを起動できませんでした。{exc}")
            self.failed(kind)
            return
        # A request for another Firefox window usually exits immediately
        # after forwarding the command to the primary process.
        if not existing:
            self.processes[kind] = proc
            self.pending[kind] = monotonic()
        self.after(400, self.watch, kind, proc)

    def watch(self, kind, proc):
        # Only the matching process may trigger fallback. Continue to reap
        # even a late Firefox after the user chose Links, without killing it.
        if self.processes.get(kind) is proc:
            self.check(kind)
            if kind in self.pending:
                self.after(500, self.watch, kind, proc)
                return False
        if proc.poll() is None:
            self.after(4000, self.watch, kind, proc)
        elif self.processes.get(kind) is proc:
            del self.processes[kind]
        return False  # GLib timers are one-shot, like Tk's after().

    def check(self, kind):
        if kind not in self.pending:
            return
        shown = self.window(kind)
        elapsed = monotonic() - self.pending[kind]
        status = self.processes[kind].poll()
        if shown or (shown is None and status in (None, 0) and elapsed >= 1.5):
            self.pending.pop(kind)
            if kind == self.YOUTUBE and not os.environ.get("PULSE_SERVER"):
                self.desktop.notice("音声出力を確認できません。Termux の起動ログを確認してください。", 8000)
            else:
                self.desktop.notice("")
        elif (status is not None and elapsed >= 1.5) or elapsed >= 12:
            self.pending.pop(kind)
            print(f"{kind} のウインドウを確認できません。終了コード {status}")
            self.failed(kind)

    def failed(self, kind):
        if kind == self.YOUTUBE:
            # Links cannot run the player. Never switch to a different app.
            self.desktop.notice("YouTube の起動を確認できません。Termux のログをご覧ください。", 7000)
        elif kind == self.LINKS:
            self.desktop.notice("軽量版を確認できません。Termux のログをご覧ください。", 7000)
        elif kind == self.COMPAT:
            self.desktop.notice("Firefox（互換）を確認できません。Termux のログをご覧ください。", 7000)
        else:
            self.open(self.LINKS)
