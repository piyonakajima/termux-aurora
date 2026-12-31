"""Shared local GGUF checks and opt-in installation for Aurora models."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import errno
import fcntl
import hashlib
from math import ceil
from http.client import HTTPException, HTTPSConnection
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
from urllib.parse import urljoin, urlsplit


MODEL = Path.home() / ".local/share/aurora/models/Qwen3.5-2B-Q4_K_M.gguf"
REVISION = "802854bfd388ed92748de119df31327962811548"
URL = f"https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/{REVISION}/{MODEL.name}"
# Git LFS pointer for this exact revision, not its Xet object ID.
SHA256 = "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"
SIZE = 1_280_835_840
BLOCK = 1024 * 1024
RESERVE = 128 * BLOCK


class ModelError(RuntimeError):
    """Safe to show in the desktop or CLI, without signed URLs."""


@dataclass(frozen=True)
class GGUF:
    """All install inputs are pinned by the host, never supplied by the desktop."""
    name: str
    path: Path
    url: str
    size: int
    sha256: str
    setup: str

    def ready(self):
        return _check(self, full=False)

    def verify(self):
        return _check(self, full=True)

    def install(self, progress):
        return _install_locked(self, progress)


def _regular(fd):
    info = os.fstat(fd)
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and info.st_nlink == 1 and not info.st_mode & 0o022)


def _matches(stream, sha256):
    stream.seek(0)
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(BLOCK), b""):
        digest.update(chunk)
    return digest.hexdigest() == sha256


def _check(spec, full):
    try:
        if spec.path.parent.is_symlink() or spec.path.parent.parent.is_symlink():
            return False
        fd = os.open(spec.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as src:
            return (_regular(fd) and os.fstat(fd).st_size == spec.size
                    and src.read(4) == b"GGUF" and (not full or _matches(src, spec.sha256)))
    except OSError:
        return False


@contextmanager
def _response(url, offset):
    # Handle redirects explicitly. Keep Range, but never forward credentials,
    # accept HTTP downgrades, or disclose a signed Xet URL in an exception.
    headers = {"Accept-Encoding": "identity", "User-Agent": "Aurora-Termux/1.0"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    for _ in range(6):
        try:
            parts = urlsplit(url)
            host = parts.hostname or ""
            if (parts.scheme != "https" or parts.username is not None or parts.port not in (443, None)
                    or not (host == "huggingface.co" or host.endswith(".huggingface.co")
                            or host.endswith(".cdn.hf.co")
                            or re.fullmatch(r"(?:cas-bridge|cas-server|transfer)\.xethub(?:-eu)?\.hf\.co", host)
                            or re.fullmatch(r"cdn-lfs(?:-[a-z0-9-]+)?\.hf\.co", host))):
                raise ModelError("モデルの転送先を確認できません。Aurora を更新してください。")
            conn = HTTPSConnection(host, timeout=45, context=ssl.create_default_context())
        except (OSError, ValueError):
            raise ModelError("配布元の接続先と証明書を確認できません。") from None
        with closing(conn):
            try:
                path = parts.path + ("?" + parts.query if parts.query else "")
                conn.request("GET", path, headers=headers)
                response = conn.getresponse()
            except (HTTPException, OSError, ValueError):
                raise ModelError("Hugging Face に接続できません。通信を確認して再実行してください。") from None
            with response:
                if response.status in (301, 302, 303, 307, 308):
                    try:
                        url = urljoin(url, response.getheader("Location", ""))
                    except ValueError:
                        raise ModelError("モデルの転送先を確認できません。") from None
                    continue
                yield response
                return
    raise ModelError("モデルの転送が完了しませんでした。再実行してください。")


def _download(spec, out, progress):
    offset = out.seek(0, os.SEEK_END)
    size = spec.size
    if offset > size:
        raise ModelError("途中ファイルの大きさが不正です。保存先を確認してください。")
    if offset:
        out.seek(0)
        if out.read(4) != b"GGUF":
            raise ModelError("途中ファイルが GGUF ではありません。保存先を確認してください。")
        out.seek(0, os.SEEK_END)
    if offset == size:
        return
    if shutil.disk_usage(spec.path.parent).free < size - offset + RESERVE:
        needed = ceil((size - offset + RESERVE) / 100_000_000) / 10
        raise ModelError(f"モデルの保存容量が不足しています。空き容量を{needed:.1f} GB 以上にしてください。")
    progress(offset * 99 // size, f"{spec.name} を再開します…" if offset else "Hugging Face に接続中…")
    with _response(spec.url, offset) as response:
        if response.status not in (200, 206):
            raise ModelError(f"モデルを取得できません（HTTP {response.status}）。再実行してください。")
        if response.status == 206:
            if response.getheader("Content-Range") != f"bytes {offset}-{size-1}/{size}":
                raise ModelError("ダウンロードの再開位置が一致しません。再実行してください。")
        else:
            # The CDN may ignore Range and return a complete fresh copy.
            offset = 0
        if (response.getheader("Content-Encoding", "identity") != "identity"
                or response.getheader("Content-Length", str(size-offset)) != str(size-offset)):
            raise ModelError("配布元とモデルのサイズが一致しません。Aurora を更新してください。")
        last = -1
        while offset < size:
            try:
                chunk = response.read(min(BLOCK, size - offset))
            except (HTTPException, OSError):
                chunk = b""
            if not chunk:
                raise ModelError("通信が中断しました。再実行すると途中から再開します。")
            if offset == 0:
                if not chunk.startswith(b"GGUF"):
                    raise ModelError("配布元の応答が GGUF モデルではありません。")
                out.truncate(0)
            out.write(chunk)
            offset += len(chunk)
            percent = offset * 99 // size
            if percent != last:
                progress(percent, f"{spec.name}  {offset / 1e9:.2f} / {size / 1e9:.2f} GB")
                last = percent


def _install(spec, progress):
    if os.path.lexists(spec.path):
        progress(99, "保存済みのモデルを検証中…")
        if not spec.verify():
            raise ModelError(f"既存のモデルが不正です。{spec.path} を別名に移動して再実行してください。")
        return
    partial = spec.path.with_name(f".{spec.sha256}.part")
    fd = os.open(partial, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "a+b") as out:
        if not _regular(fd):
            raise ModelError("モデルの途中ファイルを安全に開けません。")
        _download(spec, out, progress)
        out.flush()
        os.fsync(fd)
        progress(99, "ダウンロードしたモデルを検証中…")
        valid = _matches(out, spec.sha256)
        if not _regular(fd) or not os.path.samestat(os.fstat(fd), partial.lstat()):
            raise ModelError("途中ファイルが変更されたため中止しました。")
        if not valid:
            partial.unlink()
            raise ModelError("モデルの SHA-256 が一致しません。再実行してダウンロードし直してください。")
        # Termux Python omits os.link. Use the same coreutils mv as the
        # launcher, in the same directory, with no replacement or directory
        # traversal. Some versions report success when -n skips a move.
        moved = subprocess.run(["mv", "-nT", "--", partial, spec.path],
                               stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if (moved.returncode or os.path.lexists(partial)
                or not os.path.samestat(os.fstat(fd), spec.path.lstat())):
            raise ModelError(f"モデルを保存できません。保存先を確認し、{spec.setup} を再実行してください。")


def _install_locked(spec, progress):
    """Resume an interrupted setup or validate a previous install offline."""
    directory = spec.path.parent
    try:
        if directory.parent.is_symlink() or directory.is_symlink():
            raise ModelError("モデルの保存先がシンボリックリンクです。")
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if os.fstat(fd).st_uid != os.getuid() or os.fstat(fd).st_mode & 0o022:
                raise ModelError("モデルの保存先の権限を確認してください。")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ModelError("別の画面でセットアップ中です。完了までお待ちください。") from None
            _install(spec, progress)
        finally:
            os.close(fd)
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.EDQUOT):
            raise ModelError("空き容量が不足しています。容量を確保して再実行してください。") from None
        raise ModelError("モデルを保存できません。Termux の保存先と空き容量を確認してください。") from None
    progress(100, f"{spec.name} のモデルを確認しました。")
    return spec.path


def _qwen():
    return GGUF("Qwen3.5", MODEL, URL, SIZE, SHA256, "aurora llm setup")


def ready():
    """Fast local status check. Does not download or scan the full model."""
    return _qwen().ready()


def verify():
    """Full offline integrity check."""
    return _qwen().verify()


def install(progress=lambda percent, message: None):
    return _qwen().install(progress)
