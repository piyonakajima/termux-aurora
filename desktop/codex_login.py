"""ChatGPT browser login via a private Codex app-server stdio connection."""
import json
import os
import select
import signal
import stat
import subprocess
import sys
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit


def valid_url(value):
    """Accept only the official sign-in endpoint with Codex's local callback."""
    if (not isinstance(value, str) or len(value) > 16384 or not value.isascii()
            or not value.isprintable() or any(c in value for c in (" ", "\\", "#"))):
        return False
    try:
        url = urlsplit(value)
        if (url.scheme, url.netloc, url.path) != ("https", "auth.openai.com", "/oauth/authorize"):
            return False
        fields = parse_qs(url.query, keep_blank_values=True, max_num_fields=64)
        redirect, = fields.get("redirect_uri", [])
        return (redirect in {f"http://{host}:{port}/auth/callback"
                            for host in ("127.0.0.1", "localhost") for port in (1455, 1457)}
                and all(len(fields.get(key, [])) == 1 and fields[key][0]
                        for key in ("state", "code_challenge")))
    except ValueError:
        return False


def stop_group(proc):
    """Only child groups started by this login, never existing browsers."""
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=.6)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=.6)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        pass


class Login:
    """Nonblocking JSON-RPC. Codex owns the callback, credentials and storage."""
    def __init__(self, env):
        self.url = self.login_id = self.result = None
        self.pending = b""
        self.initialized = False
        self.deadline = monotonic() + 45
        env = dict(env, PWD="/")
        env.pop("CODEX_APP_SERVER_LOGIN_ISSUER", None)
        self.proc = subprocess.Popen(
            ["codex", "app-server", "--listen", "stdio://"], cwd="/",
            env=env, process_group=0, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            os.set_blocking(self.proc.stdout.fileno(), False)
            self.send(1, "initialize", clientInfo={"name": "aurora_dev", "version": "1"})
        except OSError:
            self.close()
            raise

    def send(self, seq, method, **params):
        message = dict(method=method, params=params)
        if seq is not None:
            message["id"] = seq
        self.proc.stdin.write(json.dumps(message).encode() + b"\n")
        self.proc.stdin.flush()

    def receive(self, message):
        if not isinstance(message, dict):
            return False
        if "method" in message:
            if message["method"] == "account/login/completed" and self.login_id:
                params = message.get("params")
                if isinstance(params, dict) and params.get("loginId") == self.login_id:
                    return params.get("success") is True
            return None
        seq = message.get("id")
        reply = message.get("result")
        if seq == 1 and not self.initialized and isinstance(reply, dict):
            self.initialized = True
            self.send(None, "initialized")
            self.send(2, "account/login/start", type="chatgpt")
        elif (seq == 2 and self.initialized and self.login_id is None and isinstance(reply, dict)
              and reply.get("type") == "chatgpt" and valid_url(reply.get("authUrl"))
              and isinstance(reply.get("loginId"), str) and 0 < len(reply["loginId"]) <= 128):
            self.login_id = reply["loginId"]
            self.url = reply["authUrl"]
            self.deadline = monotonic() + 10 * 60
        else:
            return False
        return None

    def poll(self):
        if self.result is not None:
            return self.result
        try:
            if monotonic() >= self.deadline:
                self.cancel()
                return False
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk or len(self.pending) > 1024 * 1024:
                self.result = False
                return False
            *messages, self.pending = (self.pending + chunk).split(b"\n")
            for line in messages:
                self.result = self.receive(json.loads(line))
                if self.result is not None:
                    break
        except BlockingIOError:
            pass
        except (OSError, ValueError, RecursionError):
            # Errors can contain authorization details. Never echo raw replies.
            self.result = False
        return self.result

    def cancel(self):
        if self.result is None and self.login_id:
            try:
                self.send(3, "account/login/cancel", loginId=self.login_id)
            except OSError:
                pass
        self.result = False
        self.url = None

    def close(self):
        if self.result is None:
            self.cancel()
        self.url = self.login_id = None
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        self.proc.stdout.close()
        stop_group(self.proc)


def phone_login(out):
    """One foreground login. Only the initiating Termux pipe receives the URL."""
    if not stat.S_ISFIFO(os.fstat(out.fileno()).st_mode):
        return 2
    # A closed reader means Termux stopped or Android rejected the intent.
    reader = select.poll()
    reader.register(out, select.POLLERR | select.POLLHUP)
    env = dict(os.environ, PATH=os.path.expanduser("~/.local/bin") + ":/usr/local/bin:/usr/bin:/bin")
    status = subprocess.run(["/usr/local/bin/aurora-dev", "status"], cwd="/", env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=15)
    if status.returncode == 0:
        print("ready", file=out, flush=True)
        return 0
    if status.returncode != 1:
        return 2
    session = Login(env)
    sent = False
    try:
        while not reader.poll(0):
            result = session.poll()
            if result is not None:
                if result and sent:
                    print("complete", file=out, flush=True)
                    return 0
                return 1
            if not sent and session.url:
                if not valid_url(session.url):
                    return 1
                print(session.url, file=out, flush=True)
                sent = True
            sleep(.2)
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    if sys.argv[1:] != ["--phone"]:
        sys.exit(2)
    try:
        sys.exit(phone_login(sys.stdout))
    except (OSError, subprocess.TimeoutExpired, KeyboardInterrupt):
        sys.exit(1)
