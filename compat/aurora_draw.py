"""Offline Hassaku LCM generation in native Termux. Setup alone downloads files."""
import contextlib
from datetime import datetime
import fcntl
import hashlib
import os
from pathlib import Path
import secrets
import signal
import stat
import subprocess
import sys
import tempfile
import threading
from time import monotonic

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import aurora_sd_model as model
from aurora_bridge import PromptBridge, fail, serve_prompts

LIMIT = 1200
TIMEOUT = 900
DEMO = "a quiet mountain lake at sunrise, pine trees, orange sky, anime landscape, no people"
PNG_HEADER = bytes.fromhex("89504e470d0a1a0a0000000d494844520000020000000200")
PNG_END = bytes.fromhex("0000000049454e44ae426082")
MAX_IMAGE = 2 * 1024 * 1024


def engine():
    return Path(os.environ["PREFIX"]) / "libexec/aurora-sd/bin/sd-cli"


def status():
    if not os.access(engine(), os.X_OK) or not model.ready():
        return dict(status="missing", message="Termux で aurora draw setup を実行してください。")
    return dict(status="ready")


def pictures():
    return Path.home() / "Pictures/Aurora"


def private_dir(folder):
    if folder.parent.is_symlink() or folder.is_symlink():
        raise OSError("symlink")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise OSError("unsafe directory")


def save_new(path, data):
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def run_engine(folder, prompt, seed, cancelled):
    # Text stays out of the sd-cli command line, the image metadata and logs.
    # Only the fixed model and fixed paths in this private work directory are used.
    (folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    args = [engine(), "-m", model.MODEL, "--prompt-file", "prompt.txt", "-o", "image.png",
            "--backend", "cpu", "--threads", "4", "-W", "512", "-H", "512",
            "--steps", "4", "--cfg-scale", "1", "--sampling-method", "lcm",
            "--clip-skip", "2", "--seed", str(seed), "--vae-tiling",
            "--disable-image-metadata", "--log-level", "error"]
    keep = ("HOME", "PATH", "PREFIX", "TMPDIR", "LD_LIBRARY_PATH", "LD_PRELOAD",
            "ANDROID_ROOT", "ANDROID_DATA", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="4")
    with subprocess.Popen(args, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            end = monotonic() + TIMEOUT
            while proc.poll() is None:
                if cancelled.wait(.15):
                    return dict(status="cancelled")
                if monotonic() > end:
                    return fail("15分以内に完了しなかったため、生成を中止しました。")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if proc.returncode:
            if proc.returncode == -signal.SIGKILL:
                return fail("生成が停止しました。ほかのアプリを閉じて空きメモリを増やしてください。")
            return fail(f"生成に失敗しました（終了コード {proc.returncode}）。aurora draw status で確認してください。")
    path = folder / "image.png"
    if not path.exists() or not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size > MAX_IMAGE:
        return fail("生成結果のファイルを確認できません。")
    image = path.read_bytes()
    if not image.startswith(PNG_HEADER) or not image.endswith(PNG_END):
        return fail("512 × 512 の PNG を読み取れません。")
    return image


class DrawSession:
    def __init__(self, directory=None):
        self.preview = directory / "draw-preview.png" if directory else None

    def clear(self):
        if self.preview:
            self.preview.unlink(missing_ok=True)

    release = clear

    def reply(self, text, emit, cancel, seed=None):
        try:
            return self._render(text.strip(), emit, cancel, seed)
        except OSError:
            return fail("画像を生成または保存できません。Termux の空き容量と ~/Pictures/Aurora を確認してください。")

    def _render(self, prompt, emit, cancel, seed):
        info = status()
        if info["status"] != "ready":
            return info
        if not prompt or len(prompt.encode()) > LIMIT or "\0" in prompt:
            return fail("内容を UTF-8 で1,200バイト以内に収めてください。")
        if "<" in prompt or ">" in prompt:
            return fail("外部モデルの指定には対応していません。山かっこを外してください。")
        root = Path.home() / ".local/state/aurora"
        private_dir(root)
        private_dir(pictures())
        with (root / "draw.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return fail("別の画面で画像を生成中です。完了後にもう一度お試しください。")
            if cancel.is_set():
                return dict(status="cancelled")
            started = monotonic()
            if seed is None:
                seed = secrets.randbelow(2**31 - 1) + 1
            emit(dict(status="loading", message="この端末で生成しています…"))
            with tempfile.TemporaryDirectory(prefix="draw-", dir=root) as tmp:
                image = run_engine(Path(tmp), prompt, seed, cancel)
            if cancel.is_set():
                return dict(status="cancelled")
            if isinstance(image, dict):
                return image
            name = f"Aurora-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(4)}.png"
            save_new(pictures() / name, image)
            if self.preview:
                try:
                    self.clear()
                    save_new(self.preview, image)
                except OSError:
                    return fail(f"プレビューを開けません。Termux の ~/Pictures/Aurora/{name} に保存しました。")
            return dict(status="done", filename=name, seed=seed, elapsed=monotonic()-started,
                        sha256=hashlib.sha256(image).hexdigest())


def terminal(command, prompt):
    if command == "setup":
        if not os.access(engine(), os.X_OK):
            print("生成エンジンがありません。aurora draw setup を実行してください。", file=sys.stderr)
            return 1
        print("[2/3] Hassaku LCM Q8 の取得と検証（初回約1.76 GB）", flush=True)
        def progress(percent, message):
            print(f"\r{percent:3d}%  {message}   ", end="", flush=True)
        model.install(progress)
        print("\n[3/3] 風景画を1枚作って動作を確認します。", flush=True)
    info = status()
    if info["status"] != "ready":
        print(info["message"], file=sys.stderr)
        return 1
    if command == "status":
        if not model.verify():
            print("モデルの検証に失敗しました。ファイルを別名に移動し、aurora draw setup を再実行してください。", file=sys.stderr)
            return 1
        print(f"Hassaku LCM Q8  SHA-256 検証済み\n{model.MODEL}\n{engine()}\n保存先  {pictures()}")
        return 0
    result = DrawSession().reply(prompt, lambda e: print(e["message"], flush=True),
                                 threading.Event(), 42 if command == "setup" else None)
    if result["status"] != "done":
        print(result.get("message", "中止しました。"), file=sys.stderr)
        return 1
    print(f'512 × 512  CPU  4ステップ  {result["elapsed"]:.1f} 秒  seed {result["seed"]}')
    print(pictures() / result["filename"])
    return 0


def main(args):
    if len(args) == 2 and args[0] == "_serve":
        directory = Path(args[1])
        bridge = PromptBridge(directory / "draw-out", DrawSession(directory), status, LIMIT)
        return serve_prompts(directory / "draw-in", bridge)
    if args in (["setup"], ["status"]):
        return terminal(args[0], DEMO)
    if len(args) == 2 and args[0] == "generate":
        return terminal("generate", args[1])
    return 2


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print("\n中止しました。", file=sys.stderr)
        sys.exit(130)
    except (OSError, model.ModelError) as exc:
        print(f"\nHassaku LCM  {exc}", file=sys.stderr)
        sys.exit(1)
