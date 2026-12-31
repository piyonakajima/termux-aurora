"""Use Hermes Agent's headless cron scheduler. Only Aurora starts Codex."""
from contextlib import contextmanager, suppress
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from typing import Callable


class HermesError(Exception):
    """Fixed diagnostics only. Never relay subprocess output or user paths."""


POLL = 1
SETUP_TIMEOUT = 120
HEARTBEAT_TIMEOUT = 12 * 60
SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"


def _install():
    return Path.home() / ".local/share/aurora-auto/hermes-install"


def check() -> None:
    install = _install()
    if not ((install / "hermes-agent/cron/__init__.py").is_file()
            and os.access(install / "cron-runtime/bin/python3", os.X_OK)):
        raise HermesError("Hermes が見つかりません。Termux で aurora auto install-hermes を実行してください。")


def _clock(source: str) -> None:
    # Run only inside the dedicated venv. A separate process keeps the
    # upstream package out of the process handling prompts and credentials.
    sys.path.insert(0, source)
    from cron import create_job, tick, trigger_job

    job = create_job(prompt="", schedule="every 5m", name="aurora",
                     no_agent=True, script="tick.sh", deliver="local")
    trigger_job(job["id"])
    parent = os.getppid()
    while os.getppid() == parent:
        tick(verbose=False, headless=True)
        sleep(15)


@contextmanager
def _process(root):
    env = dict(HOME=str(root), HERMES_HOME=str(root / ".hermes"), PWD=str(root),
               PATH=SYSTEM_PATH, LANG="C.UTF-8", TERM="dumb", SHELL="/bin/bash",
               HERMES_SAFE_MODE="1", HERMES_DISABLE_LAZY_INSTALLS="1", NO_COLOR="1")
    install = _install()
    args = [install / "cron-runtime/bin/python3", "-I", "-B", Path(__file__).resolve(),
            install / "hermes-agent"]
    proc = subprocess.Popen(args, process_group=0, cwd=root, env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        yield proc
    finally:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
        with suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=2)
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


def run(tick: Callable[[], None], stop: Callable[[], bool]) -> None:
    if stop():
        return
    check()
    try:
        with TemporaryDirectory(prefix="aurora-hermes-", dir="/tmp") as tmp:
            root = Path(tmp)
            profile = root / ".hermes"
            scripts = profile / "scripts"
            scripts.mkdir(parents=True)
            (profile / "config.yaml").write_text(
                "telemetry:\n  shared_metrics: {enabled: false, send: false}\n")
            # The fixed script signals readiness only. Never interpolate user input.
            (scripts / "tick.sh").write_text('#!/bin/bash\n: > "${0%/*}/tick"\n')
            marker = scripts / "tick"
            with _process(root) as clock:
                started = False
                deadline = monotonic() + SETUP_TIMEOUT
                while not stop():
                    if clock.poll() is not None:
                        raise HermesError("Hermes が終了しました。標準待機は aurora auto start です。")
                    if marker.is_file():
                        marker.unlink()
                        started = True
                        tick()
                        deadline = monotonic() + HEARTBEAT_TIMEOUT
                    elif monotonic() >= deadline:
                        if not started:
                            raise HermesError("Hermes の起動を確認できません。")
                        raise HermesError("Hermes の合図が12分間届かなかったため停止しました。")
                    else:
                        sleep(POLL)
    except OSError:
        raise HermesError("Hermes を実行できません。空き容量とインストールを確認してください。") from None


if __name__ == "__main__":
    _clock(sys.argv[1])
