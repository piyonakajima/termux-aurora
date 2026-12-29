#!/bin/bash
# Only the Debian packages need a root login. Never run npm or an agent here.
set -euo pipefail
[[ $EUID == 0 && -f /etc/aurora-termux-v1 ]] || exit 1
export DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
packages=(nodejs npm bubblewrap xclip xdg-utils)
if ! command -v node >/dev/null || ! command -v npm >/dev/null || ! command -v bwrap >/dev/null ||
    ! command -v xclip >/dev/null || ! command -v xdg-open >/dev/null; then
    apt-get -o Acquire::Retries=3 update
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends "${packages[@]}"
    apt-get clean
fi
