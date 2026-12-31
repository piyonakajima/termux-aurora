"""Termux side of Aurora Cluster. Only this process sees Android's GPU libraries."""
import contextlib
import datetime
import fcntl
import json
import os
from pathlib import Path
import select
import signal
import stat
import subprocess
import sys
import tempfile
from time import monotonic

DURATIONS = {"quick": 5, "long": 30}
COMMANDS = ("probe", "quick", "long", "cancel")
STATE = Path.home() / ".local/state/aurora"
HISTORY = STATE / "gpu-v1.json"
HISTORY_KEYS = ("date", "gpu", "seconds", "size", "gflops", "first", "last", "peak", "samples")
TIMEOUT = 15


def property_value(name):
    try:
        text = subprocess.check_output(["/system/bin/getprop", name], timeout=1,
                                       stderr=subprocess.DEVNULL, text=True)
        return "".join(ch for ch in text.strip() if ch.isprintable())[:60]
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


def device():
    ram = 0
    try:
        with open("/proc/meminfo") as mem:
            for line in mem:
                if line.startswith("MemTotal:"):
                    ram = round(int(line.split()[1]) / (1024 ** 2), 1)
                    break
    except (OSError, IndexError, ValueError):
        pass
    return dict(model=property_value("ro.product.model") or "この端末",
                android=property_value("ro.build.version.release"), ram_gb=ram)


def valid_result(row):
    return (isinstance(row, dict) and all(isinstance(row.get(k), str)
            and 0 < len(row[k]) <= 128 for k in ("gpu", "date"))
            and all(type(row.get(k)) in (float, int) and 0 < row[k] < 10**12
                    for k in HISTORY_KEYS[2:]))


def previous():
    try:
        with HISTORY.open(encoding="utf-8") as src:
            entries = json.loads(src.read(16384))
        if isinstance(entries, list):
            return [{k: entry[k] for k in HISTORY_KEYS} for entry in entries[:4]
                    if valid_result(entry)]
    except (OSError, ValueError, RecursionError):
        pass
    return []


def save(row):
    entries = [{k: row[k] for k in HISTORY_KEYS}] + previous()[:3]
    fd, path = tempfile.mkstemp(dir=STATE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(entries, out, allow_nan=False, ensure_ascii=False)
        os.replace(path, HISTORY)
    finally:
        Path(path).unlink(missing_ok=True)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def work(action):
    # A fresh process isolates vendor libraries, crashes and blocked driver calls.
    # Do not import packages from the current working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aurora_gpu import GPUError, benchmark, probe

    def send(status, **fields):
        sys.stdout.buffer.write(encode(dict(status=status, **fields)))
        sys.stdout.buffer.flush()

    try:
        if action == "probe":
            send("ready", **probe())
        else:
            result = benchmark(DURATIONS[action], lambda data: send("running", **data))
            send("done", **result)
    except GPUError as exc:
        send("error", error=str(exc)[:240])


def spawn(action):
    env = os.environ.copy()
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "EGL_PLATFORM", "LD_LIBRARY_PATH",
                "LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE", "GALLIUM_DRIVER"):
        env.pop(key, None)
    return subprocess.Popen([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                             "_work", action], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, bufsize=0)


def error(message):
    return dict(status="error", error=message)


def monitor(action, publish, control):
    duration = DURATIONS.get(action, 0)
    if duration:
        publish(dict(status="running", target=duration, elapsed=0))
    deadline = monotonic() + TIMEOUT + duration
    child = spawn(action)
    try:
        watch = [child.stdout] if control is None else [child.stdout, control]
        data = b""
        final = None
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return error("GPU の応答がないため測定を中止しました。")
            readable, _, _ = select.select(watch, [], [], remaining)
            if control in readable:
                # A new window may already be waiting for a fresh probe when
                # we receive the old window's cancellation in the same read.
                actions = os.read(control, 4096).splitlines()
                if actions and actions[-1] == b"probe" and (duration or b"cancel" in actions):
                    return dict(status="reprobe")
                if b"cancel" in actions:
                    return dict(status="cancelled")
            if child.stdout not in readable:
                continue
            chunk = os.read(child.stdout.fileno(), 4096)
            if not chunk:
                if child.wait(timeout=2) == 0 and final:
                    return final
                return error("GPU 処理が異常終了しました。OpenGL ES 3.1 の対応状況を確認してください。")
            data += chunk
            if len(data) > 16384:
                return error("GPU 応答が不正です。")
            while b"\n" in data:
                line, data = data.split(b"\n", 1)
                if not line.startswith(b'{"status":'):
                    continue
                event = json.loads(line)
                if event["status"] == "running":
                    publish(dict(event, target=duration))
                else:
                    final = event
    finally:
        if child.poll() is None:
            child.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(timeout=2)
        child.stdout.close()


def run(action, emit, control=None):
    info = device()

    def publish(event):
        emit(dict(info, **event, history=previous()))

    try:
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (STATE / "gpu.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                publish(error("ほかの画面で GPU を測定中です。終了後に再試行してください。"))
                return
            result = monitor(action, publish, control)
            while result.get("status") == "reprobe":
                action = "probe"
                result = monitor(action, publish, control)
            if result.get("status") == "done":
                result["date"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                if action not in DURATIONS or not valid_result(result):
                    result = error("測定結果を検証できませんでした。")
                else:
                    save(result)
            publish(result)
    except (OSError, ValueError, subprocess.SubprocessError):
        publish(error("測定処理または結果の保存に失敗しました。Termux の空き容量を確認してください。"))


def serve(directory):
    # Only fixed actions come from the private X11 mount. The producer never
    # follows a pathname supplied in a command or waits for a desktop reader.
    request = directory / "request"
    reply = directory / "reply"
    flags = os.O_NONBLOCK | os.O_NOFOLLOW
    fd = os.open(request, os.O_RDWR | flags)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise ValueError("request")
        def emit(event):
            payload = encode(event)
            if len(payload) > 4096:
                payload = encode(dict(event, history=[]))
            try:
                writer = os.open(reply, os.O_WRONLY | flags)
                try:
                    if stat.S_ISFIFO(os.fstat(writer).st_mode):
                        os.write(writer, payload)
                finally:
                    os.close(writer)
            except OSError:
                pass

        while True:
            select.select([fd], [], [])
            # Each application request is a single short, atomic write.
            actions = os.read(fd, 4096).splitlines()
            if actions and actions[-1] == b"probe":
                run("probe", emit, fd)
                continue
            if b"cancel" in actions:
                emit(dict(status="cancelled", history=previous()))
                continue
            for action in ("long", "quick"):
                if action.encode() in actions:
                    run(action, emit, fd)
                    break
    finally:
        os.close(fd)


def cli(action):
    status = 1
    def show(event):
        nonlocal status
        state = event["status"]
        if state == "error":
            print(event["error"], file=sys.stderr)
        elif state == "running":
            speed = f'  {event["gflops"]:.2f} GFLOPS' if "gflops" in event else ""
            print(f'測定中  {event["elapsed"]:.1f} / {event["target"]} 秒{speed}', flush=True)
        else:
            print(f'{event["model"]}  Android {event["android"]}  RAM {event["ram_gb"]} GiB')
            print(f'{event["gpu"]}  {event["gl"]}')
            if state == "done":
                print(f'FP32 行列積  {event["size"]} × {event["size"]}  {event["seconds"]:.1f} 秒')
                print(f'平均 {event["gflops"]:.2f} GFLOPS  最高 {event["peak"]:.2f} GFLOPS')
                print(f'開始時 {event["first"]:.2f}  終了時 {event["last"]:.2f} GFLOPS')
            status = 0
    run(action, show)
    return status


def main(args):
    if len(args) == 2 and args[0] == "_work" and args[1] in COMMANDS[:3]:
        work(args[1])
        return 0
    # The launcher uses this entry point directly, never from user arguments.
    if len(args) == 2 and args[0] == "_serve":
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        serve(Path(args[1]))
        return 0
    if args == ["history"]:
        rows = previous()
        if not rows:
            print("測定履歴はありません。")
        for item in rows:
            print(f'{item["date"]}  {item["gpu"]}  {item["seconds"]:.1f} 秒  {item["gflops"]:.2f} GFLOPS')
        return 0
    if len(args) == 1 and args[0] in COMMANDS[:3]:
        return cli(args[0])
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
