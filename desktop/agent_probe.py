"""Check interactive startup in a fresh PTY without submitting a prompt or logging in."""
import argparse
import errno
import json
import sys
import fcntl
import os
from pathlib import Path
import pty
import re
import secrets
import select
import shutil
import signal
import subprocess
import tempfile
import termios
import time


sys.path.insert(0, str(Path(__file__).resolve().parent))
import codex_files

LIMIT = 25
ANSI = re.compile(rb"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")


def screen(tool, data):
    # Match controls, not just a splash banner or version. Crossterm may use
    # cursor movements in place of spaces. Never print the terminal transcript.
    words = re.sub(rb"[^a-z0-9]", b"", ANSI.sub(b"", data).lower())
    if tool == "claude":
        if (b"choosethetextstyle" in words or b"choosethetheme" in words or
                (b"darkmode" in words and b"lightmode" in words)):
            return "テーマ選択"
        if b"selectloginmethod" in words or b"claudeaccountwithsubscription" in words:
            return "ログイン選択"
    elif b"signinwithchatgpt" in words or b"signinwithdevicecode" in words:
        return "ログイン選択"
    elif b"codex" in words and b"project" in words and b"proceed" in words:
        return "プロジェクト確認"
    if b"yesitrust" in words or b"doyoutrustthe" in words or b"trustthisfolder" in words:
        return "作業フォルダ確認"
    return None


def controlling_tty():
    # Some CLI terminal libraries open /dev/tty for cursor queries.
    try:
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    except OSError:
        pass


def check_terminal(master, child, tool, seconds):
    deadline = time.monotonic() + seconds
    data = b""
    while time.monotonic() < deadline:
        if not select.select([master], [], [], .15)[0]:
            if child.poll() is not None:
                break
            continue
        try:
            chunk = os.read(master, 8192)
        except OSError as exc:
            if exc.errno != errno.EIO:
                raise
            break
        if not chunk:
            break
        # Reply only to terminal cursor-position requests, never send Enter.
        if b"\x1b[6n" in data[-3:] + chunk:
            os.write(master, b"\x1b[1;1R")
        data = (data + chunk)[-65536:]
        label = screen(tool, data)
        if label:
            time.sleep(.25)
            if child.poll() is None:
                return True, label
            break
    output = ANSI.sub(b"", data).lower()
    if any(msg in output for msg in (b"unable to connect", b"failed to connect",
                                     b"econnrefused", b"enotfound", b"network error")):
        return False, "接続できません。通信と端末の日時を確認してください。"
    if b"permission denied" in output or b"eacces" in output:
        return False, "アクセス権限のエラーです。aurora shell で直接起動してください。"
    code = child.poll()
    if code is not None:
        return False, f"初期画面の前に終了（{code}）"
    return False, "初期画面を確認できません。開発画面から直接起動してください。"


def check_sandbox(binary, work, env, seconds):
    # Exercise Codex's own sandbox before anyone spends a model request.
    token = secrets.token_hex(12).encode()
    (work / "probe.txt").write_bytes(token)
    proc = subprocess.run(
        ["/usr/bin/timeout", "-k", "2s", str(seconds), binary, "sandbox", "--",
         "/bin/cat", "probe.txt"],
        cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True,
    )
    if proc.returncode == 0 and proc.stdout == token:
        return True, "コマンドでファイルを読み取れました。"
    err = proc.stderr.lower()
    if proc.returncode in (124, 137):
        return False, "時間切れです。"
    if b"mount isolation" in err:
        return False, "マウントを隔離できません。"
    if any(s in err for s in (b"bwrap", b"namespace", b"landlock", b"operation not permitted")):
        return False, "OS がサンドボックスの起動を制限しています。"
    return False, f"コマンドで読み取れません（終了コード {proc.returncode}）。"


def check_files(binary, work, env, seconds):
    """Call the real Codex app server. No model turn, account or prompt."""
    marker = secrets.token_hex(12)
    Path(work, "probe.txt").write_text(marker)
    # Only this temporary directory lacks a project. Never change normal settings.
    argv = [binary, "app-server", "--listen", "stdio://",
            "-c", "project_doc_max_bytes=0", *codex_files.config(work)]
    options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                   cwd=work, env=env, process_group=0)
    proc = subprocess.Popen(argv, **options)
    deadline = time.monotonic() + seconds
    pending = b""

    def rpc(seq, method, **params):
        nonlocal pending
        request = dict(method=method, params=params)
        if seq is not None:
            request["id"] = seq
        proc.stdin.write(json.dumps(request).encode() + b"\n")
        proc.stdin.flush()
        while seq is not None:
            while b"\n" not in pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
                    raise TimeoutError()
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk or len(pending) > 2**21:
                    raise ValueError()
                pending += chunk
            line, _, pending = pending.partition(b"\n")
            response = json.loads(line)
            if response.get("id") == seq and "method" not in response:
                return response["result"]

    try:
        rpc(1, "initialize", clientInfo={"name": "aurora_check", "version": "1"})
        rpc(None, "initialized")
        thread = rpc(2, "thread/start", ephemeral=True, cwd=str(work), sandbox="read-only")
        reply = rpc(3, "mcpServer/tool/call", threadId=thread["thread"]["id"],
                    server=codex_files.SERVER, tool="project_read", arguments={"path": "probe.txt"})
        ok = not reply.get("isError") and any(
            item.get("type") == "text" and item.get("text") == marker
            for item in reply["content"])
        return ok, "一時ファイルの読み取りに成功" if ok else "読み取り結果が一致しません。"
    except (OSError, KeyError, AttributeError, ValueError, TypeError, IndexError):
        return False, "Codex とファイルツールを接続できません。aurora help dev を確認してください。"
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        proc.stdout.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


def probe(tool, seconds=LIMIT, *, sandbox=False, files=False):
    path = f"{Path.home()}/.local/bin:/usr/local/bin:/usr/bin:/bin"
    binary = shutil.which(tool, path=path)
    if not binary:
        return False, f"未導入。Termux で aurora dev install {tool} を実行してください。"
    # Codex refuses to create its helper links under /tmp.
    with tempfile.TemporaryDirectory(prefix=".aurora-check-", dir=Path.home()) as home:
        work = Path(home) / "project"
        work.mkdir()
        (Path(home) / ".codex").mkdir(mode=0o700)
        (Path(home) / ".claude").mkdir(mode=0o700)
        env = dict(HOME=home, PATH=path, PWD=str(work), LANG="C.UTF-8", SHELL="/bin/bash",
                   TERM="xterm-256color", COLORTERM="truecolor",
                   CODEX_HOME=f"{home}/.codex", CLAUDE_CONFIG_DIR=f"{home}/.claude",
                   DISABLE_AUTOUPDATER="1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        if files:
            return check_files(binary, work, env, seconds)
        if sandbox:
            return check_sandbox(binary, work, env, seconds)
        command = [binary, "--no-daemon"] if tool == "codex" else [binary]
        master, slave = pty.openpty()
        child = None
        try:
            termios.tcsetwinsize(slave, (36, 110))
            options = dict(cwd=work, env=env, stdin=slave, stdout=slave, stderr=slave)
            try:
                child = subprocess.Popen(command, **options, start_new_session=True,
                                         preexec_fn=controlling_tty)
            except PermissionError:
                # PRoot may prohibit setsid. Keep cleanup confined to our group.
                child = subprocess.Popen(command, **options, process_group=0)
            os.close(slave)
            slave = None
            return check_terminal(master, child, tool, seconds)
        finally:
            if slave is not None:
                os.close(slave)
            os.close(master)
            if child is not None:
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(child.pid, sig)
                    except ProcessLookupError:
                        break
                    if sig == signal.SIGTERM:
                        time.sleep(.2)
                child.wait(timeout=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", nargs="?", choices=("claude", "codex"))
    selected = parser.parse_args().tool
    print(f"Debian  {os.uname().machine}  page={os.sysconf('SC_PAGESIZE')}", flush=True)
    success = True
    for tool in ([selected] if selected else ("claude", "codex")):
        try:
            ok, detail = probe(tool)
        except (OSError, subprocess.SubprocessError) as exc:
            ok, detail = False, f"端末を検査できません（{type(exc).__name__}）"
        print(f"{tool}  {'OK' if ok else 'NG'}  {detail}", flush=True)
        success &= ok
        if tool == "codex" and ok:
            try:
                readable, note = probe("codex", seconds=12, sandbox=True)
            except (OSError, subprocess.SubprocessError) as exc:
                readable, note = False, f"検査できません（{type(exc).__name__}）。"
            print(f"codex sandbox  {'OK' if readable else 'NG'}  {note}", flush=True)
            try:
                files_ok, detail = probe("codex", seconds=35, files=True)
            except (OSError, subprocess.SubprocessError) as exc:
                files_ok, detail = False, f"検査できません（{type(exc).__name__}）。"
            print(f"codex files  {'OK' if files_ok else 'NG'}  {detail}", flush=True)
            if not files_ok:
                return 1
            if not readable:
                print("シェルは使えません。ファイルの読み取りと変更案の作成には aurora dev files を使えます。")
                if success:
                    return 3
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
