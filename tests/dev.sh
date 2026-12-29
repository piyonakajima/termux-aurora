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
    [[ $# == 1 && $1 == --no-daemon ]] || exit 5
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
for sub in verify live; do
    fails "$sub" --yes
    fails "$sub" cmux
    fails "$sub" claude codex
done
[[ ! -e $TRACE ]]
FAIL=codex fails install
[[ $(<"$TRACE") == $'@anthropic-ai/claude-code\n@openai/codex\ncmux' ]]
[[ $(<package.json) == keep && ! -e node_modules && ! -e package-lock.json ]]
run_dev install codex
run_dev install claude
run_dev doctor >"$tmp/output"
grep -Fxq 'codex  1.2.3' "$tmp/output"
if grep -Fq PRIVATE "$tmp/output"; then exit 1; fi
STALL=cmux fails doctor
if grep -Fq PRIVATE "$tmp/output"; then exit 1; fi
for name in claude codex cmux; do
    run_dev "$name"
    grep -Fxq "$name $PWD" "$TRACE"
done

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
