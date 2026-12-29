"""Opt-in, authenticated model round trip in a disposable working directory."""
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codex_files

TOOLS = ("claude", "codex")
LIMIT = 120
PROMPT = ("Read only probe.txt in the current directory. Return its exact contents, "
          "without commentary or formatting. Do not change files or inspect other paths. "
          "If you cannot read the file, reply with only the sum of {a} and {b}.")


def command(tool, prompt, root):
    if tool == "claude":
        return [tool, "-p", "--restricted", "--tools", "Read", "--output-format", "text",
                "--no-session-persistence", "--max-turns", "3", prompt]
    return [tool, "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
            "--sandbox", "read-only", "-c", "project_doc_max_bytes=0",
            "--color", "never", "--output-last-message",
            "answer.txt", *codex_files.config(root),
            "Use the aurora_project MCP tool project_read with path probe.txt. " + prompt]


def failure(tool, code, data):
    # Only return fixed diagnostics. Any part of the response may contain secrets.
    data = data.lower()
    if any(x in data for x in (b"unknown option", b"unexpected argument", b"unrecognized option")):
        return f"検証用のオプションに未対応です。Termux で aurora dev install {tool} を実行してください。"
    if any(x in data for x in (b"not logged in", b"unauthorized", b"authentication",
                               b"login required", b"/login", b"401", b"api key", b"sign in")):
        return f"認証を確認してください。Aurora の開発画面で {tool} にログインしてから再試行します。"
    if code == 182 or any(x in data for x in (b"bwrap", b"bubblewrap", b"landlock", b"namespace",
                                              b"sandbox error", b"sandbox failed", b"mount isolation")):
        return "サンドボックスを確認してください。Android で実行できない場合は Linux 開発機で試してください。"
    return "応答を確認できません。通信状況、利用枠とログイン状態を確認してください。"


def probe(tool):
    with TemporaryDirectory(prefix="aurora-live-", dir="/tmp") as tmp:
        token = secrets.token_hex(12).encode()
        # A separate challenge lets us distinguish working chat from working
        # file access without another paid request or weakening permissions.
        a, b = (100 + secrets.randbelow(400) for _ in range(2))
        root = Path(tmp)
        argv = command(tool, PROMPT.format(a=a, b=b), root)
        (root / "probe.txt").write_bytes(token)
        # Let each CLI use its own local login. Never copy credential files or
        # pass through project variables, parent PWD or API keys from the shell.
        home = str(Path.home())
        env = dict(HOME=home, PWD=tmp, LANG="C.UTF-8", TERM="dumb", SHELL="/bin/bash",
                   PATH=f"{home}/.local/bin:/usr/local/bin:/usr/bin:/bin")
        options = dict(cwd=tmp, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            proc = subprocess.Popen(argv, **options, start_new_session=True)
        except PermissionError:
            proc = subprocess.Popen(argv, **options, process_group=0)
        try:
            out, err = proc.communicate(timeout=LIMIT)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise
        if tool == "codex" and not proc.returncode:
            answer = root / "answer.txt"
            if answer.is_symlink() or not answer.is_file():
                return failure(tool, 0, err)
            with answer.open("rb") as stream:
                out = stream.read(1024)
        if not proc.returncode and out.strip() == str(a + b).encode():
            return "モデルの応答は確認できましたが、ファイルを読めません。aurora dev verify で確認してください。"
        if proc.returncode or out.rstrip(b"\r\n") != token:
            return failure(tool, proc.returncode, out + err)
        return None


def main(args):
    if args and (len(args) != 1 or args[0] not in TOOLS):
        print("使い方  aurora dev live [claude|codex]")
        return 2
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("対話型の端末から実行してください。モデルへの送信はありません。")
        return 2
    targets = args or TOOLS
    print("実際の AI モデルを使います。対象は " + "、".join(targets) + " です。")
    if "codex" in targets:
        print("Codex はシェルを使わず、ファイルモードの読み取りを試します。")
    print("一時ファイルの乱数を読むよう各ツールに依頼します。利用枠を消費し、料金が発生する場合があります。")
    try:
        if input("実行する場合だけ y を入力してください > ").strip().lower() != "y":
            return 2
    except (EOFError, KeyboardInterrupt):
        return 2
    result = 0
    for tool in targets:
        print(tool, "の読み取りを確認しています。", flush=True)
        try:
            error = probe(tool)
        except subprocess.TimeoutExpired:
            error = "時間切れです。通信とログイン状態を確認してください。"
        except FileNotFoundError:
            error = f"実行ファイルを確認できません。Termux で aurora dev install {tool} を試してください。"
        except OSError:
            error = "検証を開始できません。空き容量と aurora dev doctor の結果を確認してください。"
        except KeyboardInterrupt:
            return 130
        print(tool, "NG" if error else "OK", error or "ファイルの内容とモデルの応答が一致しました。")
        if error:
            result = 1
    return result


if __name__ == "__main__":
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, signal.default_int_handler)
    sys.exit(main(sys.argv[1:]))
