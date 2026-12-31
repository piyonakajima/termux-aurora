#!/usr/bin/env bash
# Optional integration test for Linux ARM64. Downloads about 1.3 GB.
# Test in a disposable home, using the same setup and chat path as Termux.
set -euo pipefail
[[ $(uname -sm) == 'Linux aarch64' ]] || exit 2
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
export HOME=$temp/home
mkdir -m 700 "$HOME"
url=https://github.com/ggml-org/llama.cpp/releases/download/b13852/llama-b13852-bin-ubuntu-arm64.tar.gz
curl -fsSL --retry 3 --max-time 180 "$url" -o "$temp/llama.tar.gz"
echo "f0344b5a8ec9b535a36576c7db65089663dda9d3597eb8682133e88bb91e26ee  $temp/llama.tar.gz" | sha256sum -c -
tar -xzf "$temp/llama.tar.gz" -C "$temp"
server=$(find "$temp" -name llama-server -type f -print -quit)
[[ -x $server ]]
export PATH="${server%/*}:$PATH" LD_LIBRARY_PATH="${server%/*}"
llama-server --version
llm=(python3 -I -B compat/aurora_llm.py)
"${llm[@]}" setup
# Recreate the previous Termux failure immediately after verification.
# This HOME belongs only to the test. No second download or copy is allowed.
python3 -I -B - <<'RECOVER'
import os
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path("compat").resolve()))
import aurora_model as model
before = model.MODEL.stat()
partial = model.MODEL.with_name(f".{model.SHA256}.part")
model.MODEL.rename(partial)
for name in ("link", "pread"):
    vars(os).pop(name, None)
with patch.object(model, "HTTPSConnection", side_effect=AssertionError("unexpected download")):
    model.install()
assert not partial.exists() and os.path.samestat(before, model.MODEL.stat())
print("Recovered verified GGUF without os.link, copying or downloading.")
RECOVER
"${llm[@]}" status
printf '日本の首都の名前だけを教えて。\n/exit\n' | "${llm[@]}" chat
