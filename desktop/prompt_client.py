"""Nonblocking desktop prompt client. One atomic write per prompt, never a shell."""
import fcntl
import json
import os
from pathlib import Path
import secrets
import stat


class PromptClient:
    text_actions = ("ask",)

    def __init__(self, app, limit):
        self.limit = limit
        self.reader = self.writer = None
        self.pending = b""
        self.busy = False
        self.session = secrets.token_hex(12)
        directory = os.environ.pop("AURORA_" + app.upper(), "")
        self.directory = Path(directory)
        if not directory:
            return
        try:
            flags = os.O_NONBLOCK | os.O_NOFOLLOW
            self.reader = os.open(self.directory / (app + "-out"), os.O_RDONLY | flags)
            if not stat.S_ISFIFO(os.fstat(self.reader).st_mode):
                self.close()
                return
            try:
                fcntl.flock(self.reader, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.busy = True
                self.close()
                return
            self.writer = os.open(self.directory / (app + "-in"), os.O_RDWR | flags)
            if not stat.S_ISFIFO(os.fstat(self.writer).st_mode):
                self.close()
        except (ValueError, OSError):
            self.close()

    def send(self, action, text=""):
        if (self.writer is None or action not in (*self.text_actions, "cancel", "clear", "close", "status")
                or not isinstance(text, str) or "\0" in text or (action not in self.text_actions and text)):
            return False
        try:
            body = text.replace("\n", "\0").encode()
            if len(body) > self.limit:
                return False
            data = f"{self.session} {action} ".encode() + body + b"\n"
            return os.write(self.writer, data) == len(data)
        except (OSError, ValueError):
            return False

    def poll(self):
        if self.reader is None:
            return []
        try:
            data = os.read(self.reader, 65536)
        except OSError:
            return []
        *lines, self.pending = (self.pending + data).split(b"\n")
        if len(self.pending) > 4096:
            self.pending = b""
        events = []
        for line in lines:
            try:
                obj = json.loads(line)
                if (isinstance(obj, dict) and obj.pop("session", None) == self.session
                        and obj.get("status") in ("ready", "missing", "loading", "progress", "delta", "done",
                                                  "cancelled", "cleared", "error")):
                    events.append(obj)
            except (ValueError, RecursionError):
                pass
        return events

    def close(self):
        for fd in (self.reader, self.writer):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self.reader = self.writer = None
