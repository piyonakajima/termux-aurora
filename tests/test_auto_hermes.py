"""Exercise the child process and script without the optional download."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import auto_hermes as scheduler


STUB = r"""
import os, subprocess, time
from pathlib import Path

def create_job(**args):
    home = Path.home()
    Path(__file__).with_name("runs").write_text(f"{os.getpid()} {home}")
    assert home == Path.cwd() and os.environ["HERMES_HOME"] == str(home / ".hermes")
    assert "OPENAI_API_KEY" not in os.environ and "TELEGRAM_BOT_TOKEN" not in os.environ
    assert not (home / ".hermes/.env").exists()
    assert args == dict(prompt="", schedule="every 5m", name="aurora",
                        no_agent=True, script="tick.sh", deliver="local")
    @create@
    return {"id": "aurora-id"}

def trigger_job(job):
    assert job == "aurora-id"

def tick(verbose, headless):
    assert not verbose and headless
    script = Path.home() / ".hermes/scripts/tick.sh"
    @action@
"""
FIRE = 'subprocess.run(["/bin/bash", script], check=True)'


class HermesTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), OPENAI_API_KEY="secret",
                                     TELEGRAM_BOT_TOKEN="token", HERMES_HOME="/not-aurora"))
        self.enterContext(patch.object(scheduler, "POLL", .01))
        self.enterContext(patch.object(scheduler, "SETUP_TIMEOUT", 3))
        install = self.home / ".local/share/aurora-auto/hermes-install"
        binary = install / "cron-runtime/bin/python3"
        binary.parent.mkdir(parents=True)
        binary.symlink_to(sys.executable)
        self.source = install / "hermes-agent/cron/__init__.py"
        self.source.parent.mkdir(parents=True)
        self.log = self.source.with_name("runs")

    def install_stub(self, action=FIRE, create="pass"):
        self.source.write_text(STUB.replace("@create@", create).replace("@action@", action))

    def assert_clean(self):
        pid, home = self.log.read_text().split(" ", 1)
        self.assertFalse(Path(home).exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid), 0)
        self.log.unlink()
        return home

    def test_discovery(self):
        with self.assertRaisesRegex(scheduler.HermesError, "install-hermes"):
            scheduler.check()
        self.install_stub()
        self.assertIsNone(scheduler.check())

    def test_startup_and_real_script_marker_only(self):
        self.install_stub(FIRE + '\n    while script.with_name("tick").exists(): time.sleep(.01)\n    ' + FIRE)
        self.enterContext(patch.object(scheduler, "HEARTBEAT_TIMEOUT", 2))
        homes = []
        for _ in range(2):
            calls = []
            scheduler.run(lambda: calls.append(1), lambda: len(calls) == 2)
            homes.append(self.assert_clean())
        self.assertNotEqual(*homes)

    def test_exit_and_missing_signal_never_run_the_queue_again(self):
        self.enterContext(patch.object(scheduler, "HEARTBEAT_TIMEOUT", .05))
        for script, expected in (('raise ValueError("private")', 0), (FIRE, 1)):
            with self.subTest(script=script):
                self.install_stub(script)
                calls = []
                with self.assertRaises(scheduler.HermesError) as context:
                    scheduler.run(lambda: calls.append(1), lambda: False)
                self.assertNotIn("private", str(context.exception))
                self.assertEqual(len(calls), expected)
                self.assert_clean()

    def test_create_failure_and_startup_timeout(self):
        for setup in ("raise SystemExit(1)", "time.sleep(30)"):
            with self.subTest(setup=setup), patch.object(scheduler, "SETUP_TIMEOUT", 1):
                self.install_stub(create=setup)
                with self.assertRaises(scheduler.HermesError):
                    scheduler.run(self.fail, lambda: False)
                self.assert_clean()

    def test_callback_errors_always_reap_child(self):
        def abort():
            raise RuntimeError("stop now")

        def abort_when_ready():
            if self.log.exists() and self.log.stat().st_size:
                abort()
            return False

        for tick, stop in ((abort, lambda: False), (lambda: None, abort_when_ready)):
            self.install_stub()
            with self.assertRaisesRegex(RuntimeError, "stop now"):
                scheduler.run(tick, stop)
            self.assert_clean()

    def test_stop_before_or_during_setup(self):
        self.install_stub(create="time.sleep(30)")
        scheduler.run(self.fail, lambda: True)
        self.assertFalse(self.log.exists())
        scheduler.run(self.fail, lambda: self.log.exists() and self.log.stat().st_size)
        self.assert_clean()
