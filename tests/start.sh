#!/usr/bin/env bash
# Exercise the checkout entry point with a fake Termux and a real pseudo-terminal.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
repo="$t/checkout with spaces"
export PREFIX=$t/usr PATH=$t/usr/bin:$PATH
export TEST_LOG=$PREFIX/log
mkdir -p "$repo/bin" "$PREFIX/bin" "$PREFIX/tmp"
cp "$src/start.sh" "$repo/"
cd "$t"
entry=$repo/start.sh
launcher=$PREFIX/bin/aurora
ln -s "$(command -v bash)" "$PREFIX/bin/bash"
cat >"$repo/bin/aurora" <<'MOCK'
#!/data/data/com.termux/files/usr/bin/bash
# Aurora managed launcher v1
printf '%s\0' "$0" "$@" >"$TEST_LOG"
exit "${STATUS:-0}"
MOCK
cp "$repo/bin/aurora" "$repo/firefox.sh"
printf '#!/bin/bash\ntouch "$PREFIX/forbidden"\n' >"$PREFIX/bin/pkg"
chmod +x "$PREFIX/bin/pkg"
cp "$PREFIX/bin/pkg" "$repo/install.sh"
cp "$PREFIX/bin/pkg" "$t/usr/bin/aurora"
refused() {
    if bash "$entry" "$@" >"$t/output" 2>&1; then exit 1; fi
    grep -q 'bash install.sh' "$t/output"
    [[ ! -e $PREFIX/forbidden && ! -e $PREFIX/log ]]
}
expect_args() {
    printf '%s\0' "$@" | cmp - "$PREFIX/log"
    rm "$PREFIX/log"
}

bash "$entry" </dev/null | grep -q 'bash start.sh help'
refused youtube
grep -q '管理外' "$t/output"
rm "$launcher"
refused --safe
env -u PREFIX bash "$entry" help black
expect_args "$repo/bin/aurora" help black
bash "$entry" doctor 2>"$t/output"
expect_args "$repo/bin/aurora" doctor
grep -q 'bash install.sh' "$t/output"
bash "$entry" help audio
expect_args "$repo/bin/aurora" help audio
{
    printf '#!%s/bin/bash\n' "$PREFIX"
    tail -n +2 "$repo/bin/aurora"
} >"$launcher"
chmod +x "$launcher"
bash "$entry" dev install
expect_args "$launcher" dev install
bash "$entry" --safe --dpi 144
expect_args "$launcher" --safe --dpi 144
if STATUS=37 bash "$entry" 'one two' '' '*' ';'; then exit 1; else [[ $? == 37 ]]; fi
expect_args "$launcher" 'one two' '' '*' ';'
if env -u PREFIX bash "$entry" dev >"$t/output" 2>&1; then exit 1; fi
grep -q 'Termux' "$t/output"

python3 - "$entry" <<'PY'
import os, pty, subprocess, sys
from pathlib import Path
prefix = Path(os.environ["PREFIX"])
log = prefix / "log"
for choice, args in enumerate((None, [], ["--safe", "--dpi", "144"], ["dev"],
                               ["youtube"], ["shell"], ["doctor"], ["help"], ["cast"], ["net"],
                               ["net", "--firefox"], ["--desktop"], [], ["dev", "phone"], ["auto"], ["cluster"], ["llm"], ["draw"], ["world"])):
    master, slave = pty.openpty()
    try:
        os.write(master, f"bad\n{choice}\n".encode())
        subprocess.run(["bash", sys.argv[1]], stdin=slave, stdout=slave, stderr=slave,
                       timeout=5, check=True)
        if args is None:
            assert not log.exists()
        else:
            words = log.read_bytes().decode().split("\0")[:-1]
            assert words[1:] == args
            if choice in (11, 12):
                assert Path(words[0]) == Path(sys.argv[1]).with_name("firefox.sh")
            if choice in (9, 10, 13):
                assert Path(words[0]) == Path(sys.argv[1]).parent / "bin/aurora"
            if choice in (14, 15, 16, 17, 18):
                assert Path(words[0]) == prefix / "bin/aurora"
            log.unlink()
    finally:
        os.close(master)
        os.close(slave)
PY

mv "$launcher" "$launcher.saved"
ln -s "$launcher.saved" "$launcher"
refused shell
mv -Tf "$launcher.saved" "$launcher"
sed -i '1s|^.*$|#!/usr/bin/env bash|' "$launcher"
refused --lite
sed -i "1s|^.*$|#!$PREFIX/bin/bash|" "$launcher"
echo '# newer checkout' >>"$repo/bin/aurora"
refused --lite
refused auto
grep -Fq 'bash install.sh --dev-only' "$t/output"
refused world
refused draw
bash "$entry" draw setup
expect_args "$repo/bin/aurora" draw setup
bash "$entry" draw generate "a blue lake"
expect_args "$repo/bin/aurora" draw generate "a blue lake"
refused llm
bash "$entry" llm setup
expect_args "$repo/bin/aurora" llm setup
bash "$entry" llm chat --gpu
expect_args "$repo/bin/aurora" llm chat --gpu
refused cluster
grep -Fq 'bash install.sh --desktop-only' "$t/output"
bash "$entry" cluster bench 30
expect_args "$repo/bin/aurora" cluster bench 30
bash "$entry" cluster worker
expect_args "$repo/bin/aurora" cluster worker
bash "$entry" cluster pair 192.168.1.8
expect_args "$repo/bin/aurora" cluster pair 192.168.1.8
bash "$entry" net --firefox
expect_args "$repo/bin/aurora" net --firefox
bash "$entry" dev phone
expect_args "$repo/bin/aurora" dev phone
bash "$entry" firefox --check
expect_args "$repo/firefox.sh" --check
bash "$entry" doctor 2>"$t/output"
expect_args "$repo/bin/aurora" doctor
[[ ! -e $PREFIX/forbidden ]]
# A stale launcher must never be the recommended route to recovery.
cp "$src/bin/aurora" "$repo/bin/aurora"
bash "$entry" help black >"$t/help"
grep -Fq 'bash start.sh --safe --dpi 144' "$t/help"
grep -Fq 'bash start.sh doctor' "$t/help"
bash "$entry" help browser | grep -F 'bash start.sh youtube' >/dev/null
bash "$entry" help auto | grep -F 'bash start.sh auto start' >/dev/null
printf '#!/bin/bash\nexit 1\n' >"$PREFIX/bin/proot-distro"
chmod +x "$PREFIX/bin/proot-distro"
if bash "$entry" doctor >"$t/help" 2>&1; then exit 1; fi
grep -Fq 'bash start.sh help install' "$t/help"
echo 'Checkout menu and launcher checks OK'
