"""Optional SD 1.x decoder. Only explicit setup may access Hugging Face."""
import fcntl
from http.client import HTTPException
import os
from pathlib import Path
import subprocess
import tempfile

from aurora_model import BLOCK, ModelError, _matches, _regular, _response


# madebyollin/taesd 1.3 (MIT), as recommended by stable-diffusion.cpp
# 400a530 docs/models/taesd.md. Digest and size from the Git LFS pointer.
MODEL = Path.home() / ".local/share/aurora/models/taesd-1.3.safetensors"
REVISION = "9565f9356505d7c3537d0e15c558520ed95142ee"
URL = f"https://huggingface.co/madebyollin/taesd/resolve/{REVISION}/diffusion_pytorch_model.safetensors"
SHA256 = "db169d69145ec4ff064e49d99c95fa05d3eb04ee453de35824a6d0f325513549"
SIZE = 9_793_292


def _safe_dir():
    directory = MODEL.parent
    if directory.is_symlink() or directory.parent.is_symlink():
        return False
    info = directory.stat()
    return info.st_uid == os.getuid() and not info.st_mode & 0o022


def _valid(stream, path):
    fd = stream.fileno()
    return (_regular(fd) and os.fstat(fd).st_size == SIZE and _matches(stream, SHA256)
            and os.path.samestat(os.fstat(fd), path.lstat()))


def verify():
    """At under 10 MB a full local integrity check is inexpensive."""
    try:
        if not _safe_dir():
            return False
        fd = os.open(MODEL, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            return _valid(stream, MODEL)
    except OSError:
        return False


ready = verify


def _download(out, progress):
    progress(0, "TAESD を取得中…")
    with _response(URL, 0) as response:
        if (response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity"
                or response.getheader("Content-Length", str(SIZE)) != str(SIZE)):
            raise ModelError("TAESD を取得できません。通信と配布元を確認してください。")
        while out.tell() < SIZE:
            chunk = response.read(min(BLOCK, SIZE - out.tell()))
            if not chunk:
                raise ModelError("TAESD の転送が中断しました。再実行してください。")
            out.write(chunk)
            progress(out.tell() * 98 // SIZE, "TAESD を取得中…")
        if response.read(1):
            raise ModelError("TAESD のサイズが一致しません。")
    out.flush()
    os.fsync(out.fileno())


def _install(progress):
    if os.path.lexists(MODEL):
        if not verify():
            raise ModelError(f"既存の TAESD を検証できません。{MODEL} を別名に移動して再実行してください。")
        return
    with tempfile.NamedTemporaryFile(dir=MODEL.parent, prefix=".taesd-", delete=False) as out:
        partial = Path(out.name)
        try:
            _download(out, progress)
            progress(99, "TAESD を検証中…")
            if not _valid(out, partial):
                raise ModelError("TAESD の SHA-256 が一致しません。再実行してください。")
            # Termux Python lacks os.link. Use the same no-clobber move as GGUF setup.
            moved = subprocess.run(["mv", "-nT", "--", partial, MODEL],
                                   stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if moved.returncode or not os.path.samestat(os.fstat(out.fileno()), MODEL.lstat()):
                raise ModelError("TAESD を保存できません。aurora draw setup --fast を再実行してください。")
        finally:
            partial.unlink(missing_ok=True)


def install(progress=lambda percent, message: None):
    try:
        directory = MODEL.parent
        if directory.parent.is_symlink() or directory.is_symlink():
            raise ModelError("TAESD の保存先がシンボリックリンクです。")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not _safe_dir():
            raise ModelError("TAESD の保存先の権限を確認してください。")
        fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _install(progress)
        finally:
            os.close(fd)
    except BlockingIOError:
        raise ModelError("別の画面でセットアップ中です。完了までお待ちください。") from None
    except (OSError, HTTPException):
        raise ModelError("TAESD の通信と空き容量を確認し、aurora draw setup --fast を再実行してください。") from None
    progress(100, "TAESD を確認しました。")
    return MODEL
