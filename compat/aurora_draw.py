"""Offline Hassaku LCM generation in native Termux. Setup alone downloads files."""
from datetime import datetime
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import select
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
import aurora_taesd as tae
from aurora_sd_log import RenderLog, parse_devices
from aurora_bridge import PromptBridge, fail, serve_prompts

LIMIT = 1200
TIMEOUT = 900
DEMO = "a quiet mountain lake at sunrise, pine trees, orange sky, anime landscape, no people"
EXAMPLE = "A quiet mountain lake at sunrise, pine trees, warm light, anime landscape"
BENCH_SEED = 1545230853
MODES = {"ask": (512, ("cpu",)), "gpu": (512, ("gpu",)), "bench": (512, ("cpu", "gpu")),
         "fast": (512, ("cpu",)), "fgpu": (512, ("gpu",)), "fbench": (512, ("cpu", "gpu")),
         "low": (256, ("cpu",)), "glow": (256, ("gpu",)), "mini": (256, ("cpu", "gpu"))}
GPU_SETUP = "Termux で aurora draw setup --gpu を実行してください。"
FAST_SETUP = "Termux で aurora draw setup --fast を実行してください。"
TARGET = 30.0
FAST_THREADS = min(6, os.cpu_count() or 4)
PNG_HEADER = bytes.fromhex("89504e470d0a1a0a0000000d49484452")
PNG_END = bytes.fromhex("0000000049454e44ae426082")
MAX_IMAGE = 2 * 1024 * 1024


def engine(backend="cpu"):
    name = "aurora-sd-vulkan" if backend == "gpu" else "aurora-sd"
    return Path(os.environ["PREFIX"]) / "libexec" / name / "bin/sd-cli"


def state_dir():
    return Path.home() / ".local/state/aurora"


def fast_settings(gpu):
    # No free-form engine flags from disk or the desktop. A stale preference
    # must never change the standard render or select an uninstalled GPU.
    path = state_dir() / "fast-512-v1.txt"
    default = dict(fast_steps=1, fast_gpu=False, fast_threads=FAST_THREADS)
    try:
        if not path.is_symlink() and path.is_file() and path.stat().st_size <= 64:
            match = re.fullmatch(r"(cpu|gpu) ([12]) ([1-6]) (\d{1,4}\.\d{3})\n", path.read_text("ascii"))
            if match and int(match[3]) <= FAST_THREADS and (match[1] == "cpu" or gpu):
                return dict(fast_steps=int(match[2]), fast_gpu=match[1] == "gpu",
                            fast_threads=int(match[3]), fast_seconds=float(match[4]))
    except (OSError, ValueError):
        pass
    return default


def status():
    if not os.access(engine(), os.X_OK) or not model.ready():
        return dict(status="missing", message="Termux で aurora draw setup を実行してください。")
    info = dict(status="ready", gpu=os.access(engine("gpu"), os.X_OK), fast=tae.ready())
    if info["fast"]:
        info.update(fast_settings(info["gpu"]))
    return info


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


def environment(profile="default", threads=4):
    keep = ("HOME", "PATH", "PREFIX", "TMPDIR", "LD_LIBRARY_PATH", "LD_PRELOAD",
            "ANDROID_ROOT", "ANDROID_DATA", "ANDROID_RUNTIME_ROOT", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS=str(threads))
    # Set these only in a Vulkan renderer, never on the CPU, device probe or
    # other Termux processes. Keep the installed CLI and Q8 weights unchanged.
    if profile in ("adreno", "mixed", "segmented", "decode"):
        nodes = "1" if profile in ("segmented", "decode") else "8"
        env.update(GGML_VK_MAX_NODES_PER_SUBMIT=nodes, GGML_VK_SERIALIZE_SUBMISSIONS="1",
                   GGML_VK_DISABLE_ASYNC="1")
    if profile in ("mixed", "decode"):
        env.update(GGML_VK_DISABLE_FUSION="1", GGML_VK_DISABLE_GRAPH_OPTIMIZE="1",
                   GGML_VK_DISABLE_INTEGER_DOT_PRODUCT="1")
    return env


def capture(args, folder, cancel, timeout, receive, profile="default", threads=4):
    """Drain both streams. Emit only parsed fields, never a prompt or raw log."""
    with subprocess.Popen(args, cwd=folder, env=environment(profile, threads), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0) as proc:
        try:
            end = monotonic() + timeout
            buffer = b""
            fd = proc.stdout.fileno()
            eof = False
            while not eof or proc.poll() is None:
                if cancel.is_set():
                    return dict(status="cancelled")
                if monotonic() > end:
                    return fail(f"{timeout}秒以内に完了しなかったため、中止しました。")
                if eof:
                    cancel.wait(.05)
                    continue
                if not select.select([fd], [], [], .12)[0]:
                    continue
                data = os.read(fd, 16384)
                if not data:
                    eof = True
                    data = b"\n"
                # A live bar ends in erase-to-end-of-line, without a newline.
                *lines, buffer = re.split(rb"\r|\n|\x1b\[K", buffer + data)
                for line in lines:
                    if line and len(line) <= 4096:
                        receive(line.decode("utf-8", "replace"))
                if len(buffer) > 4096:
                    buffer = b""
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if proc.returncode == -signal.SIGKILL:
            return fail("処理が停止しました。ほかのアプリを閉じて空きメモリを増やしてください。")
        if proc.returncode:
            return dict(fail(f"生成エンジンが停止しました（終了コード {proc.returncode}）。"),
                        returncode=proc.returncode)


def device(cancel):
    if not os.access(engine("gpu"), os.X_OK):
        return fail(GPU_SETUP)
    lines = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result = capture([engine("gpu"), "--list-devices"], tmp, cancel, 45,
                             lambda line: lines.append(line) if len(lines) < 512 else None)
    except OSError:
        return fail("Vulkan を起動できません。CPU は利用できます。")
    if result:
        if result["status"] == "error":
            result["message"] = "Vulkan の確認に失敗しました。" + result["message"]
        return result
    devices = parse_devices("\n".join(lines))
    if not devices:
        return fail("Vulkan 対応の実機 GPU が見つかりません。CPU を選んでください。")
    return dict(status="ready", selector=devices[0][0], device=devices[0][1])


class Progress:
    """Use renderer milestones, never the passage of time, to move the bar."""
    def __init__(self, send, selector, previous, **info):
        self.send, self.info = send, info
        component = "vae" if info.get("profile") == "decode" else "unet"
        self.log = RenderLog(selector, component="taesd" if info.get("fast") else component,
                             steps=info.get("steps", 4))
        self.previous = previous
        self.start = monotonic()
        self.sampling = self.decoding = self.per_step = None
        # With the pinned VAE, 512px decoding uses nine overlapping tiles.
        # Its first estimate must reserve more time than a one-tile preview.
        self.sample_end = 80 if info.get("fast") else (38 if info["size"] == 512 else 54)

    def report(self, status, message, percent):
        event = dict(self.info, status=status, message=message, percent=percent)
        now = monotonic()
        remaining = None
        if self.previous:
            remaining = self.previous - (now - self.start)
        if self.decoding is not None and self.log.tiles_done:
            tiles = self.log.tiles_done
            remaining = (now - self.decoding) / tiles * (self.log.tiles_total - tiles)
        elif self.per_step:
            # Scale the initial decode estimate by measured sampling speed.
            estimate = self.per_step * self.log.total * (99 - percent) / (self.sample_end - 6)
            if remaining is None or remaining <= 0:
                remaining = estimate
            else:
                remaining = .65 * remaining + .35 * estimate
        if remaining and 0 < remaining <= TIMEOUT and percent < 98:
            event["eta"] = max(1.0, remaining)
        self.send(event)

    def feed(self, line):
        update = self.log.feed(line)
        if not update:
            return
        stage, _ = update
        now = monotonic()
        if stage == "sampling" and self.sampling is None:
            self.sampling = now
        if self.sampling is not None and self.log.step and self.decoding is None:
            self.per_step = (now - self.sampling) / self.log.step
        if stage == "decoding" and self.decoding is None:
            self.decoding = now
        done = self.log.step
        sample = 6 + (self.sample_end - 6) * done // self.log.total
        decoded = self.sample_end + (98 - self.sample_end) * self.log.tiles_done // max(1, self.log.tiles_total)
        percent, label = {
            "loading": (1, "モデルを読込中"),
            "encoding": (3, "文章を解析中"),
            "sampling": (sample, f"描画 {done} / {self.log.total} ステップ完了" if done else "描画を開始"),
            "decoding": (decoded, "画像を復元中"),
            "saving": (99, "PNG を作成中"),
        }[stage]
        if stage == "decoding" and self.log.tiles_total:
            label += f"　{self.log.tiles_done} / {self.log.tiles_total}"
        self.report("progress", label, percent)


def run_engine(folder, prompt, seed, cancelled, progress, selector, size, profile="default"):
    (folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    gpu = selector != "cpu"
    fast = progress.info.get("fast", False)
    threads = progress.info.get("threads", FAST_THREADS) if fast else 4
    decode = ["--taesd", tae.MODEL, "--mmap", "--scheduler", "lcm"] if fast else ["--vae-tiling"]
    placement = selector
    options = []
    if gpu and profile == "mixed":
        placement = f"diffusion={selector},te=cpu,vae=cpu"
        options = ["--conv-direct", "off", "--attn-type", "off"]
    elif gpu and profile == "segmented":
        # 512 has a much larger UNet attention graph than the setup preview.
        # Split it at model block boundaries as well as limiting submissions.
        options = ["--segmented-compute", "on", "--attn-type", "diffusion=flash", "--conv-direct", "off"]
    elif gpu and profile == "decode":
        # Only the decoder (tiled VAE or single-pass TAESD) runs on the GPU.
        placement = f"diffusion=cpu,te=cpu,vae={selector}"
        options = ["--conv-direct", "off", "--attn-type", "vae=off"]
    args = [engine("gpu" if gpu else "cpu"), "-m", model.MODEL,
            "--prompt-file", "prompt.txt", "-o", "image.png",
            "--backend", placement, "--auto-fit", "off", "--threads", str(threads), *options,
            "-W", str(size), "-H", str(size), "--steps", str(progress.log.total), "--cfg-scale", "1",
            "--sampling-method", "lcm", "--clip-skip", "2", "--seed", str(seed),
            *decode, "--disable-image-metadata", "--log-level", "verbose"]
    result = capture(args, folder, cancelled, TIMEOUT, progress.feed,
                     profile=profile if gpu else "default", threads=threads)
    if gpu and not result and progress.log.error_code == "DEVICE_LOST":
        result = fail("GPU との接続が切れました。")
    if result:
        if result["status"] == "error" and gpu:
            log = progress.log
            stage = {"loading": "読込", "encoding": "文章解析", "sampling": f"描画 {log.step}/{log.total}",
                     "decoding": "画像復元", "saving": "PNG 保存"}[log.stage]
            reason = log.diagnostic()
            if reason and "returncode" in result:
                reason += f"（終了コード {result['returncode']}）"
            result["message"] = f"{stage}　{reason or result['message']}"
            result["error_code"] = log.error_code
            result["stage"] = log.stage
        return result
    if gpu and not progress.log.gpu_confirmed:
        return fail("Vulkan での描画を確認できません。GPU の速度は記録しません。CPU を選べます。")
    if fast and not progress.log.confirmed:
        return fail("TAESD による復元を確認できません。標準 512 を使えます。")
    path = folder / "image.png"
    if not path.exists() or not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size > MAX_IMAGE:
        return fail("生成結果のファイルを確認できません。")
    image = path.read_bytes()
    header = PNG_HEADER + size.to_bytes(4, "big") * 2
    if not image.startswith(header) or not image.endswith(PNG_END):
        return fail(f"{size} × {size} の PNG を読み取れません。")
    return image


def previous_duration(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 64:
            return None
        seconds = float(path.read_text(encoding="ascii"))
        return seconds if 0 < seconds <= TIMEOUT else None
    except (OSError, ValueError):
        return None


def record(path, data):
    # Local settings and timing data never contain prompts or images.
    try:
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            tmp = Path(temp) / "new"
            save_new(tmp, data.encode())
            os.replace(tmp, path)
    except OSError:
        return False
    return True


GPU_LABEL = {"default": "GPU", "adreno": "GPU（分割実行）", "mixed": "GPU＋CPU",
             "segmented": "GPU（ブロック分割）", "decode": "CPU描画＋GPU復元"}


def profile_path(adapter, size=256):
    key = adapter["selector"] + ":" + adapter["device"]
    if size == 512:
        key += ":512"
    return state_dir() / ("gpu-profile-" + hashlib.sha256(key.encode()).hexdigest()[:16])


def gpu_profile(adapter, setup=False, size=256):
    # Keep the existing 256px choice without treating it as proof for 512.
    fold = re.search(r"\bAdreno\b.*\b840\b", adapter["device"], re.I)
    if size == 512 and not fold:
        # Older setup could choose CPU text/decoding for non-Adreno phones.
        return gpu_profile(adapter, setup=setup, size=256)
    if not setup:
        path = profile_path(adapter, size)
        alternate = "decode" if size == 512 else "mixed"
        try:
            if (not path.is_symlink() and path.is_file() and path.stat().st_size <= 16
                    and path.read_bytes() == (alternate + "\n").encode()):
                return alternate
        except OSError:
            pass
    if fold:
        return "segmented" if size == 512 else "adreno"
    return "default"


def comparison_text(cpu, gpu, profile="default"):
    ratio = cpu / gpu
    label = GPU_LABEL[profile] if profile in ("mixed", "decode") else "GPU"
    winner = "ほぼ同速" if round(ratio, 2) == 1 else (f"{label} が高速" if ratio > 1 else "CPU が高速")
    return f"CPU {cpu:.1f} 秒　{label} {gpu:.1f} 秒　{label} は CPU の {ratio:.2f} 倍速（{winner}）"


class DrawSession:
    text_actions = tuple(MODES)

    def __init__(self, directory=None):
        self.preview = directory / "draw-preview.png" if directory else None

    def clear(self):
        if self.preview:
            self.preview.unlink(missing_ok=True)

    release = clear

    def reply(self, text, emit, cancel, seed=None, action="ask", setup=False, trial=None):
        try:
            return self._render(text.strip(), emit, cancel, seed, action, setup, trial)
        except OSError:
            return fail("画像を生成または保存できません。Termux の空き容量と ~/Pictures/Aurora を確認してください。")

    def _render(self, prompt, emit, cancel, seed, action, setup, trial):
        requested = monotonic()
        info = status()
        if info["status"] != "ready":
            return info
        if action not in MODES:
            return fail("この生成方法には対応していません。")
        fast = action in ("fast", "fgpu", "fbench")
        settings = {}
        if fast:
            if not info["fast"]:
                return fail(FAST_SETUP)
            steps, threads = trial or (info["fast_steps"], info["fast_threads"])
            settings = dict(fast=True, steps=steps, threads=threads)
        if not prompt or len(prompt.encode()) > LIMIT or "\0" in prompt:
            return fail("内容を UTF-8 で1,200バイト以内に収めてください。")
        if "<" in prompt or ">" in prompt:
            return fail("外部モデルの指定には対応していません。山かっこを外してください。")
        root = state_dir()
        private_dir(root)
        private_dir(pictures())
        fd = os.open(root / "draw.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "r+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return fail("別の画面で画像を生成中です。完了後にもう一度お試しください。")
            if cancel.is_set():
                return dict(status="cancelled")
            size, backends = MODES[action]
            bench = len(backends) == 2
            adapter = {}
            if "gpu" in backends:
                if not info["gpu"]:
                    return fail(GPU_SETUP)
                emit(dict(status="loading", message="Vulkan 対応 GPU を確認中…",
                          backend=backends[0], size=size, run=1, runs=len(backends)))
                adapter = device(cancel)
                if adapter["status"] != "ready":
                    return adapter
            if seed is None:
                seed = BENCH_SEED if bench else secrets.randbelow(2**31 - 1) + 1
            result = dict(seed=seed, size=size, **settings)
            if adapter:
                result["device"] = adapter["device"]
            for run, backend in enumerate(backends, 1):
                if cancel.is_set():
                    return dict(status="cancelled")
                selector = adapter["selector"] if backend == "gpu" else "cpu"
                meta = dict(backend=backend, size=size, run=run, runs=len(backends), **settings)
                if run == 2:
                    meta["cpu_seconds"] = result["cpu_seconds"]
                probe = setup and action == "glow"
                profile = "default"
                if backend == "gpu":
                    profile = "decode" if fast else gpu_profile(adapter, setup=probe, size=size)
                # Each retry uses a new process and directory. A comparison
                # must time one attempt on each backend, never a recovery.
                modes = [profile]
                if probe:
                    modes.append("mixed")
                elif not bench and profile == "segmented":
                    modes.append("decode")
                prior = 0
                for attempt, mode in enumerate(modes):
                    if cancel.is_set():
                        return dict(status="cancelled")
                    key = backend if mode == "default" else mode
                    if fast:
                        key = f"fast-{key}-{steps}-{threads}"
                    timing = root / f"render-{key}-{size}.seconds"
                    tracker = Progress(emit, selector, previous_duration(timing), **meta,
                                       profile=mode, retry=bool(attempt))
                    loading = "GPU 切断のため CPU で描画を再開します" if attempt and mode == "decode" else "モデルを読込中"
                    tracker.report("loading", loading, 0)
                    with tempfile.TemporaryDirectory(prefix="draw-", dir=root) as tmp:
                        started = monotonic()
                        image = run_engine(Path(tmp), prompt, seed, cancel, tracker, selector, size, profile=mode)
                        elapsed = monotonic() - started
                    if cancel.is_set() or not isinstance(image, dict) or attempt + 1 >= len(modes):
                        break
                    if image["status"] != "error":
                        break
                    if probe:
                        if image.get("returncode") != 1:
                            break
                        retry = "描画は GPU、文章解析と画像復元は CPU でもう一度試します。"
                    else:
                        if (image.get("error_code") != "DEVICE_LOST"
                                or image.get("stage") not in ("loading", "encoding", "sampling")
                                or image.get("returncode") == -signal.SIGKILL):
                            break
                        retry = "同じ 512 × 512 で CPU 描画と GPU 復元を試します。"
                    prior = elapsed
                    emit(dict(meta, status="loading", profile=mode, message=image["message"] + "\n" + retry))
                if cancel.is_set():
                    return dict(status="cancelled")
                if isinstance(image, dict):
                    if run == 2:
                        image["cpu_seconds"] = result["cpu_seconds"]
                        if profile == "segmented" and image.get("error_code") == "DEVICE_LOST":
                            image["message"] = "DEVICE_LOST　通常の GPU 生成で復元設定を試してください。"
                    return image
                if elapsed <= 0:
                    return fail("処理時間を計測できませんでした。")
                result.update(backend=backend, elapsed=prior + elapsed)
                if prior:
                    result["retried"] = True
                if backend == "gpu":
                    result["profile"] = mode
                result[backend + "_seconds"] = elapsed
                record(timing, str(elapsed))
                tracker.report("progress", "描画完了", 100)
                if run < len(backends):
                    del image
            if cancel.is_set():
                return dict(status="cancelled")
            # The CPU control runs in a private temporary folder. A comparison
            # publishes only the final, verified Vulkan output.
            name = f"Aurora-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(4)}.png"
            if trial:
                # Include a durable PNG write and preview copy in calibration
                # without adding test pictures to the user's gallery.
                with tempfile.TemporaryDirectory(dir=root) as temp:
                    save_new(Path(temp) / name, image)
                    save_new(Path(temp) / "preview.png", image)
            else:
                save_new(pictures() / name, image)
            if (setup and action == "glow") or (result.get("retried") and result.get("profile") == "decode"):
                if not record(profile_path(adapter, size), result["profile"] + "\n"):
                    return fail("生成できましたが、GPU 設定を保存できませんでした。空き容量を確認してください。")
            if bench:
                cpu, gpu = result["cpu_seconds"], result["gpu_seconds"]
                result["speedup"] = cpu / gpu
                record(root / "last-comparison.txt",
                       f"{datetime.now():%Y-%m-%d %H:%M}  {size} × {size}  {tracker.log.total}ステップ  "
                       f"{result['device']}\n{comparison_text(cpu, gpu, result['profile'])}\n")
            if self.preview and not trial:
                try:
                    self.clear()
                    save_new(self.preview, image)
                except OSError:
                    return fail(f"プレビューを開けません。Termux の ~/Pictures/Aurora/{name} に保存しました。")
            digest = hashlib.sha256(image).hexdigest()
            if fast and not bench:
                # Include the integrity check, device probe, loading, sampling,
                # decoding and file writes. Never stop a render at the target.
                total = monotonic() - requested
                result.update(elapsed=total, target_met=total <= TARGET)
                if tracker.sampling is not None and tracker.decoding is not None:
                    result["sampling_seconds"] = tracker.decoding - tracker.sampling
                    result["decode_save_seconds"] = requested + total - tracker.decoding
            if trial:
                return dict(result, status="done")
            return dict(result, status="done", filename=name, sha256=digest)


def show_progress(event):
    backend = event["backend"].upper()
    if backend == "GPU":
        backend = GPU_LABEL[event.get("profile", "default")]
    run = f"{event['run']}/{event['runs']}  " if event["runs"] > 1 else ""
    percent = f"{event['percent']:3d}%  " if "percent" in event else ""
    eta = f"  残り約{event['eta']:.0f}秒" if event.get("eta") and event.get("percent", 0) < 100 else ""
    print(f"{run}{backend}  {percent}{event['message']}{eta}", flush=True)


def fast_summary(result):
    label = GPU_LABEL["decode"] if result["backend"] == "gpu" else "CPU"
    target = "30秒以内" if result["target_met"] else "30秒超過"
    return (f'高速 512 × 512　{label}　{result["steps"]}ステップ　'
            f'{result["threads"]}スレッド　{result["elapsed"]:.2f} 秒（{target}）')


def tune_fast():
    info = status()
    if info["status"] != "ready":
        print(info["message"], file=sys.stderr)
        return 1
    print("[1/2] 高速 512 用に TAESD を確認します（初回約 9.8 MB）。", flush=True)
    tae.install(lambda pct, msg: print(f"\r{pct:3d}%  {msg}   ", end="", flush=True))
    print("\n[2/2] 同じ風景を描いて比較します。テスト画像は残しません。", flush=True)
    candidates = []

    def measure(backend, steps, threads):
        action = "fgpu" if backend == "gpu" else "fast"
        result = DrawSession().reply(EXAMPLE, show_progress, threading.Event(), seed=BENCH_SEED,
                                     action=action, trial=(steps, threads))
        if result["status"] != "done":
            print(result.get("message", "中止しました。"), file=sys.stderr)
            return
        print(fast_summary(result), flush=True)
        if "sampling_seconds" in result:
            print(f'  描画 {result["sampling_seconds"]:.2f} 秒　復元と保存 {result["decode_save_seconds"]:.2f} 秒')
        candidates.append(result)

    measure("cpu", 1, FAST_THREADS)
    if info["gpu"]:
        measure("gpu", 1, FAST_THREADS)
    if not candidates:
        print("高速 512 の計測に失敗しました。標準 512 をお使いください。", file=sys.stderr)
        return 1
    best = min(candidates, key=lambda r: r["elapsed"])
    # Thermal limits or slow cores may make a smaller thread pool faster.
    if not best["target_met"] and FAST_THREADS > 4:
        measure(best["backend"], 1, 4)
        best = min(candidates, key=lambda r: r["elapsed"])
    # Give the second step a chance only with headroom. The measured time,
    # never this estimate, decides whether to retain the higher-detail image.
    if best["elapsed"] + best.get("sampling_seconds", best["elapsed"]) <= TARGET - 1:
        measure(best["backend"], 2, best["threads"])
        if candidates[-1]["steps"] == 2 and candidates[-1]["elapsed"] <= TARGET - 1:
            best = candidates[-1]
    data = f'{best["backend"]} {best["steps"]} {best["threads"]} {best["elapsed"]:.3f}\n'
    if not record(state_dir() / "fast-512-v1.txt", data):
        print("高速 512 の設定を保存できませんでした。", file=sys.stderr)
        return 1
    print("採用した設定　" + fast_summary(best))
    print("標準 512 は従来の4ステップで、細部を優先します。")
    return 0


def terminal(command, prompt, action="ask"):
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
        adapter = device(threading.Event())
        if adapter.get("device"):
            print("Vulkan  " + adapter["device"])
            for size in (256, 512):
                print(f"{size} × {size}  " + GPU_LABEL[gpu_profile(adapter, size=size)])
        else:
            print("Vulkan  " + adapter["message"])
        if info["fast"]:
            route = GPU_LABEL["decode"] if info["fast_gpu"] else "CPU"
            print(f'高速 512　{route}　{info["fast_steps"]}ステップ　{info["fast_threads"]}スレッド')
            if "fast_seconds" in info:
                print(f'設定時の実測　{info["fast_seconds"]:.2f} 秒')
        last = state_dir() / "last-comparison.txt"
        if not last.is_symlink() and last.is_file() and last.stat().st_size < 1024:
            print("前回の速度比較", "".join(c for c in last.read_text() if c.isprintable() or c in "\n　").strip())
        return 0
    result = DrawSession().reply(prompt, show_progress, threading.Event(), action=action,
                                 seed=42 if command == "setup" else None, setup=command == "setup")
    if result["status"] != "done":
        if result.get("cpu_seconds"):
            print(f'CPU {result["cpu_seconds"]:.1f} 秒')
        print(result.get("message", "中止しました。"), file=sys.stderr)
        return 1
    size = result["size"]
    if result.get("device"):
        print("Vulkan  " + result["device"])
    label = GPU_LABEL[result["profile"]] if result["backend"] == "gpu" else "CPU"
    if "target_met" in result:
        print(fast_summary(result) + f'  seed {result["seed"]}')
    else:
        print(f'{size} × {size}  {label}  {result.get("steps", 4)}ステップ  {result["elapsed"]:.1f} 秒  seed {result["seed"]}')
    if command == "bench":
        print(comparison_text(result["cpu_seconds"], result["gpu_seconds"], result["profile"]))
    print(pictures() / result["filename"])
    return 0


def main(args):
    if len(args) == 2 and args[0] == "_serve":
        directory = Path(args[1])
        bridge = PromptBridge(directory / "draw-out", DrawSession(directory), status, LIMIT)
        return serve_prompts(directory / "draw-in", bridge)
    if args in (["setup"], ["status"]):
        return terminal(args[0], DEMO)
    if args == ["setup", "--gpu"]:
        return terminal("setup", DEMO, "glow")
    if args == ["setup", "--fast"]:
        return tune_fast()
    if args and args[0] in ("generate", "bench"):
        bench = args[0] == "bench"
        options = args[1:]
        preview = "--preview" in options
        fast = "--fast" in options
        gpu = "--gpu" in options
        if fast and preview:
            return 2
        if fast:
            options.remove("--fast")
        if preview:
            options.remove("--preview")
        if gpu and not bench:
            options.remove("--gpu")
        if len(options) > 1 or (not bench and not options) or (options and options[0].startswith("--")):
            return 2
        if fast:
            action = "fbench" if bench else ("fgpu" if gpu else "fast")
        elif bench:
            action = "mini" if preview else "bench"
        elif gpu:
            action = "glow" if preview else "gpu"
        else:
            action = "low" if preview else "ask"
        return terminal(args[0], options[0] if options else EXAMPLE, action)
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
