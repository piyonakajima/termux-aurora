"""One private, session-scoped llama.cpp process on the Termux host."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
from time import monotonic

_HOST = "127.0.0.1"
_LOAD_TIMEOUT = 90
_TURN_TIMEOUT = 240
_INVALID = "ローカル AI の応答を読み取れません。もう一度試してください。"
_CANCELLED = "生成を中止しました。"


class InferenceError(RuntimeError):
    pass


def _exec_child(parent, command):
    # This helper runs in a fresh interpreter. Never use preexec_fn in the
    # threaded controller. Terminate the server even if Android kills its owner.
    import ctypes
    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
        sys.exit(1)
    if os.getppid() != parent:
        sys.exit(1)
    os.execv(command[0], command)


def _launch(binary, *args, capture=False):
    # Exclude proxy, HF, LLAMA_*, AIP_* and other inherited configuration.
    keep = ("HOME", "PATH", "PREFIX", "TMPDIR", "LD_LIBRARY_PATH", "LD_PRELOAD",
            "ANDROID_ROOT", "ANDROID_DATA", "LANG", "LC_ALL", "EXTERNAL_STORAGE")
    return subprocess.Popen(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "_exec", str(os.getpid()),
         binary, *args],
        env={k: os.environ[k] for k in keep if k in os.environ},
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL)


def _stop(proc):
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=.35)
    except subprocess.TimeoutExpired:
        proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=.5)


def _device(binary, cancelled):
    # Use only an enumerated Android GPU backend. Requesting offload does
    # not by itself prove that every layer ran on the GPU.
    proc = _launch(binary, "--list-devices", capture=True)
    try:
        deadline = monotonic() + 12
        while monotonic() < deadline:
            if cancelled.is_set():
                raise InferenceError(_CANCELLED)
            try:
                raw, _ = proc.communicate(timeout=.1)
            except subprocess.TimeoutExpired:
                continue
            if proc.returncode == 0:
                for line in raw.decode("utf-8", errors="replace").splitlines():
                    match = re.match(r"\s*((?:Vulkan|OpenCL)\d*)\s*:", line, re.I)
                    if match and not re.search("llvmpipe|softpipe|swiftshader|lavapipe|software|\\bCPU\\b",
                                               line, re.I):
                        return match[1]
            break
        raise InferenceError("GPU を検出できません。Termux で llama-server --list-devices を確認するか、CPU で試してください。")
    finally:
        _stop(proc)
        proc.stdout.close()


def _stream(response, emit, started):
    # Require llama.cpp's final usage and stop marker. An interrupted turn
    # must never look successful or be appended to the next prompt.
    count = tps = reason = None
    content = False
    while True:
        line = response.readline(65537)
        if not line or len(line) > 65536:
            raise InferenceError(_INVALID)
        if not line.startswith(b"data:"):
            continue
        value = line[5:].strip()
        if value == b"[DONE]":
            break
        message = json.loads(value)
        if not isinstance(message, dict) or "error" in message:
            raise InferenceError(_INVALID)
        if message.get("usage"):
            count = message["usage"].get("completion_tokens")
        if message.get("timings"):
            timings = message["timings"]
            count = count or timings.get("predicted_n")
            tps = timings.get("predicted_per_second")
        for choice in message.get("choices", []):
            reason = choice.get("finish_reason") or reason
            # Reasoning fields, control messages and tool calls are not chat text.
            text = (choice.get("delta") or {}).get("content")
            if text:
                if not isinstance(text, str):
                    raise InferenceError(_INVALID)
                content |= bool(text.strip())
                emit(dict(status="delta", text=text))
    if reason not in ("stop", "length") or type(count) is not int or count <= 0:
        raise InferenceError(_INVALID)
    if not content:
        raise InferenceError("回答が空でした。質問を短くして、もう一度試してください。")
    elapsed = max(monotonic() - started, .000001)
    if type(tps) not in (int, float) or not math.isfinite(tps) or tps <= 0:
        tps = count / elapsed
    return dict(tokens=count, tps=float(tps), elapsed=elapsed, truncated=reason == "length")


class Engine:
    """The owner calls generate serially and closes the engine on session exit."""

    def __init__(self, model, gpu=False):
        self.model = Path(model)
        self.gpu = gpu
        self._launcher = None
        self._server = self._port = self._alias = self._key = None

    def close(self):
        proc = self._server
        self._server = self._port = self._alias = self._key = None
        _stop(proc)
        if self._launcher is not None:
            self._launcher.shutdown()
            self._launcher = None

    def _headers(self):
        return {"Authorization": "Bearer " + self._key, "Content-Type": "application/json"}

    def _start(self, emit, cancelled):
        if self._server is not None and self._server.poll() is None:
            return
        binary = shutil.which("llama-server")
        if not binary or not self.model.is_file():
            raise InferenceError("Termux で aurora llm setup を実行してください。")
        emit(dict(status="loading", message="GPU を確認しています…" if self.gpu else "Qwen を読み込んでいます…"))
        device = _device(binary, cancelled) if self.gpu else "none"
        if self.gpu:
            emit(dict(status="loading", message=f"{device} を指定して Qwen を読み込んでいます…"))
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((_HOST, 0))
            self._port = probe.getsockname()[1]
        self._alias = "aurora-" + secrets.token_hex(16)
        self._key = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory(prefix="aurora-qwen.") as temp:
            keyfile = Path(temp) / "key"
            with os.fdopen(os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                print(self._key, file=f)
            # PR_SET_PDEATHSIG tracks the spawning thread on Linux. Keep it
            # alive when Aurora's per-turn worker exits between questions.
            if self._launcher is None:
                self._launcher = ThreadPoolExecutor(max_workers=1)
            self._server = self._launcher.submit(
                _launch, binary, "-m", str(self.model), "--alias", self._alias,
                "--host", _HOST, "--port", str(self._port), "--api-key-file", str(keyfile),
                "--offline", "--no-webui", "--no-slots", "--log-disable",
                "-t", "4", "-c", "4096", "-np", "1", "--cache-ram", "0",
                "--device", device, "-ngl", "99" if self.gpu else "0",
                "--jinja", "--reasoning", "off").result()
            deadline = monotonic() + _LOAD_TIMEOUT
            while monotonic() < deadline:
                if cancelled.wait(.1):
                    raise InferenceError(_CANCELLED)
                if self._server.poll() is not None:
                    if self.gpu:
                        raise InferenceError("GPU モードで起動できません。CPU で試してください。")
                    raise InferenceError("Qwen の起動に失敗しました。空きメモリを確認し、Termux で aurora llm setup を再実行してください。")
                with contextlib.closing(http.client.HTTPConnection(_HOST, self._port, timeout=.6)) as client:
                    try:
                        # Confirm our random instance name before sending user data.
                        client.request("GET", "/v1/models", headers=self._headers())
                        response = client.getresponse()
                        if response.status == 503:
                            continue
                        if response.status != 200 or json.loads(response.read(65536))["data"][0]["id"] != self._alias:
                            raise InferenceError("ローカル AI の接続先を確認できません。")
                        return
                    except (OSError, http.client.HTTPException):
                        continue
            raise InferenceError("Qwen の起動がタイムアウトしました。")

    def generate(self, messages, emit, cancelled, limit=512):
        if (not messages or not isinstance(messages, list)
                or not all(isinstance(m, dict) and set(m) == {"role", "content"}
                           and m["role"] in ("user", "assistant", "system")
                           and isinstance(m["content"], str) for m in messages)
                or type(limit) is not int or not 1 <= limit <= 4096):
            raise InferenceError("質問の形式または回答の長さを確認してください。")
        if cancelled.is_set():
            raise InferenceError(_CANCELLED)
        finished = threading.Event()
        timed_out = threading.Event()

        def watchdog():
            # A driver hang can stall an HTTP read. Terminating this private
            # process also closes its connection, unblocking the reader.
            deadline = monotonic() + _TURN_TIMEOUT
            while not finished.wait(.05):
                if monotonic() >= deadline:
                    timed_out.set()
                if timed_out.is_set() or cancelled.is_set():
                    _stop(self._server)
                    return

        watch = threading.Thread(target=watchdog, daemon=True)
        watch.start()
        completed = False
        try:
            self._start(emit, cancelled)
            body = json.dumps(dict(model=self._alias, messages=messages, stream=True,
                                   stream_options=dict(include_usage=True), max_tokens=limit,
                                   chat_template_kwargs=dict(enable_thinking=False),
                                   temperature=.7, top_p=.8, top_k=20),
                              ensure_ascii=False).encode()
            started = monotonic()
            with contextlib.closing(http.client.HTTPConnection(_HOST, self._port, timeout=_TURN_TIMEOUT)) as client:
                client.request("POST", "/v1/chat/completions", body=body, headers=self._headers())
                response = client.getresponse()
                if response.status in (400, 413):
                    raise InferenceError("入力が長すぎるか、形式が合いません。会話をリセットするか、短くして試してください。")
                if response.status != 200:
                    raise InferenceError("Qwen が回答できませんでした。再度お試しください。")
                result = _stream(response, emit, started)
                completed = True
                return result
        except (OSError, http.client.HTTPException, ValueError, KeyError,
                IndexError, TypeError, AttributeError, OverflowError, RecursionError):
            raise InferenceError(_INVALID) from None
        finally:
            finished.set()
            watch.join()
            if timed_out.is_set() or cancelled.is_set() or not completed:
                self.close()
            if cancelled.is_set():
                raise InferenceError(_CANCELLED) from None
            if timed_out.is_set():
                raise InferenceError("回答に時間がかかったため停止しました。") from None


if __name__ == "__main__" and sys.argv[1:2] == ["_exec"]:
    _exec_child(int(sys.argv[2]), sys.argv[3:])
