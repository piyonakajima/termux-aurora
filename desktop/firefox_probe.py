"""Draw a fixed data: page in disposable Firefox profiles, without an X server."""
import os
from pathlib import Path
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


def check_system_fonts():
    """Distinguish a guest font installation issue from a Firefox-only failure."""
    if not all(Path(path).is_file() for path in FONTS):
        print("Debian の標準フォントが不足しています。ログアウト後に bash install.sh を再実行してください。")
        return
    try:
        result = subprocess.run(
            ["/usr/bin/fc-query", "--index", "0", "--format", "%{family[0]}\\n", *FONTS],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        print("Debian 側でフォントの読み込みを確認できませんでした。")
        return
    if len([name for name in result.stdout.splitlines() if name.strip()]) == len(FONTS):
        print("Debian は欧文と日本語のフォントを読めました。Firefox 内で読み込みに失敗しています。")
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


def attempt(home, shared):
    profile = home / "profile"
    profile.mkdir(mode=0o700)
    prefs = ('user_pref("browser.shell.checkDefaultBrowser", false);\n'
             'user_pref("browser.aboutwelcome.enabled", false);\n'
             'user_pref("dom.ipc.processPrelaunch.enabled", false);\n')
    (profile / "user.js").write_text(prefs if shared else prefs + NO_SHARED_LIST)
    image = home / "page.png"
    env = dict(HOME=str(home), PATH="/usr/bin:/bin", LANG="C.UTF-8",
               MOZ_CRASHREPORTER_DISABLE="1", MOZ_SHM_NO_SEALS="1",
               LIBGL_ALWAYS_SOFTWARE="1", GIO_USE_VFS="local")
    cmd = ["/usr/bin/firefox-esr", "--headless", "--no-remote", "--profile", str(profile),
           "--window-size", "360,100", "--screenshot", str(image), PAGE]
    with subprocess.Popen(cmd, cwd=home, env=env, stdin=subprocess.DEVNULL,
                          start_new_session=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as proc:
        try:
            log, _ = proc.communicate(timeout=38)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            # Kill only the diagnostic process group, never an open desktop.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if isinstance(exc, KeyboardInterrupt):
                raise
            log = exc.output or b""
            return "FONT" if b"no fonts - init:" in log else "TIMEOUT"
        if b"no fonts - init:" in log:
            return "FONT"
        if proc.returncode or not image.is_file():
            return "EXIT"
        return "OK" if painted(image) else "BLANK"


def main():
    print("一時プロファイルで固定のテスト文字を描きます。端末の画面や履歴は使いません。", flush=True)
    results = []
    for shared in (True, False):
        label = "標準" if shared else "フォント一覧の共有なし"
        try:
            with tempfile.TemporaryDirectory(prefix="aurora-ff-") as tmp:
                result = attempt(Path(tmp), shared)
        except (OSError, ImportError, ValueError):
            result = "ERROR"
        print(f"Firefox 描画（{label}）  {result}", flush=True)
        results.append(result)
    if results == ["FONT", "FONT"]:
        check_system_fonts()
    elif "FONT" in results:
        print("名前解決が不要なページでも Firefox がフォントを使えない設定がありました。")
    if results[0] != "OK" and results[1] == "OK":
        print("更新版の aurora youtube --compat でフォント一覧の共有を止めて試せます。")
    if any(value not in ("OK", "FONT") for value in results):
        print("描画を確認できない設定があります。DNS の失敗を示す結果ではありません。")
    print("X11 での表示や動画再生は未確認です。")
    return 0 if results == ["OK", "OK"] else 1


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("使い方  aurora net --firefox")
    sys.exit(main())
