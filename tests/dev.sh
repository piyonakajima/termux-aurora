#!/bin/bash
# Isolated stand-ins. No internet, AI clients or real tmux server required.
set -euo pipefail
dev=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../desktop" && pwd)/dev.sh
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/user home" TRACE="$tmp/trace" PATH="$tmp/bin:/usr/bin:/bin"
unset TMUX
mkdir -p "$tmp/bin" "$HOME/project with spaces" "$HOME/.local/bin"
cd "$HOME/project with spaces"
echo "registry=https://invalid.invalid/" > .npmrc
echo keep > package.json

cat >"$tmp/bin/npm" <<'MOCK'
#!/bin/bash
set -eu
[[ $PWD == / ]] || exit 9
if [[ $1 == --version ]]; then echo 10.4.0; exit; fi
[[ $* == "install --global --prefix $HOME/.local --include=optional --no-fund --no-audit "* ]]
[[ $4 == "$HOME/.local" && $# == 8 ]]
case $8 in
    @anthropic-ai/claude-code) name=claude ;;
    @openai/codex) name=codex ;;
    cmux) name=cmux ;;
    *) exit 42 ;;
esac
echo "$8" >>"$TRACE"
[[ ${FAIL:-} != "$name" ]] || exit 3
mkdir -p "$4/lib/node_modules/$8"
cp "$HOME/cli" "$4/lib/node_modules/$8/cli"
ln -sf "../lib/node_modules/$8/cli" "$4/bin/$name"
MOCK
cat >"$HOME/cli" <<'MOCK'
#!/bin/bash
if [[ ${1:-} == --version && $PWD == / ]]; then echo "v1.2.3 PRIVATE"; exit; fi
if [[ ${0##*/} == codex ]]; then
    case "$*" in
        'login status')
            [[ $PWD == / && ! -t 0 ]] || exit 5
            echo "PRIVATE" >&2
            case ${LOGIN_STATE:-ok} in
                ok) exit 0 ;;
                out) echo "Not logged in" >&2; exit 1 ;;
                error) echo 'Cannot read credentials' >&2; exit 1 ;;
                *) exit 5 ;;
            esac ;;
        'login --device-auth')
            [[ $PWD == / && -t 0 && -t 1 && -t 2 ]] || exit 5
            echo 'device' >>"$TRACE"
            exit "${DEVICE_RESULT:-0}" ;;
        '--no-daemon --sandbox read-only') echo "review $PWD" >>"$TRACE"; exit ;;
        '--no-daemon') ;;
        *) exit 5 ;;
    esac
else
    [[ $# == 0 ]] || exit 5
fi
echo "${0##*/} $PWD" >>"$TRACE"
MOCK
cat >"$tmp/bin/tmux" <<'MOCK'
#!/bin/bash
if [[ $1 == -V ]]; then echo "tmux 3.5a"; exit; fi
echo "$*" >>"$TRACE"
if [[ $1 == list-sessions ]]; then echo aurora-old; if [[ ${SESSION:-0} == 1 ]]; then echo aurora; fi; fi
if [[ $1 == new-session ]]; then [[ $# == 12 && $6 == /* && $7 == ';' ]]; fi
MOCK
cat >"$tmp/bin/timeout" <<'MOCK'
#!/bin/bash
[[ $1 == -k && $2 == 1s && $3 == 8s ]] || exit 3
[[ $4 != "${STALL:-}" ]] || { echo PRIVATE; exit 124; }
shift 3
exec "$@"
MOCK
printf '#!/bin/bash\necho v22.0.0\n' >"$tmp/bin/node"
chmod +x "$tmp/bin/"* "$HOME/cli"
run_dev() { /bin/bash "$dev" "$@"; }
fails() { if run_dev "$@" >"$tmp/output" 2>&1; then echo 'Unexpected success' >&2; exit 1; fi; }

fails install '@other/tool'
fails install claude codex
fails 'cmux; echo invalid'
fails codex --version
for sub in pair mix review login status; do fails "$sub" extra; done
for sub in verify live; do
    fails "$sub" --yes
    fails "$sub" cmux
    fails "$sub" claude codex
done
[[ ! -e $TRACE ]]
FAIL=codex fails install
[[ $(<"$TRACE") == $'@anthropic-ai/claude-code\n@openai/codex' ]]
[[ $(<package.json) == keep && ! -e node_modules && ! -e package-lock.json ]]
run_dev install codex
run_dev install claude
run_dev doctor >"$tmp/output"
grep -Fxq 'codex  1.2.3' "$tmp/output"
if grep -Fq PRIVATE "$tmp/output"; then exit 1; fi
STALL=codex fails doctor
if grep -Fq PRIVATE "$tmp/output"; then exit 1; fi
run_dev install cmux
for name in claude codex cmux; do
    run_dev "$name"
    grep -Fxq "$name $PWD" "$TRACE"
done

# Exercise the login and team launcher paths without using any user account.
sed "s|/opt/aurora/team.py|$tmp/team.py|g" "$dev" >"$tmp/dev.sh"
cat >"$tmp/team.py" <<'PY'
import os, sys
assert sys.flags.isolated and sys.argv[1:] in (['pair'], ['mix'])
with open(os.environ['TRACE'], 'a') as out:
    print(sys.argv[1], os.getcwd(), file=out)
PY
python3 - "$tmp/dev.sh" <<'PY'
import os, pty, subprocess, sys
from pathlib import Path
trace = Path(os.environ["TRACE"])
def check(action, status, commands=(), *, interactive=False, **env):
    trace.write_text("")
    master, slave = pty.openpty()
    try:
        os.set_blocking(master, False)
        proc = subprocess.run(["/bin/bash", sys.argv[1], action],
                              env=dict(os.environ, **env), timeout=5,
                              stdin=slave if interactive else subprocess.DEVNULL,
                              stdout=slave if interactive else subprocess.PIPE,
                              stderr=slave if interactive else subprocess.STDOUT)
        output = os.read(master, 4096) if interactive else proc.stdout
        assert b"PRIVATE" not in output
        assert proc.returncode == status, (action, proc.returncode, output)
        assert trace.read_text().splitlines() == list(commands), (action, trace.read_text())
        if action == "status":
            assert len(output.splitlines()) == 1
    finally:
        os.close(slave)
        os.close(master)
check("status", 0)
check("status", 1, LOGIN_STATE="out")
check("status", 2, LOGIN_STATE="error")
check("status", 2, STALL="codex")
check("status", 127, PATH="/nonexistent", HOME="/nonexistent")
check("login", 0)
check("login", 2, LOGIN_STATE="error", interactive=True)
check("login", 0, ["device"], LOGIN_STATE="out", interactive=True)
for tool in ("codex", "review", "pair", "mix"):
    command = f"{tool} {os.getcwd()}"
    check(tool, 0, [command])
    check(tool, 2, LOGIN_STATE="out")
    check(tool, 2, LOGIN_STATE="error")
    check(tool, 0, ["device", command], LOGIN_STATE="out", interactive=True)
    check(tool, 7, ["device"], LOGIN_STATE="out", DEVICE_RESULT="7", interactive=True)
PY
mv "$HOME/.local/bin/claude" "$HOME/.local/bin/old-claude"
PATH="$tmp/bin" fails mix
grep -Fq 'aurora-dev install claude' "$tmp/output"
mv "$HOME/.local/bin/old-claude" "$HOME/.local/bin/claude"

run_dev tmux
grep -Fxq "new-session -d -s aurora -c $PWD ; set-option -t aurora mouse on" "$TRACE"
grep -Fxq 'attach-session -t aurora' "$TRACE"
mkdir 'project #S'
cd 'project #S'
run_dev tmux
grep -Fq '/project ##S ; set-option' "$TRACE"
cd "$HOME"
run_dev
[[ -d Projects ]]
grep -Fxq "new-session -d -s aurora -c $HOME/Projects ; set-option -t aurora mouse on" "$TRACE"
: >"$TRACE"
TMUX=inside SESSION=1 run_dev tmux
[[ $(<"$TRACE") == $'list-sessions -F #S\nswitch-client -t aurora' ]]

rm "$HOME/.local/bin/claude" "$HOME/.local/bin/codex"
echo original >"$HOME/.local/bin/claude"
ln -s "$HOME/missing" "$HOME/.local/bin/codex"
: >"$TRACE"
fails install claude
fails install codex
[[ ! -s $TRACE && $(<"$HOME/.local/bin/claude") == original && -L $HOME/.local/bin/codex ]]
PATH="$tmp/bin" fails codex
grep -Fq 'aurora-dev install codex' "$tmp/output"
echo 'Developer tools tests passed.'
