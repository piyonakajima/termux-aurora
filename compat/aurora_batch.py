"""Fixed-work GPU batches shared by the coordinator and each Termux worker."""
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import select
import signal
import struct
import subprocess
import sys
import threading
from time import monotonic


_TIMEOUT = 10
# Independently computed with integer arithmetic for aurora_gpu._inputs(512):
# transpose(A) @ B, row-major little-endian FP32. Every sum is exactly
# representable and none is zero, so signed zero cannot vary between GPUs.
_REFERENCE = "01c6014ff631974575b8f730d86e8239373776598652f3cab7975aeeb3b6d879"


class BatchError(RuntimeError):
    """Skip the entire comparison if a device cannot prove its result."""


def _check(start, count):
    if not (type(start) is int and 0 <= start <= 1_000_000 and
            type(count) is int and 1 <= count <= 64):
        raise BatchError("分散計算の範囲が不正です。")


class _Kernel:
    def __init__(self, gemm):
        if sha256(gemm.reference).hexdigest() != _REFERENCE:
            raise BatchError("GPU の初回計算が基準値と一致しません。")
        self.gemm = gemm

    def batch(self, start, count):
        _check(start, count)
        g = self.gemm
        # A job's matrix rotation depends only on its global index, never
        # the device or the order jobs were received. Advance one extra
        # step per cycle so striding by 128 does not repeat the same output.
        rotations = g.n // 4
        position, stop = start, start + count
        while position < stop:
            cycle, offset = divmod(position, rotations)
            g.offset = (offset + cycle) % rotations
            length = min(stop - position, rotations - offset)
            g.run(length)
            position += length
        # One synchronized readback per batch. Check all 262,144 entries
        # of the last product, then bind the result to this exact job.
        result = g.read()
        split = ((stop + (stop - 1) // rotations) % rotations) * 4 * g.n * 4
        if result != g.reference[split:] + g.reference[:split]:
            raise BatchError("GPU の計算結果が一致しません。")
        checksum = sha256(struct.pack(">II", start, count))
        checksum.update(result)
        return checksum.hexdigest()


def _worker():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import aurora_gpu as gpu

    # Keep any native driver messages off the reply pipe.
    with os.fdopen(os.dup(1), "wb", buffering=0) as reply:
        os.dup2(2, 1)

        def send(**data):
            reply.write(json.dumps(data).encode("ascii") + b"\n")

        state = Path.home() / ".local/state/aurora"
        try:
            state.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (state / "gpu.lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise BatchError("ほかの画面で GPU を測定中です。")
                # If Android kills the supervisor during a blocked native
                # driver call, the worker must still release the GPU lock.
                signal.alarm(_TIMEOUT + 5)
                with gpu._context() as bind:
                    info = gpu._hardware(gpu._info(bind))
                    kernel = _Kernel(gpu._Gemm(bind, 512))
                    send(info=info)
                    while True:
                        signal.alarm(0)
                        line = sys.stdin.buffer.readline(128)
                        signal.alarm(_TIMEOUT + 5)
                        if not line:
                            break
                        job = json.loads(line)
                        if not isinstance(job, list) or len(job) != 2:
                            raise BatchError("分散計算の指示が不正です。")
                        send(digest=kernel.batch(*job))
        except (gpu.GPUError, BatchError) as exc:
            send(error=str(exc)[:240])


class Engine:
    """One persistent, isolated GPU process. Warmup ends before __enter__ returns."""

    def __init__(self):
        self._child = None
        self._closed = threading.Event()
        self._lock = threading.RLock()
        self.info = {}

    def __enter__(self):
        with self._lock:
            if self._child or self._closed.is_set():
                raise BatchError("GPU 測定を再開できません。")
            env = os.environ.copy()
            for key in ("DISPLAY", "WAYLAND_DISPLAY", "EGL_PLATFORM", "LD_LIBRARY_PATH",
                        "LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE", "GALLIUM_DRIVER"):
                env.pop(key, None)
            try:
                self._child = subprocess.Popen(
                    [sys.executable, "-I", "-B", str(Path(__file__).resolve())],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    env=env, bufsize=0)
                self.info = self._receive("info")
                if not (isinstance(self.info, dict) and all(
                        isinstance(self.info.get(k), str) and self.info[k]
                        for k in ("gpu", "gl", "vendor"))):
                    raise BatchError("GPU の情報を取得できません。")
                return self
            except OSError as exc:
                self.close()
                raise BatchError("GPU 測定を開始できません。") from exc
            except BaseException:
                self.close()
                raise

    def _receive(self, field):
        stream = self._child.stdout
        deadline = monotonic() + _TIMEOUT
        data = bytearray()
        while not self._closed.is_set():
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise BatchError("GPU の応答がありません。")
            if not select.select([stream], [], [], min(.1, remaining))[0]:
                continue
            chunk = stream.read(8192)
            if not chunk:
                raise BatchError("GPU 処理が異常終了しました。")
            data.extend(chunk)
            if len(data) > 8192:
                break
            if b"\n" in data:
                try:
                    msg = json.loads(data)
                except (ValueError, RecursionError):
                    break
                if isinstance(msg, dict):
                    if isinstance(msg.get("error"), str):
                        raise BatchError(msg["error"][:240])
                    if field in msg:
                        return msg[field]
                break
        if self._closed.is_set():
            raise BatchError("GPU 測定を中止しました。")
        raise BatchError("GPU の応答が不正です。")

    def batch(self, start, count):
        _check(start, count)
        with self._lock:
            if self._child is None or self._closed.is_set():
                raise BatchError("GPU 測定を開始してください。")
            try:
                self._child.stdin.write(json.dumps([start, count]).encode("ascii") + b"\n")
                digest = self._receive("digest")
                if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                    raise BatchError("GPU の検算結果が不正です。")
                return digest
            except OSError as exc:
                self.close()
                raise BatchError("GPU との通信に失敗しました。") from exc
            except BaseException:
                self.close()
                raise

    def close(self):
        # A different thread can cancel a blocked GPU call. The reader
        # notices the event before we close or reuse either descriptor.
        self._closed.set()
        with self._lock:
            child, self._child = self._child, None
            if child is None:
                return
            child.stdin.close()
            try:
                child.wait(timeout=.25)
            except subprocess.TimeoutExpired:
                child.kill()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    # A driver can be stuck in an uninterruptible syscall.
                    # Reap once the kernel releases it, without blocking UI.
                    threading.Thread(target=child.wait, daemon=True).start()
            finally:
                child.stdout.close()

    def __exit__(self, *exc):
        self.close()


if __name__ == "__main__":
    _worker()
