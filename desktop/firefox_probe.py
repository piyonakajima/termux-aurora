"""Draw a fixed data: page in disposable Firefox profiles, without an X server."""
import errno
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
from urllib.parse import quote


PAGE = "data:text/html;charset=utf-8," + quote(
    '<!doctype html><meta charset="utf-8"><body style="background:#00ff00;'
    'color:black;font:36px sans-serif">Aurora 日本語</body>')
NO_SHARED_LIST = 'user_pref("gfx.e10s.font-list.shared", false);\n'
FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")


# The checkout can send just this file to an older installation over stdin.
# Match the rendering-related subset of browser.compatibility_profile. The
# tests compare each pref to the seed actually used by the YouTube launcher.
YOUTUBE_PREFS = NO_SHARED_LIST + "".join(
    f'user_pref("{option}", false);\n' for option in (
        "javascript.options.baselinejit", "javascript.options.ion",
        "javascript.options.native_regexp", "javascript.options.jithints",
        "javascript.options.self_hosted.use_shared_memory",
        "widget.dmabuf.enabled", "media.hardware-video-decoding.enabled",
        "media.ffvpx-hw.enabled", "media.av1.enabled",
    )) + ('user_pref("gfx.webrender.software", true);\n'
          'user_pref("gfx.x11-egl.force-disabled", true);\n'
          'user_pref("javascript.options.wasm_disable_huge_memory", true);\n'
          'user_pref("dom.ipc.processCount", 2);\n'
          'user_pref("dom.ipc.processCount.webIsolated", 1);\n')


def os_failure(stage, exc, result="ERROR"):
    """Report only internal stage names and numbers, never paths or exception text."""
    number = exc.errno if type(exc.errno) is int else "unknown"
    print(f"Firefox 診断  errno={number} stage={stage}", flush=True)
    # Cleanup failures must not hide the original failure or permit startup.
    return "ERROR" if result == "OK" else result


def check_system_fonts(suggest_build=True):
    """Distinguish a guest font installation issue from a Firefox-only failure."""
    try:
        if not all(Path(path).is_file() for path in FONTS):
            print("Debian の標準フォントが不足しています。ログアウト後に bash install.sh を再実行してください。")
            return
        result = subprocess.run(
            ["/usr/bin/fc-query", "--index", "0", "--format", "%{family[0]}\\n", *FONTS],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        if isinstance(exc, OSError):
            os_failure("fonts", exc)
        print("Debian 側でフォントの読み込みを確認できませんでした。")
        return
    if len([name for name in result.stdout.splitlines() if name.strip()]) == len(FONTS):
        print("Debian は欧文と日本語のフォントを読めました。Firefox 内で読み込みに失敗しています。")
        if suggest_build:
            print("標準の PRoot が 5.1.107.80 なら、起動メニューの 11 で専用版を試せます。")
    else:
        print("Debian 側でフォントの読み込みを確認できませんでした。")


def painted(path):
    # Look for both the page background and dark ink. A blank image or
    # Firefox error page must not count, even when the exit status was zero.
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    try:
        image = GdkPixbuf.Pixbuf.new_from_file(str(path))
    except GLib.Error:
        return False
    pixels = image.get_pixels()
    stride, channels = image.get_rowstride(), image.get_n_channels()
    green = ink = 0
    for y in range(image.get_height()):
        for x in range(image.get_width()):
            start = y * stride + x * channels
            r, g, b = pixels[start:start + 3]
            green += g > 220 and r < 32 and b < 32
            ink += max(r, g, b) < 64
    return green > 1000 and ink > 60


# Reserved for an unsuccessful render involving SIGSYS. Never decide
# whether to retry by parsing arbitrary browser log text in the shell.
SIGSYS_EXIT = 76


def child_signals(log):
    return sorted({int(code) for code in re.findall(rb"exited on signal (\d{1,2})\b", log)})


def failure_details(log, status, image):
    """Return only fixed labels and numeric status. Firefox logs may include URLs."""
    if status is None:
        parts = ["TIMEOUT"]
    elif status < 0:
        parts = [f"SIGNAL {-status}"]
    else:
        parts = [f"code={status}"]
    parts.append("PNG=" + image)
    markers = (
        (b"--shm-helper", "SYSVIPC"),
        (b"Shared memory PlatformHandle", "SHM"),
        (b"IPDL protocol error", "IPC"),
        (b"seccomp sandbox violation", "SECCOMP"),
        (b"Unexpected SIGSYS received", "UNEXPECTED_SIGSYS"),
        (b"Sanity checks are failing after receiving SIGSYS", "SIGSYS_CHECK"),
        (b"thread-synchronized seccomp failed", "SECCOMP_SYNC"),
        (b"Failed to configure SIGSYS handler", "SIGSYS_SETUP"),
        (b"Failure taking screenshot:", "SCREENSHOT"),
        (b"Permission denied", "PERMISSION"),
        (b"No space left on device", "STORAGE"),
        (b"error while loading shared libraries", "LIBRARY"),
        (b"CANNOT LINK EXECUTABLE", "LINKER"),
        (b"Exiting due to channel error", "CHANNEL"),
        (b"MOZ_CRASH", "CRASH"),
        (b"Failed to launch tab subprocess", "CHILD"),
    )
    parts.extend(label for marker, label in markers if marker in log)
    parts.extend(f"child-signal={sig}" for sig in child_signals(log))
    # Never include arguments, file paths or the raw sandbox message.
    call = re.search(rb"seccomp sandbox violation:[^\n]{0,100}?syscall (\d{1,4})\b", log)
    if call:
        parts.append(f"syscall={int(call[1])}")
    return " ".join(parts)


def render_result(log, status, image):
    if status is None:
        print("Firefox 診断 ", failure_details(log, None, "あり" if image.is_file() else "なし"), flush=True)
        return "FONT" if b"no fonts - init:" in log else "TIMEOUT"
    if b"no fonts - init:" in log:
        return "FONT"
    present = image.is_file()
    valid = present and painted(image)
    if status or not valid:
        state = ("描画済み" if valid else "文字未確認") if present else "なし"
        print("Firefox 診断 ", failure_details(log, status, state), flush=True)
        if status == -signal.SIGSYS or (status == 0 and signal.SIGSYS in child_signals(log)):
            return "SIGSYS"
        if status:
            return "EXIT"
        return "BLANK" if present else "NO_IMAGE"
    return "OK"


def attempt(home, shared, *, youtube=False, timeout=38):
    stage = "profile"
    result = "ERROR"
    try:
        profile = home / "profile"
        profile.mkdir(mode=0o700)
        prefs = ('user_pref("browser.shell.checkDefaultBrowser", false);\n'
                 'user_pref("browser.aboutwelcome.enabled", false);\n'
                 'user_pref("dom.ipc.processPrelaunch.enabled", false);\n')
        if youtube:
            prefs += YOUTUBE_PREFS
        elif not shared:
            prefs += NO_SHARED_LIST
        stage = "prefs"
        (profile / "user.js").write_text(prefs)
        image = home / "page.png"
        env = dict(HOME=str(home), PATH="/usr/bin:/bin", LANG="C.UTF-8",
                   MOZ_CRASHREPORTER_DISABLE="1", MOZ_SHM_NO_SEALS="1",
                   LIBGL_ALWAYS_SOFTWARE="1", GIO_USE_VFS="local")
        if youtube:
            env["GDK_GL"] = "disable"
        stage = "runtime"
        runtime = home / "runtime"
        runtime.mkdir(mode=0o700)
        env["XDG_RUNTIME_DIR"] = str(runtime)
        cmd = ["/usr/bin/firefox-esr", "--headless", "--no-remote", "--profile", str(profile),
               "--window-size", "360,100", "--screenshot", str(image), PAGE]
        options = dict(env=env, stdin=subprocess.DEVNULL, start_new_session=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        stage = "launch"
        try:
            process = subprocess.Popen(cmd, cwd=home, **options)
        except OSError as exc:
            # Popen identifies a failed pre-exec chdir by naming cwd. Never
            # retry an exec failure, start in a project, or reuse a profile.
            if exc.filename not in (home, str(home)):
                raise
            stage = "launch-cwd"
            if exc.errno != errno.ENOSYS or not home.is_absolute() or Path.cwd() != Path.home():
                raise
            print(f"Firefox 診断  errno={errno.ENOSYS} stage=launch-cwd  "
                  "一時設定を保ち、作業フォルダを変更せずに再試行します。", flush=True)
            stage = "launch-retry"
            process = subprocess.Popen(cmd, **options)
        with process as proc:
            stage = "wait"
            try:
                log, _ = proc.communicate(timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                # Kill only the diagnostic process group, never an open desktop.
                stage = "kill"
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if isinstance(exc, KeyboardInterrupt):
                    raise
                log = exc.output or b""
                status = None
            else:
                status = proc.returncode
            stage = "image"
            result = render_result(log, status, image)
            stage = "close"
    except OSError as exc:
        return os_failure(stage, exc, result)
    return result


def main(mode=None):
    print("一時プロファイルで固定のテスト文字を描きます。端末の画面や履歴は使いません。", flush=True)
    # A failure in a profile we won't use must not block the chosen session.
    standard = ("標準", True, False)
    youtube = ("YouTube 互換", False, True)
    targets = {
        None: (standard, ("フォント一覧の共有なし", False, False)),
        "--desktop": (standard,),
        "--youtube": (youtube,),
        "--check": (standard, youtube),
    }
    results = []
    for label, shared, recovery in targets[mode]:
        stage = "temp"
        result = "ERROR"
        try:
            with tempfile.TemporaryDirectory(prefix="aurora-ff-") as tmp:
                stage = "profile"
                result = attempt(Path(tmp), shared, youtube=recovery,
                                 timeout=70 if len(targets[mode]) == 1 else 38)
                stage = "cleanup"
        except OSError as exc:
            result = os_failure(stage, exc, result)
        except (ImportError, ValueError):
            result = "ERROR"
        print(f"Firefox 描画（{label}）  {result}", flush=True)
        results.append(result)
    if all(value == "FONT" for value in results):
        check_system_fonts(suggest_build=mode is None)
    elif "FONT" in results:
        print("名前解決が不要なページでも Firefox がフォントを使えない設定がありました。")
    if mode is None and results[0] != "OK" and results[1] == "OK":
        print("更新版の aurora youtube --compat でフォント一覧の共有を止めて試せます。")
    if "SIGSYS" in results:
        print("Firefox のプロセスが SIGSYS で終了しました。描画を確認できません。")
        return SIGSYS_EXIT
    if any(value not in ("OK", "FONT") for value in results):
        print("描画を確認できない設定があります。DNS の失敗を示す結果ではありません。")
    print("X11 での表示や動画再生は未確認です。")
    return 0 if all(value == "OK" for value in results) else 1


if __name__ == "__main__":
    selected = sys.argv[1] if len(sys.argv) > 1 else None
    if len(sys.argv) > 2 or selected not in (None, "--desktop", "--youtube", "--check"):
        sys.exit("使い方  aurora net --firefox [--no-sysvipc [--desktop|--youtube|--check]]")
    sys.exit(main(selected))
