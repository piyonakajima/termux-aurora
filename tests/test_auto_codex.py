"""Offline Codex CLI and app-server protocol tests. No account or API calls."""
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import auto_codex as runner
from project_files import Project


# Exercise the actual stdio handshake, environment, stdin and MCP adapter.
FAKE = r'''#!/usr/bin/python3
import json, os, pathlib, signal, subprocess, sys, time
home = pathlib.Path.home()
args = sys.argv[1:]
assert not {"OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_HOME", "API_SECRET"} & os.environ.keys()
mode = (home / "mode").read_text()
print("private diagnostics", file=sys.stderr)
if args == ["login", "status"]:
    print("Logged in using API key" if mode == "key" else "Logged in using ChatGPT", file=sys.stderr)
elif args == ["app-server", "--listen", "stdio://"]:
    assert json.loads(input())["method"] == "initialize"
    print('{"id": 1, "result": {}}', flush=True)
    assert json.loads(input())["method"] == "initialized"
    assert json.loads(input()) == {"method": "account/rateLimits/read", "id": 2, "params": {}}
    print('{"method":"account/updated","params":{}}')
    if mode == "error":
        print('{"id":2, "error":{"message":"private"}}', flush=True)
    else:
        print(json.dumps({"id":2, "result": {"rateLimits": {
            "limitId":"codex", "primary":{"usedPercent":7},
            "secondary":{"usedPercent": 90 if mode == "limit" else 35}
        }}}), flush=True)
    sys.stdin.read()
elif args[0] == "exec":
    here = pathlib.Path.cwd()
    (home / "ran").write_text(str(here))
    assert not list(here.iterdir())
    assert args[args.index("--sandbox")+1] == "read-only"
    assert "--ignore-user-config" in args and "--ephemeral" in args
    assert "features.shell_tool=false" in args and 'forced_login_method="chatgpt"' in args
    for name in ("apps", "plugins", "hooks", "browser_use", "computer_use",
                 "view_image", "image_generation", "unified_exec", "multi_agent"):
        assert f"features.{name}=false" in args
    assert "private" not in str(args) and args[-1] == "-" and "private" in sys.stdin.read()
    if mode == "timeout":
        time.sleep(60)
    if mode == "failure":
        sys.exit(1)
    answer = here / args[args.index("--output-last-message")+1]
    if mode == "link":
        answer.symlink_to(home / "mode")
    else:
        config = next(x for x in args if x.startswith("mcp_servers.aurora_project.args="))
        req = {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{
            "name":"project_propose","arguments":{"path":"test.txt","text":"after"}}}
        out = subprocess.check_output([sys.executable, *json.loads(config.split("=",1)[1])],
                                      input=(json.dumps(req)+"\n").encode())
        assert not json.loads(out)["result"].get("isError")
        answer.write_text("提案\x1b\u202e\n")
else:
    sys.exit(2)
'''


class AutoCodexTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), OPENAI_API_KEY="private",
                                     CODEX_API_KEY="private", CODEX_HOME="/no", API_SECRET="private"))
        cli = self.home / ".local/bin/codex"
        cli.parent.mkdir(parents=True)
        cli.write_text(FAKE)
        cli.chmod(0o700)
        self.root = self.home / "Projects/test"
        self.root.mkdir(parents=True)
        self.source = self.root / "test.txt"
        self.source.write_text("before")
        self.drafts = self.home / "drafts"
        self.drafts.mkdir(mode=0o700)
        self.ran = self.home / "ran"

    def submit(self, mode, stop=lambda: False):
        (self.home / "mode").write_text(mode)
        return runner.run(self.root, self.drafts, "--private", stop)

    def test_draft_never_changes_the_project(self):
        self.assertEqual(self.submit("good"), "提案")
        self.assertEqual(self.source.read_text(), "before")
        [(_, change)] = list(Project(self.root, self.drafts)._pending())
        self.assertEqual(change["text"], "after")
        self.assertFalse(Path(self.ran.read_text()).exists())
        self.assertEqual(runner.check_quota(), 35)

    def test_no_turn_for_api_key_exhausted_or_unknown_quota(self):
        for mode in ("key", "limit", "error"):
            with self.subTest(mode=mode), self.assertRaises(runner.RunError) as caught:
                self.submit(mode)
            self.assertNotIn("private", str(caught.exception))
            self.assertFalse(self.ran.exists())

    def test_quota_formats_and_ambiguous_responses(self):
        window = {"primary": {"usedPercent": 89}, "credits": {"hasCredits": True}}
        self.assertEqual(runner._usage({"rateLimitsByLimitId": {"codex": window}}), 89)
        self.assertEqual(runner._usage({"rateLimits": {"secondary": {"usedPercent": 0}}}), 0)
        for data in (None, {}, {"rateLimitsByLimitId": {"other": window}}, {"rateLimits": {}},
                     {"rateLimits": window, "ordinaryUsageAllowed": False},
                     {"rateLimits": dict(window, spendControlReached=True)},
                     {"rateLimits": dict(window, rateLimitReachedType="rate_limit_reached")},
                     {"rateLimits": window, "rateLimitsByLimitId": {"codex": {"primary": {"usedPercent": 99}}}}):
            with self.assertRaises(runner.RunError):
                runner._usage(data)
        for percent in (90, 100, -3, False, None, "0"):
            with self.assertRaises(runner.RunError):
                runner._usage({"rateLimits": {"primary": {"usedPercent": percent}}})

    def test_bad_answer_and_failed_call_do_not_leak_diagnostics(self):
        for mode in ("failure", "link"):
            with self.subTest(mode=mode), self.assertRaises(runner.RunError) as caught:
                self.submit(mode)
            self.assertNotIn("private", str(caught.exception))
            self.assertFalse(Path(self.ran.read_text()).exists())

    def test_stop_and_timeout_kill_the_process_group(self):
        for timeout, stop in ((3, self.ran.exists), (.4, lambda: False)):
            self.ran.unlink(missing_ok=True)
            with patch.object(runner, "TIMEOUT", timeout), patch("os.killpg", wraps=os.killpg) as kill:
                with self.assertRaises(runner.RunError):
                    self.submit("timeout", stop)
                self.assertEqual(kill.call_args.args[1], signal.SIGKILL)
            self.assertFalse(Path(self.ran.read_text()).exists())


if __name__ == "__main__":
    unittest.main()
