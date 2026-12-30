"""Nonblocking browser launch and window reuse for the GTK and Tk desktops."""
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
from time import monotonic

from layout import profile
from model import BASE, CONFIG, dock_metrics

START = (BASE / "start.html").as_uri()
LINKS_START = (BASE / "links.html").as_uri()
YOUTUBE_HOME = "https://www.youtube.com/"
CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
# Links measures form controls in space widths. A proportional CJK face
# compresses a 16-character input to six letters and clips submit labels.
CJK_MONO = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"


def _original_prefs(dpi):
    return ('user_pref("gfx.webrender.software", true);\n'
            'user_pref("media.hardware-video-decoding.enabled", false);\n'
            'user_pref("media.ffvpx-hw.enabled", false);\n'
            'user_pref("dom.ipc.processCount", 2);\n'
            'user_pref("dom.ipc.processCount.webIsolated", 1);\n'
            'user_pref("javascript.options.wasm_disable_huge_memory", true);\n'
            f'user_pref("layout.css.devPixelsPerPx", "{max(1.25, dpi / 96):.2f}");\n').encode()


def _recovery_js(speed):
    # Restore ESR's normal JIT compilers without re-enabling the shared
    # memory path. Set both values explicitly: Firefox persists user.js
    # overrides in prefs.js, so merely removing the old lines won't undo them.
    enabled = "true" if speed else "false"
    return (f'user_pref("javascript.options.baselinejit", {enabled});\n'
            f'user_pref("javascript.options.ion", {enabled});\n'
            f'user_pref("javascript.options.native_regexp", {enabled});\n'
            'user_pref("javascript.options.jithints", false);\n'
            'user_pref("javascript.options.self_hosted.use_shared_memory", false);\n').encode()


def _install_prefs(prefs, seed, suffix, previous):
    try:
        with prefs.open("xb") as out:
            out.write(seed + suffix)
        return
    except FileExistsError:
        pass

    # Only replace byte-for-byte Aurora defaults. Keep the original scale,
    # history, cookies and every other profile file when switching modes.
    info = prefs.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not info.st_mode & 0o222 or not os.access(prefs, os.W_OK)
            or info.st_size - len(seed) not in {len(s) for s in previous}):
        return
    with os.fdopen(os.open(prefs, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        if not os.path.samestat(info, os.fstat(src.fileno())):
            return
        old = src.read(info.st_size + 1)
    base, rest = old[:len(seed)], old[len(seed):]
    if (rest == suffix or rest not in previous
            or not any(base == _original_prefs(n) for n in range(90, 193))):
        return
    fd, tmp = tempfile.mkstemp(prefix=".user.js.", dir=prefs.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(base + suffix)
            os.fchmod(out.fileno(), info.st_mode & 0o777)
        current = prefs.lstat()
        if (os.path.samestat(info, current) and current.st_nlink == 1
                and current.st_ctime_ns == info.st_ctime_ns):
            os.replace(tmp, prefs)
    finally:
        Path(tmp).unlink(missing_ok=True)


def compatibility_profile(dpi, *, youtube=False, recovery=False, directory=None, speed=False):
    """Use an independent profile. The diagnostic probe uses the conservative preset."""
    name = "firefox-youtube" if youtube else "firefox-compat"
    if recovery:
        # Both windows use the tested settings but must not lock the same profile.
        name = "firefox-youtube-compat" if youtube else "firefox-desktop-compat"
    profile = directory if directory is not None else CONFIG / name
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    if profile.is_symlink():
        return profile
    prefs = profile / "user.js"
    # Keep site isolation and the content sandbox. Avoid preallocating idle
    # web processes and relying on GPU buffer sharing in the container.
    extra = (b'user_pref("gfx.x11-egl.force-disabled", true);\n'
             b'user_pref("widget.dmabuf.enabled", false);\n'
             b'user_pref("dom.ipc.processPrelaunch.enabled", false);\n')
    if youtube or recovery:
        # Prefer VP9 or H.264 over AV1 on a CPU-only PRoot display.
        extra += (b'user_pref("media.av1.enabled", false);\n'
                  b'user_pref("browser.shell.checkDefaultBrowser", false);\n'
                  b'user_pref("browser.aboutwelcome.enabled", false);\n'
                  b'user_pref("browser.tabs.warnOnClose", true);\n')
    if directory is not None:
        # Each login uses a fresh profile. Keep first-run tabs from loading
        # alongside the authentication page on every attempt.
        extra += (b'user_pref("browser.startup.homepage_override.mstone", "ignore");\n'
                  b'user_pref("startup.homepage_welcome_url", "");\n'
                  b'user_pref("startup.homepage_welcome_url.additional", "");\n')
    previous = [b""]
    if recovery:
        # The first recovery seed predates the font-list workaround.
        font_pref = b'user_pref("gfx.e10s.font-list.shared", false);\n'
        classic = extra + _recovery_js(False)
        fast = extra + _recovery_js(True) + font_pref
        previous.extend((classic, classic + font_pref, fast))
        extra = fast if speed else classic + font_pref
    _install_prefs(prefs, _original_prefs(dpi), extra, previous)
    return profile


def _speed_enabled():
    return os.environ.get("AURORA_FIREFOX_SPEED", "1") == "1"


def firefox_environment(env):
    # Even "0" forces EGL on. Retain Firefox's own sandbox and site isolation.
    for key in ("MOZ_FAKE_NO_SANDBOX", "MOZ_DISABLE_CONTENT_SANDBOX", "MOZ_X11_EGL",
                "AURORA_ANDROID", "AURORA_CAST", "AURORA_READY_DIR"):
        env.pop(key, None)
    env.update(MOZ_ENABLE_WAYLAND="0", LIBGL_ALWAYS_SOFTWARE="1",
               GDK_BACKEND="x11", GIO_USE_VFS="local", MOZ_SHM_NO_SEALS="1")
    # Avoid GTK GL context setup on this software-only display. Leave the
    # user's normal Firefox profile and explicit GTK choices alone.
    env.pop("AURORA_FIREFOX_SPEED", None)
    if _speed_enabled():
        env.setdefault("GDK_GL", "disable")
    return env


def login_firefox(url, directory, dpi, width, height):
    """Isolate sign-in from open desktop tabs, their history and profile locks."""
    env = firefox_environment(os.environ.copy())
    env["GDK_GL"] = "disable"
    compatibility_profile(dpi, recovery=True, directory=directory, speed=_speed_enabled())
    args = ["firefox-esr", "--no-remote", "--profile", str(directory),
            "--class", "aurora-login", "--width", str(max(300, width-40)),
            "--height", str(max(250, height-220)), "--private-window", url]
    if not env.get("DBUS_SESSION_BUS_ADDRESS"):
        args = ["dbus-run-session", "--", *args]
    return subprocess.Popen(args, env=env, process_group=0, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def report_firefox_errors(stream):
    """Show only known failure categories. Never echo browser logs or URLs."""
    seen = set()
    with stream:
        for line in iter(lambda: stream.readline(8192), b""):
            markers = []
            if b"no fonts - init:" in line:
                markers.append("FONT  使えるフォントがありません。別の Termux タブで aurora net --firefox を試してください。")
            if b'expected absolute path: "--shm-helper"' in line:
                markers.append("SYSVIPC  PRoot の共有メモリ補助機能を起動できません。")
            if b"Shared memory PlatformHandle is not safe to map" in line:
                markers.append("SHM  共有メモリの割り当て失敗")
            elif b"IPDL protocol error" in line:
                markers.append("IPC  プロセス間通信のエラー")
            if b"Sandbox: seccomp sandbox violation" in line:
                markers.append("SECCOMP  システム呼び出しの拒否")
            sig = re.search(rb"exited on signal (\d{1,2})\b", line)
            if sig:
                markers.append("SIGNAL " + sig[1].decode("ascii"))
            for marker in markers:
                if marker not in seen:
                    print("Firefox 診断  " + marker, flush=True)
                    seen.add(marker)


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
        self.latest = None
        self.probe_failed = False
        self.notice_timer = None

    def window(self, kind, focus=False):
        if self.screen:
            try:
                result = self.screen.browser(kind, raise_window=focus)
                self.probe_failed = False
                return result
            except Exception:
                # A window may vanish during a Fold resize. Retry on the next
                # tick without logging X11 properties or disabling future reuse.
                if not self.probe_failed:
                    print("ブラウザのウインドウを確認できません。")
                self.probe_failed = True
        return None

    def dimensions(self, dpi):
        d = self.desktop
        w, h = (d.width, d.height) if self.gtk else (d.w, d.h)
        # A tap can arrive before either shell's resize debounce has settled.
        if self.screen:
            try:
                width, height = self.screen.size()
                if min(width, height) >= 120:
                    w, h = width, height
            except Exception:
                pass  # use the last known good dimensions
        view = profile(w, h, dpi)
        left = getattr(getattr(d, "stage", None), "left", 0) if self.gtk and not view.cover else 0
        dock = dock_metrics(w, h, view.dpi, getattr(d, "compact", False))[-1]
        room = h - view.bar - dock - 18
        width = max(1, min(round(1100 * view.scale), w - left - 36))
        # Keep the previous 184 px breathing room on ordinary displays. On
        # taller panels allow extra space for the scaled bar and decorations.
        height = max(1, min(round(760 * view.scale), max(160, h - 184), room - min(40, room // 6)))
        return width, height, view.scale

    def clear_notice(self):
        # Do not dismiss a newer message (e.g. Fit to Screen) on completion.
        if self.notice_timer == getattr(self.desktop, "notice_timer", None):
            self.desktop.notice("")
        self.notice_timer = None

    def open(self, kind=FIREFOX, *, new_window=False):
        d = self.desktop
        if kind != self.latest and self.pending.pop(self.latest, None) is not None:
            # Keep reaping the previous process, but don't let its timeout
            # steal focus or launch Links over a subsequent YouTube request.
            self.clear_notice()
        self.latest = kind
        # Activating also unminimizes an existing window. A visibility
        # check alone would mistake a minimized Firefox for a stalled one.
        existing = self.window(kind, focus=True)
        if existing:
            if self.pending.pop(kind, None) is not None:
                self.clear_notice()
            if not new_window or kind != self.FIREFOX:
                return
        elif kind in self.processes:
            status = self.processes[kind].poll()
            if isinstance(status, int) and (status != 0 or kind not in self.pending):
                # The user can retry a crash before the old watch timer fires.
                self.pending.pop(kind, None)
                del self.processes[kind]
        if not existing and kind in self.processes:
            if kind == self.FIREFOX:
                return self.open(self.LINKS)
            elif kind not in self.pending:
                # A live process can outlast the window check. A second
                # --new-instance would only encounter a locked profile.
                d.notice("ブラウザは実行中ですが、ウインドウを確認できません。", 6000)
            elif kind == self.YOUTUBE:
                d.notice("YouTube を起動中です。")
            elif kind == self.COMPAT:
                d.notice("Firefox（互換）は起動中です。")
            else:
                d.notice("軽量ブラウザは起動中です。")
            self.notice_timer = getattr(d, "notice_timer", None)
            return
        dpi = int(os.environ.get("AURORA_DPI", "110"))
        width, height, scale = self.dimensions(dpi)
        env = os.environ.copy()
        # Browser subprocesses do not need the shell's Android opener path.
        env.pop("AURORA_ANDROID", None)
        env.pop("AURORA_CAST", None)
        video = kind == self.YOUTUBE
        desktop_compat = env.pop("AURORA_FIREFOX_COMPAT", "") == "1"
        youtube_compat = env.pop("AURORA_YOUTUBE_COMPAT", "") == "1"
        recovery = ((desktop_compat and kind in (self.FIREFOX, self.YOUTUBE))
                    or (youtube_compat and video))
        if kind == self.LINKS:
            # Links' built-in bitmap fonts lack Japanese glyphs. Use the
            # Japanese face (index 0) of Debian's Noto CJK collections.
            args = ["links2", "-g", "-driver", "x", "-mode", f"{width}x{height}",
                    "-font", CJK, "-font-bold", CJK_BOLD,
                    "-font-monospaced", CJK_MONO, "-font-monospaced-bold", CJK_MONO,
                    "-html-user-font-size", str(round(18 * scale)), LINKS_START]
            d.notice("軽量ブラウザを開きます")
        else:
            firefox_environment(env)
            args = ["firefox-esr", "--width", str(width), "--height", str(height),
                    "--new-window", YOUTUBE_HOME if video else START]
            if kind == self.COMPAT or video or recovery:
                env["GDK_GL"] = "disable"
                try:
                    profile = compatibility_profile(dpi, youtube=video, recovery=recovery,
                                                    speed=_speed_enabled())
                except OSError as exc:
                    print(f"Firefox の互換プロファイルを作成できません。{exc}")
                    self.failed(kind)
                    return
                args[1:1] = ["--profile", str(profile), "--class", kind]
                # Let an existing compass window handle a New Window request.
                if not existing:
                    args.insert(1, "--new-instance")
            if not env.get("DBUS_SESSION_BUS_ADDRESS"):
                args = ["dbus-run-session", "--", *args]
            if recovery and video:
                print("Firefox 診断  YouTube 互換モード。専用の履歴と設定を使います。", flush=True)
                d.notice("YouTube を互換モードで開きます", 11000)
            elif recovery and not existing:
                print("Firefox 診断  デスクトップ互換モード。専用の履歴と設定を使います。", flush=True)
                d.notice("Firefox を互換モードで起動中…  もう一度押すと軽量版", 11000)
            elif video:
                d.notice("Aurora 内で YouTube を開きます", 11000)
            elif kind == self.COMPAT:
                d.notice("Firefox（互換）を別のプロファイルで開きます", 11000)
            elif not existing:
                d.notice("Firefox を起動中…  もう一度押すと軽量版", 11000)
        try:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, env=env,
                                    stdout=subprocess.PIPE if recovery else None,
                                    stderr=subprocess.STDOUT if recovery else None)
        except OSError as exc:
            print(f"ブラウザを起動できませんでした。{exc}")
            self.failed(kind)
            return
        if recovery:
            threading.Thread(target=report_firefox_errors, args=(proc.stdout,), daemon=True).start()
        # A request for another Firefox window usually exits immediately
        # after forwarding the command to the primary process.
        if not existing:
            self.processes[kind] = proc
            self.pending[kind] = monotonic()
            self.notice_timer = getattr(d, "notice_timer", None)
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
                self.clear_notice()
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
