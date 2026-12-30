"""One isolated tmux workspace per project and agent combination."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

WRAPPER = "/usr/local/bin/aurora-dev"
SECOND = {"pair": ("Review", "review"), "mix": ("Claude", "claude")}


def project_dir():
    here = Path.cwd()
    if here == Path.home().resolve():
        here = here / "Projects"
        here.mkdir(mode=0o700, exist_ok=True)
    return here.resolve(strict=True)


def server(project, mode):
    # Different projects must not inherit another project's tmux environment.
    key = hashlib.sha256(os.fsencode(project)).hexdigest()[:20]
    return ["tmux", "-L", f"aurora-{mode}-{key}", "-f", "/dev/null"]


def setup(mode):
    title, command = SECOND[mode]
    # Pass argv directly to tmux. Set cwd on the client instead of passing a
    # project path to -c, where tmux would expand #(...) and other formats.
    args = ["new-session", "-d", "-s", mode, "-n", "Codex", WRAPPER, "codex",
            ";", "new-window", "-d", "-t", mode + ":", "-n", title, WRAPPER, command,
            ";", "new-window", "-d", "-t", mode + ":", "-n", "Bash", "/bin/bash", "-i"]
    # Keep all three targets visible on the Fold cover display. The default
    # mouse bindings select a window by tapping its name on the status line.
    for option, value in (("mouse", "on"), ("status-position", "bottom"),
                          ("status-left", ""), ("status-right", ""),
                          ("status-justify", "centre"), ("status-style", "bg=colour236,fg=white")):
        args.extend([";", "set-option", "-t", mode, option, value])
    for name in ("Codex", title, "Bash"):
        for option, value in (("window-status-format", " #W "),
                              ("window-status-current-format", " #W "),
                              ("window-status-current-style", "bg=colour25,fg=white,bold"),
                              ("window-status-separator", "")):
            args.extend([";", "set-option", "-w", "-t", f"{mode}:{name}", option, value])
    return args


def prepare(project, mode):
    client = server(project, mode)
    target = ["-t", "=" + mode]
    env = dict(os.environ, PWD=str(project))

    def exists():
        return subprocess.run([*client, "has-session", *target], cwd=project, env=env,
                              stderr=subprocess.DEVNULL).returncode == 0

    if not exists():
        status = subprocess.run([*client, *setup(mode)], cwd=project, env=env).returncode
        # A second tap can race new-session. Never replace a running session.
        if status and not exists():
            raise RuntimeError("tmux を開始できません。端末のエラーを確認してください。")
    return [*client, "attach-session", *target]


def main(args):
    if len(args) != 1 or args[0] not in SECOND:
        print("使い方  aurora-dev pair または aurora-dev mix", file=sys.stderr)
        return 2
    if os.environ.get("TMUX"):
        print("tmux の外で実行してください。AI 開発から別の端末を開けます。", file=sys.stderr)
        return 1
    mode = args[0]
    if not shutil.which("tmux"):
        print("tmux がありません。Termux で bash install.sh を実行してください。", file=sys.stderr)
        return 127
    for tool in (("codex", "claude") if mode == "mix" else ("codex",)):
        if not shutil.which(tool):
            print(f"{tool} がありません。Termux で aurora dev install {tool} を実行してください。", file=sys.stderr)
            return 127
    try:
        command = prepare(project_dir(), mode)
        os.execvp(command[0], command)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
    except OSError:
        print("作業フォルダと tmux のインストール状態を確認してください。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
