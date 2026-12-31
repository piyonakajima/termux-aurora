"""Small nonblocking client for the Termux GPU runner."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat


class ClusterClient:
    def __init__(self):
        self.busy = False
        self.reader = self.writer = None
        self.pending = b""
        path = os.environ.pop("AURORA_CLUSTER", None)
        if not path:
            return
        base = Path(path)
        try:
            self.reader = os.open(base / "reply", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            if not stat.S_ISFIFO(os.fstat(self.reader).st_mode):
                self.close()
                return
            try:
                fcntl.flock(self.reader, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.busy = True
                self.close()
                return
            self.writer = os.open(base / "request", os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
            if not stat.S_ISFIFO(os.fstat(self.writer).st_mode):
                self.close()
        except (OSError, ValueError):
            self.close()

    def send(self, action):
        if (self.writer is None or not isinstance(action, str)
                or not re.fullmatch(r"probe|quick|long|cancel|nodes|compare|pair [0-9.]{7,15}|remove [1-7]", action)):
            return False
        try:
            payload = (action + "\n").encode("ascii")
            return os.write(self.writer, payload) == len(payload)
        except OSError:
            return False

    def poll(self):
        if self.reader is None:
            return None
        try:
            data = os.read(self.reader, 65536)
        except OSError:
            return None
        *lines, self.pending = (self.pending + data).split(b"\n")
        if len(self.pending) > 4096:
            self.pending = b""
        for line in reversed(lines):
            try:
                event = json.loads(line)
                if isinstance(event, dict) and event.get("status") in (
                        "ready", "running", "done", "error", "cancelled",
                        "nodes", "pairing", "comparing", "compared"):
                    return event
            except (ValueError, RecursionError):
                pass
        return None

    def close(self):
        for fd in (self.reader, self.writer):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self.reader = self.writer = None
