"""Bounded project text access. Only the foreground reviewer can apply drafts."""
from contextlib import contextmanager
import difflib
import functools
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys

MAX_BYTES = 96 * 1024
MAX_DRAFTS = 16
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
DENIED = re.compile(
    r"(?:^|[._-])(?:env|secrets?|tokens?|credentials?|passwords?|private[._-]?key|"
    r"api[._-]?keys?|id_rsa|id_dsa|id_ed25519|id_ecdsa|service[._-]?account)(?:$|[._-])"
    r"|\.(?:pem|key|pfx|p12|jks|keystore|kdbx|sqlite3?|db)$"
    r"|^(?:node_modules|vendor|authorized_keys|kubeconfig|netrc)$", re.I)


def _parts(path):
    if not isinstance(path, str) or len(path) > 1024 or not path.isprintable():
        raise ValueError("Invalid path")
    parts = path.split("/")
    if len(parts) > 32 or any(not p or p.startswith(".") or "\\" in p or DENIED.search(p)
                              for p in parts):
        raise ValueError("Excluded path")
    return parts


@contextmanager
def _directory(root, parts):
    # Keep the opened parent pinned. Never follow a link, including in root.
    fd = os.open("/", DIR)
    try:
        for name in (*root.parts[1:], *parts):
            child = os.open(name, DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _plain(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= MAX_BYTES


def _snapshot(fd, name):
    try:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None, None
    if not _plain(info):
        raise ValueError("Not a plain file")
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb") as f:
        info = os.fstat(f.fileno())
        if not _plain(info):
            raise ValueError("Not a plain file")
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or b"\0" in raw:
        raise ValueError("Unsupported text")
    return raw.decode("utf-8"), [info.st_dev, info.st_ino, info.st_mtime_ns, info.st_mode]


def _safe(method):
    @functools.wraps(method)
    def checked(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (OSError, ValueError, TypeError):
            raise ValueError("このファイルは扱えません。パス、種類、容量を確認してください。") from None
    return checked


class Project:
    def __init__(self, root, drafts=None):
        self.root = Path(root).absolute()
        self.drafts = Path(drafts).absolute() if drafts is not None else None
        self.failed_saves = 0
        if self.root in (Path("/"), Path.home()) or ".." in self.root.parts:
            raise ValueError("プロジェクトのフォルダを選んでください。")
        if self.drafts is not None and self.drafts.is_relative_to(self.root):
            raise ValueError("変更案は作業フォルダの外に保存してください。")

    @_safe
    def list(self, path=""):
        names = []
        with _directory(self.root, [] if path == "" else _parts(path)) as fd, os.scandir(fd) as items:
            for item in items:
                try:
                    _parts(item.name)
                    info = item.stat(follow_symlinks=False)
                except (ValueError, OSError):
                    continue
                if stat.S_ISDIR(info.st_mode):
                    names.append(item.name + "/")
                elif _plain(info):
                    names.append(item.name)
                if len(names) == 300:
                    names.append("…")
                    break
        return "\n".join(sorted(names))

    @_safe
    def read(self, path):
        *parts, name = _parts(path)
        with _directory(self.root, parts) as fd:
            text, _ = _snapshot(fd, name)
        if text is None:
            raise ValueError("Missing file")
        return text

    def _pending(self):
        for item in sorted(self.drafts.glob("*.json")):
            info = item.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_size > MAX_BYTES * 14):
                raise ValueError("Invalid draft")
            yield item, json.loads(item.read_text(encoding="utf-8"))

    @_safe
    def propose(self, path, text):
        if self.drafts is None or not isinstance(text, str) or "\0" in text or len(text.encode()) > MAX_BYTES:
            raise ValueError("Invalid draft")
        *parts, name = _parts(path)
        with _directory(self.root, parts) as fd:
            old, identity = _snapshot(fd, name)
            if identity and (identity[-1] & 0o7111 or not identity[-1] & 0o200):
                raise ValueError("Protected file")
            parent = os.fstat(fd)
        draft = dict(path=path, old=old, identity=identity, text=text,
                     parent=[parent.st_dev, parent.st_ino])
        pending = list(self._pending())
        for item, prev in pending:
            if prev["path"] == path:
                if prev["old"] != old or prev["identity"] != identity:
                    raise ValueError("Stale draft")
                break
        else:
            if len(pending) >= MAX_DRAFTS:
                raise ValueError("Too many drafts")
            item = self.drafts / (secrets.token_hex(12) + ".json")
        # Incomplete proposals must never reach the reviewer on a cancelled turn.
        tmp = item.with_suffix(".tmp")
        with tmp.open("x", encoding="utf-8") as stream:
            json.dump(draft, stream, ensure_ascii=False)
        tmp.replace(item)
        return "変更案を保管しました。Codex 終了後、利用者の確認を待ちます。"

    def _apply(self, draft):
        *parts, name = _parts(draft["path"])
        if "\0" in draft["text"] or len(draft["text"].encode()) > MAX_BYTES:
            raise ValueError("Invalid draft")
        with _directory(self.root, parts) as fd:
            parent = os.fstat(fd)
            if [parent.st_dev, parent.st_ino] != draft["parent"]:
                raise ValueError("Changed directory")
            tmp = ".aurora-" + secrets.token_hex(12)
            out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
            try:
                with os.fdopen(out, "wb") as f:
                    f.write(draft["text"].encode())
                    if draft["identity"]:
                        os.fchmod(f.fileno(), draft["identity"][-1] & 0o777)
                if _snapshot(fd, name) != (draft["old"], draft["identity"]):
                    raise FileExistsError("Stale draft")
                if draft["identity"]:
                    os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
                else:
                    # Never replace an existing file when creating a new one.
                    os.link(tmp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            finally:
                try:
                    os.unlink(tmp, dir_fd=fd)
                except FileNotFoundError:
                    pass

    def _offer_copy(self, draft):
        # Keep the original parent identity check. The alternate target is
        # always new, non-executable and subject to the same path protections.
        path = Path(draft["path"]).with_name("aurora-draft-" + secrets.token_hex(6) + ".txt")
        print("提案後にファイルが変わったため、上書きしませんでした。")
        print("変更案を別のファイルに残す場合の保存先", path)
        if input("別名で保存するには copy と入力してください。Enter で破棄します > ").strip() == "copy":
            self._apply(dict(draft, path=str(path), old=None, identity=None))
            print("変更案を別名で保存しました。", path)

    def review(self):
        self.failed_saves = 0
        if not self.drafts or not (sys.stdin.isatty() and sys.stdout.isatty()):
            return 0
        count = 0
        for _, draft in self._pending():
            path = draft["path"]
            _parts(path)
            if draft["old"] == draft["text"]:
                continue
            print("変更案" if draft["identity"] else "新規作成", path)
            # repr also makes control codes, bidi overrides and line endings visible.
            before, after = ([repr(line) for line in (t or "").splitlines(True)]
                             for t in (draft["old"], draft["text"]))
            for line in difflib.unified_diff(before, after, path, path, lineterm=""):
                print(line)
            try:
                if input("この変更を保存しますか？ [y/N] ").strip().lower() != "y":
                    continue
                try:
                    self._apply(draft)
                except (OSError, ValueError) as error:
                    self.failed_saves += 1
                    if not isinstance(error, FileExistsError):
                        raise
                    self._offer_copy(draft)
                else:
                    count += 1
                    print("保存しました。")
            except (EOFError, KeyboardInterrupt):
                break
            except (OSError, ValueError):
                print("保存できません。元のファイルやアクセス権を確認してください。")
        return count
